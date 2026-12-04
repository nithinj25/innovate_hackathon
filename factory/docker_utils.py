"""Image build, container run, docker cp. No bind mounts (Docker-in-Docker safe)."""
import json
import os
import subprocess
import uuid
from dataclasses import dataclass
from pathlib import Path

from .config import ROOT, load

REPORT = "/tmp/factory-report.json"
# Every container and image the factory makes carries this label, so cleanup can
# never touch anything else on the machine.
LABEL = load()["docker"]["label"]
PYTEST = [
    "python", "-m", "pytest", "-p", "no:cacheprovider", "-q",
    "-W", "ignore::pytest.PytestUnknownMarkWarning",
]


class DockerError(Exception):
    pass


@dataclass
class Result:
    code: int
    out: str

    @property
    def ok(self) -> bool:
        return self.code == 0


def docker_env() -> dict[str, str]:
    """Use the project-local Docker config when there is one (see TECHNICAL.md)."""
    env = dict(os.environ)
    local = ROOT / ".docker"
    if "DOCKER_CONFIG" not in env and (local / "config.json").exists():
        env["DOCKER_CONFIG"] = str(local)
    return env


def _docker(*args: str, timeout: float = 600, check: bool = True) -> Result:
    try:
        p = subprocess.run(
            ["docker", *args], capture_output=True, text=True, errors="replace",
            timeout=timeout, env=docker_env(),
        )
    except subprocess.TimeoutExpired:
        if check:
            raise DockerError(f"docker {args[0]} timed out after {timeout}s") from None
        return Result(124, f"timed out after {timeout}s")
    result = Result(p.returncode, p.stdout + p.stderr)
    if check and not result.ok:
        raise DockerError(f"docker {args[0]} failed:\n{result.out[-3000:]}")
    return result


def image_tag(task_dir: Path) -> str:
    return f"tf-{task_dir.name}".lower()


def build(context: Path, tag: str) -> str:
    _docker("build", "-q", "--label", LABEL, "-t", tag, str(context), timeout=1200)
    return tag


class Container:
    """A throwaway container without network; use as a context manager."""

    def __init__(self, image: str, network: str = "none"):
        self.image = image
        self.network = network
        self.name = f"tf-{uuid.uuid4().hex[:12]}"

    def __enter__(self) -> "Container":
        _docker(
            "run", "-d", "--init", "--label", LABEL, "--network", self.network,
            "--name", self.name,
            self.image, "sleep", "infinity",
        )
        return self

    def __exit__(self, *exc) -> None:
        _docker("rm", "-f", self.name, check=False)

    def exec(self, *argv: str, timeout: float = 300, check: bool = False) -> Result:
        # -k: a timeout on the docker client alone would leave the process running.
        return _docker(
            "exec", "-w", "/app", "-e", "COLUMNS=80", self.name,
            "timeout", "-k", "5", str(int(timeout)), *argv,
            timeout=timeout + 30, check=check,
        )

    def copy_in(self, src: Path, dest: str) -> None:
        _docker("cp", str(src), f"{self.name}:{dest}")

    def copy_out(self, src: str, dest: Path) -> None:
        _docker("cp", f"{self.name}:{src}", str(dest))

    def _report(self, args: list[str], timeout: float) -> tuple[dict, str]:
        self.exec("rm", "-f", REPORT)
        run = self.exec(
            *PYTEST, "--json-report", f"--json-report-file={REPORT}", *args,
            timeout=timeout,
        )
        raw = self.exec("cat", REPORT)
        if not raw.ok:
            raise DockerError(f"pytest wrote no report:\n{run.out[-3000:]}")
        return json.loads(raw.out), run.out

    def pytest(self, *args: str, timeout: float = 600) -> tuple[dict[str, str], str]:
        """Run pytest; return ({node id: outcome}, output)."""
        report, out = self._report(list(args), timeout)
        return {t["nodeid"]: t["outcome"] for t in report["tests"]}, out

    def collect(self, *args: str) -> set[str]:
        report, _ = self._report(["--collect-only", *args], 300)
        return {
            item["nodeid"]
            for c in report.get("collectors", [])
            for item in c["result"]
            if item["type"] == "Function" and not item.get("deselected")
        }


def base_image() -> str:
    """The task image at the base commit, without any task files: for probes."""
    from jinja2 import Environment, FileSystemLoader, StrictUndefined

    cfg = load()
    env = Environment(loader=FileSystemLoader(ROOT / "factory" / "templates"),
                      undefined=StrictUndefined, keep_trailing_newline=True)
    text = env.get_template("Dockerfile.j2").render(
        repo_url=cfg["repo"]["url"], base_commit=cfg["repo"]["base_commit"], **cfg["docker"])
    context = ROOT / "cache" / "base-image"
    context.mkdir(parents=True, exist_ok=True)
    (context / "Dockerfile").write_text(text)
    return build(context, "tf-base")
