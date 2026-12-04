"""Solvability: a different model solves each task from instruction.md alone.

The solver (model role `solvability`, which must differ from `implement`) gets the click
checkout and tools to read, edit, probe and run click's existing tests, but never the
hidden tests, the spec or the reference patch. Its patch is then graded in a fresh task
container exactly like Harbor's grader: any pass_to_pass failure gives 0.0, otherwise the
share of fail_to_pass tests that pass.

A reward strictly between 0 and 1, or a full score from a weaker model, are both useful
signals; 0.0 with an obviously reasonable attempt points at an unclear instruction.
"""
import json
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from ..config import ROOT, load
from ..docker_utils import Container, base_image
from ..knowledge.l0_map import CodeMap
from ..llm import LLM
from ..repo import Repo, added_lines
from ..stages import implement as impl
from ..stages.precheck import _apply, _install_test

PROMPT = ROOT / "factory" / "prompts" / "solve.md"
SOLVER_TOOLS = {"outline", "find_symbol", "read_file", "grep", "edit_file", "run_probe",
                "run_regressions"}


@dataclass
class SolveResult:
    task: str
    model: str
    reward: float
    f2p_passed: int
    f2p_total: int
    p2p_failed: list[str] = field(default_factory=list)
    lines_added: int = 0
    steps: int = 0
    stop: str = ""


def grade(image: str, test_file: Path, patch: str, f2p: list[str], p2p: list[str]) -> tuple[float, int, list[str]]:
    """Harbor's rule: any P2P failure -> 0.0, else the share of F2P passing."""
    with tempfile.TemporaryDirectory() as tmp, Container(image) as c:
        if patch:
            file = Path(tmp) / "solver.patch"
            file.write_text(patch)
            if _apply(c, file):
                return 0.0, 0, ["patch does not apply"]
        _install_test(c, test_file)
        outcomes, _ = c.pytest()
    passed = sum(outcomes.get(t) == "passed" for t in f2p)
    broken = [t for t in p2p if outcomes.get(t) != "passed"]
    reward = 0.0 if broken or not f2p else passed / len(f2p)
    return reward, passed, broken


def solve(task_dir: Path, llm: LLM, repo: Repo, code: CodeMap) -> SolveResult:
    tests = task_dir / "tests"
    test_file = next(tests.glob("test_task*.py"))
    f2p = json.loads((tests / "fail_to_pass.json").read_text())
    p2p = json.loads((tests / "pass_to_pass.json").read_text())
    base_passing = [t for t in p2p if not t.startswith(f"tests/{test_file.name}::")]
    instruction = (task_dir / "instruction.md").read_text()
    image = base_image()
    repo.reset()
    try:
        with tempfile.TemporaryDirectory() as tmp, Container(image) as c:
            box = impl.Sandbox(c, repo, None, Path(tmp))
            tools = [t for t in impl.tools(repo, code, box, base_passing) if t.name in SOLVER_TOOLS]
            result = llm.agent("solvability", PROMPT.read_text(),
                               "# Feature request\n\n" + instruction, tools)
        patch = repo.make_patch()
    finally:
        repo.reset()
    reward, passed, broken = grade(image, test_file, patch, f2p, p2p)
    return SolveResult(task_dir.name, llm.model("solvability"), reward, passed, len(f2p),
                       broken[:20], len([x for x in added_lines(patch) if x.strip()]),
                       result.steps, result.stop)


def check_models() -> str:
    """CLAUDE.md section 6: the solver must not be the implementer's model."""
    cfg = load()
    backend = cfg["llm"].get("backend", "api")
    models = cfg["models_claude_code"] if backend == "claude_code" else cfg["models"]
    if models["solvability"] == models["implement"]:
        return f"solvability and implement both use {models['implement']}"
    return ""
