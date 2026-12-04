"""Clone, checkout, search/replace edits, patch creation, reset."""
import re
import subprocess
from pathlib import Path

SOURCE_DIR = "src/click"


class RepoError(Exception):
    """A git or edit failure; the text is usable as LLM feedback."""


def _git(*args: str, cwd: Path | None = None) -> str:
    p = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if p.returncode != 0:
        raise RepoError(f"git {args[0]} failed: {p.stderr.strip()}")
    return p.stdout


def patch_paths(patch: str) -> set[str]:
    """Every path a patch touches, on either side."""
    paths = set()
    for a, b in re.findall(r"^diff --git a/(.+) b/(.+)$", patch, re.M):
        paths |= {a, b}
    return paths


def added_lines(patch: str) -> list[str]:
    return [
        line[1:]
        for line in patch.splitlines()
        if line.startswith("+") and not line.startswith("+++")
    ]


class Repo:
    def __init__(self, path: Path | str, commit: str):
        self.path = Path(path).resolve()
        self.commit = commit

    @classmethod
    def clone(cls, url: str, commit: str, dest: Path | str) -> "Repo":
        _git("clone", "-q", url, str(dest))
        repo = cls(dest, commit)
        repo.reset()
        return repo

    def reset(self) -> None:
        _git("reset", "-q", "--hard", cwd=self.path)
        _git("clean", "-fdxq", cwd=self.path)
        _git("checkout", "-q", "--detach", self.commit, cwd=self.path)

    def head(self) -> str:
        return _git("rev-parse", "HEAD", cwd=self.path).strip()

    def _source_file(self, file: str) -> Path:
        target = (self.path / file).resolve()
        if not target.is_relative_to(self.path / SOURCE_DIR):
            raise RepoError(f"{file} is outside {SOURCE_DIR}; only source may be edited.")
        return target

    def edit(self, file: str, search: str, replace: str) -> None:
        """Replace the single occurrence of *search*. Empty *search* creates a file."""
        target = self._source_file(file)
        if not search:
            if target.exists():
                raise RepoError(f"{file} already exists; give a search text.")
            target.write_text(replace)
            return
        if not target.is_file():
            raise RepoError(f"{file} does not exist.")
        text = target.read_text()
        count = text.count(search)
        if count != 1:
            raise RepoError(f"Search text occurs {count} times in {file}; need exactly 1.")
        target.write_text(text.replace(search, replace))

    def make_patch(self) -> str:
        """Source-only diff against the base commit, including new files."""
        _git("add", "-N", ".", cwd=self.path)
        return _git(
            "diff", "--no-color", "--no-ext-diff", self.commit, "--", SOURCE_DIR,
            cwd=self.path,
        )

    def apply_check(self, patch: str) -> None:
        """Raise RepoError unless the patch applies to a clean base checkout."""
        self.reset()
        p = subprocess.run(
            ["git", "apply", "--check", "-"],
            cwd=self.path, input=patch, capture_output=True, text=True,
        )
        if p.returncode != 0:
            raise RepoError(f"Patch does not apply: {p.stderr.strip()}")

    def apply(self, patch: str) -> None:
        self.apply_check(patch)
        subprocess.run(
            ["git", "apply", "-"], cwd=self.path, input=patch, text=True, check=True
        )


def base_repo() -> Repo:
    """A cached clone at the base commit, with the pinned upstream commit available."""
    from .config import ROOT, load

    cfg = load()["repo"]
    dest = ROOT / "cache" / "click"
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        return Repo.clone(cfg["url"], cfg["base_commit"], dest)
    repo = Repo(dest, cfg["base_commit"])
    repo.reset()
    return repo
