#!/bin/bash
# Pre-pull the pinned base image and pre-build every task image.
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${PY:-.venv/bin/python}"
IMAGE="$("$PY" -c "import yaml;print(yaml.safe_load(open('config.yaml'))['docker']['python_image'])")"
docker pull -q "$IMAGE"
"$PY" - <<'PYEOF'
from pathlib import Path
from factory import docker_utils
for task in sorted(Path("tasks").glob("task_*/environment")):
    tag = docker_utils.image_tag(task.parent)
    docker_utils.build(task, tag)
    print("built", tag)
PYEOF
