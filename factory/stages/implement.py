"""Implementer agent loop and arbiter.

The implementer edits src/click in the cached base checkout through tools, and runs the
feature tests and click's suite in a clean task container. Its "done" is ignored: after
every round the factory re-runs the gates itself and feeds failures into the next round.
"""
import hashlib
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

from ..config import ROOT, load
from ..docker_utils import Container
from ..knowledge.l0_map import CodeMap
from ..knowledge.tools import FileArg, NameArg, PatternArg, ProbeArgs, ReadArgs, Toolbox
from ..llm import LLM, Tool
from ..repo import Repo, RepoError, added_lines
from ..schemas import Verdict

PROMPT = ROOT / "factory" / "prompts" / "implement.md"


class EditArgs(BaseModel):
    file: str = Field(description="Path under src/click, e.g. src/click/types.py")
    search: str = Field(description="Exact text that occurs once; empty to create a new file")
    replace: str = Field(description="Replacement text")


class NoArgs(BaseModel):
    pass


def clip(text: str) -> str:
    limit = load()["tool_output_chars"]
    if len(text) <= limit:
        return text
    return f"[first {len(text) - limit} characters cut]\n" + text[-limit:]


class Sandbox:
    """A task container that mirrors the working tree's src/click on demand."""

    def __init__(self, container: Container, repo: Repo, test_file: Path | None, work: Path):
        """Without *test_file* the hidden tests never enter the container (solvability)."""
        self.c, self.repo, self.work = container, repo, work
        self.target = f"tests/{test_file.name}" if test_file else ""
        if test_file:
            container.copy_in(test_file, f"/app/{self.target}")

    def sync(self) -> str:
        """Reset src in the container and apply the current patch; return an error or ''."""
        self.c.exec("git", "checkout", "-q", "--", "src")
        self.c.exec("git", "clean", "-fdq", "src")
        patch = self.repo.make_patch()
        if not patch:
            return ""
        file = self.work / "current.patch"
        file.write_text(patch)
        self.c.copy_in(file, "/tmp/current.patch")
        r = self.c.exec("git", "apply", "/tmp/current.patch")
        return "" if r.ok else f"patch does not apply: {r.out}"

    def feature(self) -> tuple[dict[str, str], str]:
        return self.c.pytest(self.target)

    def suite(self) -> tuple[dict[str, str], str]:
        return self.c.pytest(*([f"--ignore={self.target}"] if self.target else []))

    def explain(self, tests: list[str]) -> str:
        """Short tracebacks of a few failing tests."""
        _, out = self.c.pytest("--tb=short", "-p", "no:randomly", *tests[:5])
        return out

    def probe(self, code: str) -> str:
        r = self.c.exec("python", "-c", code, timeout=20)
        return f"exit {r.code}\n{r.out}"


@dataclass
class GateReport:
    problems: list[str] = field(default_factory=list)
    output: str = ""

    @property
    def ok(self) -> bool:
        return not self.problems


def summarise(outcomes: dict[str, str]) -> str:
    counts: dict[str, int] = {}
    for o in outcomes.values():
        counts[o] = counts.get(o, 0) + 1
    return ", ".join(f"{n} {o}" for o, n in sorted(counts.items())) or "no tests ran"


def gate(box: Sandbox, base_passing: list[str]) -> GateReport:
    """Code gates after a round: feature tests, regressions, patch size."""
    r = GateReport()
    if error := box.sync():
        r.problems.append(error)
        return r
    patch = box.repo.make_patch()
    size = len([x for x in added_lines(patch) if x.strip()])
    lo, hi = load()["feature_lines"]["min"], load()["feature_lines"]["max"]
    if not lo <= size <= hi:
        r.problems.append(f"the patch adds {size} non-blank lines; it must add {lo} to {hi}")
    feature, out = box.feature()
    failing = sorted(t for t, o in feature.items() if o != "passed")
    if not feature or failing:
        r.problems.append(f"feature tests: {summarise(feature)}; failing: {failing[:20]}")
        r.output = out
    suite, out = box.suite()
    broken = sorted(t for t in base_passing if suite.get(t) != "passed")
    if broken:
        r.problems.append(f"{len(broken)} existing click tests now fail: {broken[:20]}. "
                          "Existing tests are fixed: change the code, not the tests.")
        r.output = (r.output + "\n" + box.explain(broken))[-20000:]
    return r


