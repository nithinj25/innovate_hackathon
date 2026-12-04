import shutil

import pytest

from factory.lint.task_lint import lint_all, lint_task
from factory.stages.package import read_task, write_task


@pytest.fixture
def copy(tmp_path, task_01, spec):
    return write_task(read_task(task_01, spec), tmp_path / "task_01")


def test_round_trip_is_identical(copy, task_01):
    files = lambda d: {  # noqa: E731
        str(p.relative_to(d)): (p.read_bytes(), p.stat().st_mode & 0o777)
        for p in d.rglob("*") if p.is_file() and "__pycache__" not in p.parts
    }
    assert files(copy) == files(task_01)


def test_golden_lints_clean(copy, spec):
    assert lint_task(copy, spec) == []


def test_write_replaces_old_folder(copy, task_01, spec):
    (copy / "stray.txt").write_text("x")
    write_task(read_task(task_01, spec), copy)
    assert not (copy / "stray.txt").exists()


def edit(path, old, new):
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new), newline="")


@pytest.mark.parametrize(
    ("file", "old", "new", "expect"),
    [
        ("task.toml", '"shared"', '"separate"', "environment_mode"),
        ("task.toml", "BSD-3-Clause", "MIT", "license"),
        ("task.toml", "parameter_types", "other", "category"),
        ("environment/Dockerfile", "WORKDIR /app", "COPY . /app", "copies files"),
        ("environment/Dockerfile", "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1", "cf19179", "full base commit"),
        ("environment/Dockerfile", "pytest==9.2.0", "pytest", "pin pytest"),
        ("environment/Dockerfile", "@sha256:", ":", "digest"),
        ("instruction.md", "# Add", "    return timedelta(\nclass Duration(ParamType[timedelta]):\n# Add", "shares a patch line"),
        ("instruction.md", "# Add", "See types.py\n# Add", "source file"),
        ("instruction.md", "# Add", "sk-ant-abcdefgh1234\n# Add", "secret"),
        ("instruction.md", "# Add", "/home/someone/x\n# Add", "host path"),
        ("instruction.md", "\n", "\r\n", "CRLF"),
        ("solution/feature.patch", "src/click/__init__.py", "tests/evil.py", "patch touches"),
        ("tests/fail_to_pass.json", "tests/test_task01_duration.py", "tests/test_basic.py", "outside the task"),
    ],
)
def test_lint_catches(copy, spec, file, old, new, expect):
    edit(copy / file, old, new)
    assert any(expect in e for e in lint_task(copy, spec)), lint_task(copy, spec)


def test_lint_catches_structure(copy, spec):
    (copy / "extra.txt").write_text("x")
    (copy / "tests/test.sh").chmod(0o644)
    errors = lint_task(copy, spec)
    assert "unexpected file extra.txt" in errors
    assert "tests/test.sh is not executable" in errors
    (copy / "task.toml").unlink()
    assert "missing task.toml" in lint_task(copy, spec)


def test_lint_all_cross_checks(copy, tmp_path, spec):
    import yaml

    specs = tmp_path / "specs"
    specs.mkdir()
    (specs / "task_01.yaml").write_text(yaml.safe_dump(spec))
    assert lint_all(tmp_path, specs) == {"task_01": []}
    shutil.copytree(copy, tmp_path / "task_02")
    (specs / "task_02.yaml").write_text(yaml.safe_dump(spec))
    assert any("share category" in e for e in lint_all(tmp_path, specs)["all tasks"])
    assert "all tasks" in lint_all(tmp_path / "none", specs)
