"""Runs the real grade.py template with remapped paths and a fake pytest."""
import json
import subprocess
import sys

import pytest

from factory.stages.package import TEMPLATES


@pytest.fixture
def grade(tmp_path):
    def run(f2p, p2p, report, stale=None):
        for d in ("app", "tests", "logs", "tmp", "bin"):
            (tmp_path / d).mkdir(exist_ok=True)
        if f2p is not None:
            (tmp_path / "tests/fail_to_pass.json").write_text(json.dumps(f2p))
        (tmp_path / "tests/pass_to_pass.json").write_text(json.dumps(p2p))
        if stale is not None:
            (tmp_path / "tmp/report.json").write_text(stale)
        # cwd is /app, so `-m pytest` finds this module first.
        body = "" if report is None else (
            f"open({str(tmp_path / 'tmp/report.json')!r}, 'w').write({report!r})"
        )
        (tmp_path / "app/pytest.py").write_text(body + "\n")
        src = (TEMPLATES / "grade.py").read_text()
        for d in ("tmp", "app", "tests", "logs"):  # tmp first: tmp_path is in it
            src = src.replace(f'"/{d}', f'"{tmp_path}/{d}')
        (tmp_path / "grade.py").write_text(src)
        subprocess.run([sys.executable, tmp_path / "grade.py"], check=True,
                       capture_output=True)
        return float((tmp_path / "logs/verifier/reward.txt").read_text())

    return run


def report(**outcomes):
    return json.dumps(
        {"tests": [{"nodeid": k, "outcome": v} for k, v in outcomes.items()]}
    )


def test_all_pass(grade):
    assert grade(["a", "b"], ["p"], report(a="passed", b="passed", p="passed")) == 1.0


def test_partial(grade):
    assert grade(["a", "b"], ["p"], report(a="passed", b="failed", p="passed")) == 0.5


def test_regression_is_zero(grade):
    assert grade(["a"], ["p"], report(a="passed", p="failed")) == 0.0


def test_missing_p2p_is_zero(grade):
    assert grade(["a"], ["p"], report(a="passed")) == 0.0


def test_skipped_is_not_passed(grade):
    assert grade(["a"], [], report(a="skipped")) == 0.0


def test_empty_f2p(grade):
    assert grade([], ["p"], report(p="passed")) == 0.0


def test_missing_f2p_file(grade):
    assert grade(None, [], report(a="passed")) == 0.0


def test_no_report(grade):
    assert grade(["a"], [], None) == 0.0


def test_stale_report_is_ignored(grade):
    assert grade(["a"], [], None, stale=report(a="passed")) == 0.0


def test_garbage_report(grade):
    assert grade(["a"], [], "not json") == 0.0
