# The factory itself. It drives the HOST Docker through the mounted socket
# (Docker-outside-of-Docker); task containers are siblings, not children.
# Run it through scripts/in_docker.sh (make docker-<target>), which mounts the
# project at the same absolute path it has on the host.
FROM docker:28.0.1-cli@sha256:d533232e66e7eb5c53f17210103cf738a0086a1efecec65b1589a217e4b05ec5 AS dockercli

FROM python:3.12-slim-trixie@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

LABEL task-factory=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends git less make ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    # The project is owned by the host user, not by whoever runs in here.
    && git config --system --add safe.directory '*'

# Static binaries: the docker CLI and its compose and buildx plugins.
COPY --from=dockercli /usr/local/bin/docker /usr/local/bin/docker
COPY --from=dockercli /usr/local/libexec/docker/cli-plugins /usr/local/libexec/docker/cli-plugins

# An empty Docker config: public images need no credential helper. Writable by any
# user (like /tmp), because buildx keeps its state in here.
RUN mkdir -p /opt/docker-config \
    && echo '{}' > /opt/docker-config/config.json \
    && chmod 1777 /opt/docker-config && chmod 644 /opt/docker-config/config.json

ENV DOCKER_CONFIG=/opt/docker-config \
    PY=python \
    FACTORY_IMAGE=1 \
    HOME=/tmp \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1

# Dependencies only. The code runs from the mounted project, so edits need no rebuild.
WORKDIR /opt/build
COPY pyproject.toml ./
COPY factory ./factory
RUN pip install ".[dev]" && pip uninstall -y task-factory && rm -rf /opt/build
WORKDIR /
