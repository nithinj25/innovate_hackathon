#!/bin/bash
# Run a command inside the factory image, e.g. scripts/in_docker.sh make validate
set -euo pipefail
cd "$(dirname "$0")/.."
export PROJECT_DIR="$(pwd -P)"
export HOST_UID="$(id -u)" HOST_GID="$(id -g)"
# A broken host credential helper must not stop public pulls (see TECHNICAL.md).
if [ -z "${DOCKER_CONFIG:-}" ] && [ -f .docker/config.json ]; then
    export DOCKER_CONFIG="$PROJECT_DIR/.docker"
fi
docker compose build -q factory
# The socket's group as the container sees it; it differs from the host's on
# Docker Desktop, so ask the image instead of reading the host.
DOCKER_GID="$(docker compose run --rm -T --no-deps --user 0 --entrypoint stat factory -c %g /var/run/docker.sock)"
export DOCKER_GID
exec docker compose run --rm -T factory "$@"
