"""Runs Harbor nop and oracle with the judges' command and reads the rewards.

    harbor run -p <task_dir> -a nop|oracle -k 1 -o <out_dir> --no-delete -y

`--no-delete` still runs `docker compose down` (containers and network go) but keeps the
image Compose built, tagged `<trial>__env-main`: one per trial, so they pile up.
`cleanup()` removes that trial's containers, networks and image, matched by the trial's
own compose project name only. Layers stay cached, so the next build is still fast.
"""
import json
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from ..config import ROOT, load
from ..docker_utils import docker_env

EXPECTED = {"nop": 0.0, "oracle": 1.0}
TIMEOUT = load()["harbor"]["timeout_sec"]


@dataclass
class HarborResult:
    agent: str
    reward: float | None
    error: str = ""
    log: str = ""
    seconds: float = 0.0
    out_dir: str = ""

    @property
    def ok(self) -> bool:
        return self.reward == EXPECTED[self.agent] and not self.error


def read_trial(job_dir: Path) -> tuple[float | None, str, str]:
    """(reward, error, verifier log) of the single trial in a job directory."""
    trials = sorted(p.parent for p in job_dir.glob("*/result.json"))
    if len(trials) != 1:
        return None, f"expected 1 trial in {job_dir}, found {len(trials)}", ""
    trial = trials[0]
    data = json.loads((trial / "result.json").read_text())
    log_file = trial / "verifier" / "test-stdout.txt"
    log = log_file.read_text(errors="replace")[-3000:] if log_file.exists() else ""
    info = data.get("exception_info")
    error = json.dumps(info)[:2000] if info else ""
    reward = ((data.get("verifier_result") or {}).get("rewards") or {}).get("reward")
    if reward is None:
        error = f"null reward: template bug. {error}".strip()
    return reward, error, log


def find_job(out_dir: Path) -> Path | None:
    """The one job directory Harbor wrote under *out_dir*."""
    jobs = [p for p in out_dir.iterdir() if p.is_dir()] if out_dir.is_dir() else []
    return jobs[0] if len(jobs) == 1 else None


def command(task_dir: Path, agent: str, out_dir: Path) -> list[str]:
    harbor = Path(sys.executable).parent / "harbor"
    return [
        str(harbor) if harbor.exists() else "harbor",
        "run", "-p", str(task_dir), "-a", agent, "-k", "1", "-o", str(out_dir),
        "--no-delete", "-y",
    ]


def compose_project(trial_name: str) -> str:
    """Harbor's compose project for a trial's environment (session id `<trial>__env`)."""
    from harbor.environments.docker.docker import _sanitize_docker_compose_project_name

    return _sanitize_docker_compose_project_name(f"{trial_name}__env")


def cleanup(job_dir: Path | None) -> None:
    """Remove what a trial left behind: only that trial's containers, networks, image."""
    if job_dir is None:
        return
    env = docker_env()

    def docker(*args: str) -> list[str]:
        p = subprocess.run(["docker", *args], capture_output=True, text=True, env=env)
        return p.stdout.split()

    for trial in (p for p in job_dir.iterdir() if p.is_dir()):
        project = compose_project(trial.name)
        label = f"label=com.docker.compose.project={project}"
        if ids := docker("ps", "-aq", "--filter", label):
            docker("rm", "-f", *ids)
        if ids := docker("network", "ls", "-q", "--filter", label):
            docker("network", "rm", *ids)
        if ids := docker("images", "-q", "--filter", f"reference={project}-*"):
            docker("rmi", "-f", *sorted(set(ids)))


def run_agent(task_dir: Path, agent: str, jobs_dir: Path | None = None) -> HarborResult:
    out_dir = (jobs_dir or ROOT / "jobs") / f"{task_dir.name}-{agent}-{time.time_ns()}"
    start = time.monotonic()
    try:
        p = subprocess.run(
            command(task_dir.resolve(), agent, out_dir),
            stdin=subprocess.DEVNULL, capture_output=True, text=True,
            timeout=TIMEOUT, env=docker_env(),
        )
    except subprocess.TimeoutExpired:
        cleanup(find_job(out_dir))
        return HarborResult(agent, None, f"harbor timed out after {TIMEOUT}s", out_dir=str(out_dir))
    job = find_job(out_dir)
    cleanup(job)
    if job is None:
        reward, error, log = None, f"no job directory in {out_dir}", ""
    else:
        reward, error, log = read_trial(job)
    if p.returncode != 0:
        error = f"harbor exit {p.returncode}: {(p.stdout + p.stderr)[-1500:]} {error}"
    return HarborResult(agent, reward, error, log, time.monotonic() - start, str(out_dir))


def harbor_gate(task_dir: Path) -> list[HarborResult]:
    return [run_agent(task_dir, agent) for agent in EXPECTED]
