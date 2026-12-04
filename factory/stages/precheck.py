"""Deterministic pre-checks (CLAUDE.md section 8), run inside the task image."""
import json
from dataclasses import dataclass, field
from pathlib import Path

from .. import docker_utils
from ..config import load
from ..docker_utils import Container
from ..repo import SOURCE_DIR, patch_paths


@dataclass
class Check:
    name: str
    ok: bool
    detail: str = ""


@dataclass
class PrecheckResult:
    checks: list[Check] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return bool(self.checks) and all(c.ok for c in self.checks)

    def add(self, name: str, problem: str | list[str]) -> bool:
        """Record a check; an empty problem means it passed."""
        if isinstance(problem, list):
            more = f"\n... and {len(problem) - 20} more" if len(problem) > 20 else ""
            problem = "\n".join(problem[:20]) + more
        self.checks.append(Check(name, not problem, problem))
        return not problem

    def feedback(self) -> str:
        return "\n\n".join(f"{c.name} failed:\n{c.detail}" for c in self.checks if not c.ok)


@dataclass
class Split:
    fail_to_pass: list[str]
    pass_to_pass: list[str]
    rejected: list[str]


def split(before: dict[str, str], after: dict[str, str]) -> Split:
    """Classify new tests by outcome before and after the patch."""
    f2p, p2p, rejected = [], [], []
    for test in sorted(before.keys() | after.keys()):
        b, a = before.get(test, "missing"), after.get(test, "missing")
        if a == "passed" and b in ("failed", "error", "missing"):
            f2p.append(test)
        elif a == b == "passed":
            p2p.append(test)
        else:
            rejected.append(f"{test}: {b} before, {a} after")
    return Split(f2p, p2p, rejected)


def compute_pass_to_pass(image: str) -> list[str]:
    """Existing tests that pass in two full runs, each in a fresh container."""
    runs = []
    for _ in range(2):
        with Container(image) as c:
            runs.append(c.pytest()[0])
    first, second = runs
    return sorted(t for t in first if first[t] == second.get(t) == "passed")


def _install_test(c: Container, test_file: Path) -> str:
    c.copy_in(test_file, f"/app/tests/{test_file.name}")
    return f"tests/{test_file.name}"


def _apply(c: Container, patch: Path) -> str:
    """Apply the patch; return the error text, empty on success."""
    c.copy_in(patch, "/tmp/feature.patch")
    checked = c.exec("git", "apply", "--check", "/tmp/feature.patch")
    if not checked.ok:
        return checked.out
    applied = c.exec("git", "apply", "/tmp/feature.patch")
    return "" if applied.ok else applied.out


def compute_split(image: str, patch: Path, test_file: Path) -> Split:
    with Container(image) as c:
        target = _install_test(c, test_file)
        before, _ = c.pytest(target)
        if error := _apply(c, patch):
            raise docker_utils.DockerError(error)
        after, _ = c.pytest(target)
    return split(before, after)


def precheck(task_dir: Path) -> PrecheckResult:
    r = PrecheckResult()
    tests = task_dir / "tests"
    patch = task_dir / "solution" / "feature.patch"
    test_file = next(tests.glob("test_task*.py"))
    f2p = json.loads((tests / "fail_to_pass.json").read_text())
    p2p = json.loads((tests / "pass_to_pass.json").read_text())
    r.add("fail_to_pass not empty", "" if f2p else "fail_to_pass.json is empty.")
    r.add("lists disjoint", sorted(set(f2p) & set(p2p)))
    r.add(
        "patch is source-only",
        sorted(p for p in patch_paths(patch.read_text()) if not p.startswith(SOURCE_DIR + "/")),
    )
    image = docker_utils.build(task_dir / "environment", f"tf-{task_dir.name}".lower())

    with Container(image) as c:
        target = _install_test(c, test_file)
        before, out = c.pytest(target)
        r.add("fail before", [f"{t} passes on base" for t in f2p if before.get(t) == "passed"])
        base, _ = c.pytest(f"--ignore={target}")
        new_p2p = [t for t in p2p if t.startswith(target + "::")]
        r.add(
            "pass_to_pass passes on base",
            [t for t in p2p if {**base, **before}.get(t) != "passed"],
        )

    with Container(image) as c:
        if not r.add("patch applies", _apply(c, patch)):
            return r
        target = _install_test(c, test_file)
        r.add("node ids exist", sorted({*f2p, *p2p} - c.collect()))
        after, out = c.pytest(target)
        failing = [t for t in f2p if after.get(t) != "passed"]
        r.add("pass after", failing and "\n".join(failing[:20]) + "\n" + out[-3000:])
        s = split(before, after)
        r.add("split: no rejected tests", s.rejected)
        r.add("split: fail_to_pass matches", sorted(set(s.fail_to_pass) ^ set(f2p)))
        r.add("split: new pass_to_pass matches", sorted(set(s.pass_to_pass) ^ set(new_p2p)))
        full, out = c.pytest()
        broken = [t for t in p2p if full.get(t) != "passed"]
        r.add("no regressions", broken and "\n".join(broken[:20]) + "\n" + out[-3000:])
        unstable = set()
        for _ in range(load()["stability_runs"]):
            again, _ = c.pytest(target)
            unstable |= {t for t in after.keys() | again.keys() if after.get(t) != again.get(t)}
        r.add("stable over repeated runs", sorted(unstable))
    return r