def tools(repo: Repo, code: CodeMap, box: Sandbox, base_passing: list[str]) -> list[Tool]:
    kb = Toolbox(repo, code, box.c, load()["repo"]["upstream_commit"])

    def edit_file(file: str, search: str, replace: str) -> str:
        repo.edit(file, search, replace)
        return f"edited {file}"

    def run_tests() -> str:
        if error := box.sync():
            return error
        outcomes, out = box.feature()
        return clip(f"{summarise(outcomes)}\n\n{out}")

    def run_regressions() -> str:
        if error := box.sync():
            return error
        suite, _ = box.suite()
        broken = sorted(t for t in base_passing if suite.get(t) != "passed")
        if not broken:
            return "0 existing tests fail"
        return clip(f"{len(broken)} existing tests fail" + "".join(f"\n{t}" for t in broken[:50])
                    + "\n\n" + box.explain(broken))

    def run_probe(code: str) -> str:
        if error := box.sync():
            return error
        return clip(box.probe(code))

    return [
        Tool("outline", "Classes and signatures of one source file (base commit).",
             FileArg, kb.outline),
        Tool("find_symbol", "Source of a class, function or constant (base commit).",
             NameArg, kb.find_symbol),
        Tool("read_file", "Numbered lines of a file, including your edits.",
             ReadArgs, kb.read_file),
        Tool("grep", "Search the base commit (src, docs, tests, changelog).",
             PatternArg, kb.grep),
        Tool("edit_file", "Replace one exact occurrence of text in a file under src/click.",
             EditArgs, edit_file),
        Tool("run_tests", "Run the hidden feature tests against your edits.", NoArgs, run_tests),
        Tool("run_regressions", "Run click's existing test suite against your edits.",
             NoArgs, run_regressions),
        Tool("run_probe", "Run Python against click with your edits applied.",
             ProbeArgs, run_probe),
    ]


def implementer_spec(spec: dict) -> str:
    hidden = {"id", "existing_names"}
    return yaml.safe_dump({k: v for k, v in spec.items() if k not in hidden},
                          sort_keys=False, width=100)


@dataclass
class ImplResult:
    patch: str
    ok: bool
    rounds: int
    feedback: str
    history: list[dict] = field(default_factory=list)


def implement(spec: dict, test_source: str, llm: LLM, repo: Repo, code: CodeMap,
              image: str, base_passing: list[str], test_name: str) -> ImplResult:
    cfg = load()
    system = PROMPT.read_text().format(
        min_lines=cfg["feature_lines"]["min"], max_lines=cfg["feature_lines"]["max"])
    repo.reset()
    history: list[dict] = []
    with tempfile.TemporaryDirectory() as tmp, Container(image) as c:
        work = Path(tmp)
        test_file = work / test_name
        test_file.write_text(test_source)
        box = Sandbox(c, repo, test_file, work)
        toolset = tools(repo, code, box, base_passing)
        tests_id = hashlib.sha256(test_source.encode()).hexdigest()[:16]
        base = ("# Feature spec\n\n```yaml\n" + implementer_spec(spec) + "```\n"
                f"\nHidden test set: {tests_id}\n")
        prompt = base + "\nImplement it. Your edits start from a clean base checkout."
        report = GateReport(["not run"])
        for round_no in range(1, cfg["limits"]["max_impl_rounds"] + 1):
            result = llm.agent("implement", system, prompt, toolset)
            report = gate(box, base_passing)
            history.append({"round": round_no, "steps": result.steps, "stop": result.stop,
                            "problems": report.problems})
            if report.ok:
                return ImplResult(repo.make_patch(), True, round_no, "", history)
            feedback = "\n".join(f"- {p}" for p in report.problems)
            prompt = (base + "\nYour edits from the previous round are still in place. The "
                      "factory re-ran the checks and they failed:\n\n" + feedback
                      + "\n\nTest output:\n\n" + clip(report.output) + "\n\nFix it.")
        return ImplResult(repo.make_patch(), False, cfg["limits"]["max_impl_rounds"],
                          "\n".join(report.problems) + "\n" + clip(report.output), history)


def arbitrate(spec: dict, test_source: str, impl: ImplResult, llm: LLM) -> Verdict:
    """One call: when code and tests still disagree, who is wrong?"""
    prompt = (
        "# Spec\n\n```yaml\n" + implementer_spec(spec) + "```\n\n"
        "# Tests\n\n```python\n" + test_source + "```\n\n"
        "# Implementation patch\n\n```diff\n" + impl.patch + "```\n\n"
        "# Remaining failures\n\n" + impl.feedback
    )
    return llm.json(
        "arbiter",
        "You arbitrate between a feature spec, its tests and an implementation that still "
        "fails them. click's existing tests are fixed and always right: if any of them "
        "fail, fault is 'code' when the spec can be met without breaking them and "
        "'instruction' when the spec itself requires breaking them. Otherwise decide which "
        "one is wrong. fault='test' if a hidden feature test asserts something the "
        "spec does not state or contradicts it; fault='code' if the implementation departs "
        "from the spec; fault='instruction' if the spec itself is ambiguous; 'unsure' "
        "otherwise. ok is true only when the tests are a fair reading of the spec. Give the "
        "precise reason, naming the tests involved.",
        prompt, Verdict,
    )


__all__ = ["implement", "arbitrate", "ImplResult", "RepoError"]
