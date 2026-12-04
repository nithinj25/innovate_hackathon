#!/bin/bash
# Build a throwaway image at the configured base commit and run click's full suite.
set -euo pipefail
cd "$(dirname "$0")/.."
PY="${PY:-.venv/bin/python}"
cfg() { "$PY" -c "import yaml;d=yaml.safe_load(open('config.yaml'));print(d['$1']['$2'])"; }
IMAGE=$(cfg docker python_image); URL=$(cfg repo url); SHA=$(cfg repo base_commit)
docker build --label task-factory=1 -t click-base-check - <<EOF
FROM $IMAGE
RUN apt-get update && apt-get install -y --no-install-recommends git less && rm -rf /var/lib/apt/lists/*
RUN git clone $URL /app && cd /app && git checkout $SHA
WORKDIR /app
RUN pip install --no-cache-dir -e . pytest==$(cfg docker pytest) pytest-json-report==$(cfg docker pytest_json_report)
EOF
docker run --rm -e COLUMNS=80 click-base-check sh -c \
  'git rev-parse HEAD; python --version; python -m pytest -q -p no:cacheprovider'
