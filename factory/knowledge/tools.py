"""Agent tools for discovery. All output is bounded and says when it is cut."""
import subprocess

from pydantic import BaseModel, Field

from ..docker_utils import Container
from ..llm import Tool
from ..repo import Repo
from .l0_map import CodeMap

MAX_LINES, MAX_HITS, MAX_CHARS = 150, 15, 8000


def clip(text: str) -> str:
    if len(text) <= MAX_CHARS:
        return text
    return text[:MAX_CHARS] + f"\n[truncated: {len(text) - MAX_CHARS} more characters]"


class FileArg(BaseModel):
    file: str = Field(description="Path from the repository root, e.g. src/click/core.py")


class NameArg(BaseModel):
    qualname: str = Field(description="e.g. click.Option or click.core.Context.invoke")


class ReadArgs(FileArg):
    start: int = Field(1, ge=1, description="First line")
    end: int | None = Field(None, description=f"Last line; at most {MAX_LINES} lines are returned")


class PatternArg(BaseModel):
    pattern: str = Field(description="Extended regular expression")


class ProbeArgs(BaseModel):
    code: str = Field(description="Python code; print what you want to see")


class Toolbox:
    def __init__(self, repo: Repo, code: CodeMap, container: Container, upstream: str):
        self.repo, self.code, self.container, self.upstream = repo, code, container, upstream

    def outline(self, file: str) -> str:
        return clip(self.code.outline(file))

    def find_symbol(self, qualname: str) -> str:
        s = self.code.find_symbol(qualname)
        if s is None:
            return f"{qualname} does not exist at the base commit."
        return clip(f"{s.qualname} ({s.kind}) {s.file}:{s.line}-{s.end}\n{self.code.source(qualname)}")

    def read_file(self, file: str, start: int = 1, end: int | None = None) -> str:
        path = (self.repo.path / file).resolve()
        if not path.is_relative_to(self.repo.path) or ".git" in path.parts or not path.is_file():
            return f"no such file: {file}"
        lines = path.read_text(errors="replace").splitlines()
        last = min(end or len(lines), start + MAX_LINES - 1, len(lines))
        body = "\n".join(f"{i}: {lines[i - 1]}" for i in range(start, last + 1))
        wanted = min(end or len(lines), len(lines))
        if last < wanted:
            body += f"\n[truncated: lines {last + 1}-{wanted} of {len(lines)} not shown]"
        return body or f"[no lines: the file has {len(lines)}]"

    def _grep(self, pattern: str, ref: str) -> str:
        p = subprocess.run(
            ["git", "grep", "-nIE", "-e", pattern, ref, "--", "src", "docs", "CHANGES.md", "tests"],
            cwd=self.repo.path, capture_output=True, text=True, errors="replace",
        )
        if p.returncode > 1:
            return f"grep error: {p.stderr.strip()}"
        hits = [h.removeprefix(ref + ":")[:300] for h in p.stdout.splitlines()]
        if not hits:
            return "no matches"
        more = f"\n[truncated: {len(hits) - MAX_HITS} more matches]" if len(hits) > MAX_HITS else ""
        return "\n".join(hits[:MAX_HITS]) + more

    def grep(self, pattern: str) -> str:
        return self._grep(pattern, self.repo.commit)

    def check_upstream(self, pattern: str) -> str:
        return self._grep(pattern, self.upstream)

    def run_probe(self, code: str) -> str:
        r = self.container.exec("python", "-c", code, timeout=20)
        return clip(f"exit {r.code}\n{r.out}")

    def tools(self) -> list[Tool]:
        return [
            Tool("outline", "Classes and signatures of one source file.", FileArg, self.outline),
            Tool("find_symbol", "Source of a class, function or constant.", NameArg, self.find_symbol),
            Tool("read_file", f"Numbered lines of a file, at most {MAX_LINES}.", ReadArgs, self.read_file),
            Tool("grep", "Search the base commit (src, docs, tests, changelog).", PatternArg, self.grep),
            Tool("check_upstream", "Search the latest click main branch. Use it to check novelty.",
                 PatternArg, self.check_upstream),
            Tool("run_probe", "Run Python against click at the base commit, offline. Required for "
                 "any claim about current behaviour.", ProbeArgs, self.run_probe),
        ]
