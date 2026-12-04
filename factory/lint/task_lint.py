"""Submission linter (CLAUDE.md section 11)."""
import json
import re
import tomllib
from pathlib import Path

import yaml

from ..config import ROOT, load
from ..repo import SOURCE_DIR, added_lines, patch_paths
from ..stages.package import test_file_name
from .test_lint import lint_tests

SECRET = re.compile(
    r"sk-ant-[\w-]{8,}|sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{20,}"
    r"|github_pat_\w{20,}|-----BEGIN [A-Z ]*PRIVATE KEY"
)
HOST_PATH = re.compile(r"/home/\w+/|/mnt/[a-z]/|/Users/\w+/|[A-Z]:\\\\?Users")


def leaked_lines(patch: str, instruction: str) -> list[str]:
    """Patch lines longer than 20 characters that appear in the instruction."""
    lines = {line.strip() for line in added_lines(patch)}
    return sorted(x for x in lines if len(x) > 20 and x in instruction)


def lint_task(task_dir: Path, spec: dict) -> list[str]:
    cfg = load()
    sha = cfg["repo"]["base_commit"]
    errors: list[str] = []
    test_name = test_file_name(spec)
    required = {
        "task.toml", "instruction.md", "environment/Dockerfile", "solution/solve.sh",
        "solution/feature.patch", "tests/test.sh", "tests/grade.py", f"tests/{test_name}",
        "tests/fail_to_pass.json", "tests/pass_to_pass.json",
    }
    present = {
        str(p.relative_to(task_dir))
        for p in task_dir.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts
    }
    errors += [f"missing {n}" for n in sorted(required - present)]
    errors += [f"unexpected file {n}" for n in sorted(present - required)]
    if required - present:
        return errors

    text = {n: (task_dir / n).read_bytes().decode() for n in required}
    for name, body in sorted(text.items()):
        if "\r\n" in body:
            errors.append(f"{name} has CRLF line endings")
        if SECRET.search(body):
            errors.append(f"{name} may contain a secret")
        if HOST_PATH.search(body) and name != "tests/pass_to_pass.json":
            errors.append(f"{name} contains a host path")
    for name in ("solution/solve.sh", "tests/test.sh"):
        if not (task_dir / name).stat().st_mode & 0o100:
            errors.append(f"{name} is not executable")

    docker = text["environment/Dockerfile"]
    if sha not in docker:
        errors.append("Dockerfile does not use the full base commit hash")
    if re.search(r"^\s*(COPY|ADD)\b", docker, re.M | re.I):
        errors.append("Dockerfile copies files in")
    if "@sha256:" not in docker.splitlines()[0]:
        errors.append("Dockerfile base image is not pinned by digest")
    for tool in ("pytest", "pytest-json-report"):
        if not re.search(rf"\b{tool}==\d", docker):
            errors.append(f"Dockerfile does not pin {tool}")

    toml = tomllib.loads(text["task.toml"])
    meta = toml.get("metadata", {})
    if toml.get("verifier", {}).get("environment_mode") != "shared":
        errors.append('task.toml: environment_mode must be "shared"')
    if meta.get("base_commit") != sha:
        errors.append("task.toml: wrong base_commit")
    if meta.get("license") != cfg["repo"]["license"]:
        errors.append("task.toml: wrong license")
    if not meta.get("repo"):
        errors.append("task.toml: no repo")
    if meta.get("category") not in cfg["categories"]:
        errors.append("task.toml: unknown category")

    f2p = json.loads(text["tests/fail_to_pass.json"])
    p2p = json.loads(text["tests/pass_to_pass.json"])
    if not f2p:
        errors.append("fail_to_pass is empty")
    if not p2p:
        errors.append("pass_to_pass is empty")
    if set(f2p) & set(p2p):
        errors.append("fail_to_pass and pass_to_pass overlap")
    if any(not t.startswith(f"tests/{test_name}::") for t in f2p):
        errors.append("fail_to_pass has ids outside the task's test file")

    patch = text["solution/feature.patch"]
    errors += [
        f"patch touches {p}"
        for p in sorted(patch_paths(patch))
        if not p.startswith(SOURCE_DIR + "/")
    ]
    size, limit = len([x for x in added_lines(patch) if x.strip()]), cfg["feature_lines"]
    if not limit["min"] <= size <= limit["max"]:
        errors.append(f"patch adds {size} lines, outside {limit['min']}-{limit['max']}")
    errors += [
        f"instruction shares a patch line: {x!r}"
        for x in leaked_lines(patch, text["instruction.md"])
    ]
    if re.search(r"\b\w+\.py\b|src/click", text["instruction.md"]):
        errors.append("instruction names a source file")
    errors += [f"{test_name}: {e}" for e in lint_tests(text[f"tests/{test_name}"], spec)]
    return errors


def lint_all(tasks_dir: Path = ROOT / "tasks", specs_dir: Path = ROOT / "specs") -> dict:
    """{task name: errors}; "all tasks" holds cross-task errors."""
    result: dict[str, list[str]] = {}
    seen: dict[tuple[str, str], str] = {}
    cross: list[str] = []
    for task_dir in sorted(p for p in tasks_dir.glob("task_*") if p.is_dir()):
        spec_file = specs_dir / f"{task_dir.name}.yaml"
        if not spec_file.exists():
            result[task_dir.name] = [f"no spec {spec_file.name}"]
            continue
        spec = yaml.safe_load(spec_file.read_text())
        result[task_dir.name] = lint_task(task_dir, spec)
        for key in ("slug", "category"):
            other = seen.setdefault((key, spec[key]), task_dir.name)
            if other != task_dir.name:
                cross.append(f"{task_dir.name} and {other} share {key} {spec[key]}")
    if not result:
        cross.append("no tasks found")
    if cross:
        result["all tasks"] = cross
    return result
