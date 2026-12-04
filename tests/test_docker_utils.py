"""Docker command construction, without a Docker daemon."""
import subprocess
from pathlib import Path

import pytest

from factory import docker_utils
from factory.docker_utils import LABEL, Container, image_tag
from factory.stages import harbor_gate


@pytest.fixture
def calls(monkeypatch):
    seen = []

    def fake(argv, **kw):
        seen.append((argv, kw))
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.setattr(subprocess, "run", fake)
    return seen


def test_build_is_labelled(calls):
    docker_utils.build(Path("ctx"), "tf-x")
    argv = calls[0][0]
    assert argv[:2] == ["docker", "build"] and argv[argv.index("--label") + 1] == LABEL


def test_container_is_labelled_offline_and_removed(calls):
    with Container("img") as c:
        c.exec("true")
    run, exe, rm = (a for a, _ in calls)
    assert run[run.index("--label") + 1] == LABEL
    assert run[run.index("--network") + 1] == "none"
    assert "--init" in run and run[-3:] == ["img", "sleep", "infinity"]
    assert exe[:2] == ["docker", "exec"] and "timeout" in exe
    assert rm == ["docker", "rm", "-f", c.name]


def test_project_docker_config(monkeypatch, tmp_path):
    monkeypatch.delenv("DOCKER_CONFIG", raising=False)
    monkeypatch.setattr(docker_utils, "ROOT", tmp_path)
    assert "DOCKER_CONFIG" not in docker_utils.docker_env()
    (tmp_path / ".docker").mkdir()
    (tmp_path / ".docker/config.json").write_text("{}")
    assert docker_utils.docker_env()["DOCKER_CONFIG"] == str(tmp_path / ".docker")
    monkeypatch.setenv("DOCKER_CONFIG", "/elsewhere")
    assert docker_utils.docker_env()["DOCKER_CONFIG"] == "/elsewhere"


def test_image_tag():
    assert image_tag(Path("tasks/Task_01")) == "tf-task_01"


def test_judges_command():
    argv = harbor_gate.command(Path("/t/task_01"), "nop", Path("/o"))
    assert Path(argv[0]).name == "harbor"
    assert argv[1:] == ["run", "-p", "/t/task_01", "-a", "nop", "-k", "1", "-o", "/o",
                        "--no-delete", "-y"]


def test_compose_project_matches_harbor():
    assert harbor_gate.compose_project("task_01__AbC") == "task_01__abc__env"


def test_find_job(tmp_path):
    assert harbor_gate.find_job(tmp_path / "missing") is None
    assert harbor_gate.find_job(tmp_path) is None
    (tmp_path / "2026-12-04__10-00-00").mkdir()
    assert harbor_gate.find_job(tmp_path).name == "2026-12-04__10-00-00"
    (tmp_path / "other").mkdir()
    assert harbor_gate.find_job(tmp_path) is None


def test_cleanup_only_touches_the_trial(calls, tmp_path):
    (tmp_path / "task_01__Xy").mkdir()
    (tmp_path / "result.json").write_text("{}")
    harbor_gate.cleanup(tmp_path)
    filters = [a[a.index("--filter") + 1] for a, _ in calls if "--filter" in a]
    project = "task_01__xy__env"
    assert filters == [f"label=com.docker.compose.project={project}"] * 2 + [
        f"reference={project}-*"]
    harbor_gate.cleanup(None)
