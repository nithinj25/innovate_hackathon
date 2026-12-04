"""Writes a complete task folder from its parts."""
import json
import shutil
from dataclasses import dataclass
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from ..config import ROOT, load

TEMPLATES = ROOT / "factory" / "templates"


@dataclass
class TaskParts:
    spec: dict
    patch: str
    test_source: str
    instruction: str
    fail_to_pass: list[str]
    pass_to_pass: list[str]


def test_file_name(spec: dict) -> str:
    number = spec["id"].removeprefix("task_")
    return f"test_task{number}_{spec['slug']}.py"


def write_task(parts: TaskParts, dest: Path) -> Path:
    cfg, spec = load(), parts.spec
    env = Environment(
        loader=FileSystemLoader(TEMPLATES), undefined=StrictUndefined,
        keep_trailing_newline=True, autoescape=False,
    )
    # Not jinja's default tojson: that one escapes for HTML.
    env.filters["tojson"] = json.dumps
    values = {
        "task_id": spec["id"], "slug": spec["slug"], "title": spec["title"],
        "category": spec["category"], "repo_url": cfg["repo"]["url"],
        "repo_web": cfg["repo"]["url"].removesuffix(".git"),
        "base_commit": cfg["repo"]["base_commit"], "license": cfg["repo"]["license"],
        **cfg["docker"],
    }

    def render(name: str) -> str:
        return env.get_template(name).render(values)

    def dump(ids: list[str]) -> str:
        return json.dumps(sorted(ids), indent=1) + "\n"

    files = {
        "task.toml": render("task.toml.j2"),
        "instruction.md": parts.instruction,
        "environment/Dockerfile": render("Dockerfile.j2"),
        "solution/solve.sh": (TEMPLATES / "solve.sh").read_text(),
        "solution/feature.patch": parts.patch,
        "tests/test.sh": render("test.sh.j2"),
        "tests/grade.py": (TEMPLATES / "grade.py").read_text(),
        f"tests/{test_file_name(spec)}": parts.test_source,
        "tests/fail_to_pass.json": dump(parts.fail_to_pass),
        "tests/pass_to_pass.json": dump(parts.pass_to_pass),
    }
    if dest.exists():
        shutil.rmtree(dest)
    for name, text in files.items():
        path = dest / name
        path.parent.mkdir(parents=True, exist_ok=True)
        # A patch may contain CRs that belong to the source; leave it alone.
        if not name.endswith(".patch"):
            text = text.replace("\r\n", "\n")
        path.write_text(text, newline="")
        path.chmod(0o755 if name.endswith(".sh") else 0o644)
    return dest


def read_task(task_dir: Path, spec: dict) -> TaskParts:
    """The inverse of write_task."""
    tests = task_dir / "tests"
    return TaskParts(
        spec=spec,
        patch=(task_dir / "solution/feature.patch").read_bytes().decode(),
        test_source=(tests / test_file_name(spec)).read_text(),
        instruction=(task_dir / "instruction.md").read_text(),
        fail_to_pass=json.loads((tests / "fail_to_pass.json").read_text()),
        pass_to_pass=json.loads((tests / "pass_to_pass.json").read_text()),
    )
