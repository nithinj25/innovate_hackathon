# Inside the factory image PY=python is set, and dependencies are preinstalled.
PY ?= .venv/bin/python
# Project-local Docker config, if present (avoids a broken WSL credential helper).
ifneq ($(wildcard .docker/config.json),)
export DOCKER_CONFIG := $(CURDIR)/.docker
endif
.PHONY: backtest growth-run demand-snapshot demand novelty-recheck discover-growth territory growth-points solvability quality setup test check-base kb discover mutate run replay validate lint-tasks images clean-docker docker-build

setup:
ifeq ($(FACTORY_IMAGE),1)
	@echo "setup: dependencies are already in the factory image"
else
	test -d .venv || python3 -m venv .venv
	$(PY) -m pip install -q -e ".[dev]"
endif

test:
	$(PY) -m pytest -q

check-base:
	./scripts/check_base.sh

validate:
	$(PY) -m factory.main validate

kb:
	$(PY) -m factory.main kb

discover:
	$(PY) -m factory.main discover $(CATS)

# Discovery at growth points (DISCOVERY_UPGRADE.md Part C): build/ and reports/ only
discover-growth:
	$(PY) -m factory.main discover --growth $(CATS)

# Mechanical growth points of click (no model): cache/kb, reports/growth_points.md
growth-points:
	$(PY) -m factory.main growth-points

# Part H: historical backtest (TAG=8.1.7 by default; REPLAY=1 for cache only)
backtest:
	$(PY) -m factory.main backtest $(if $(TAG),--tag $(TAG)) $(if $(REPLAY),--replay)

# Part G: build growth-mode ideas as candidates in build/growth_run (nothing promoted)
growth-run:
	$(PY) -m factory.main growth-run $(TASKS)

# Part E: one-off GitHub snapshot (network) and demand report (offline)
demand-snapshot:
	$(PY) scripts/snapshot_issues.py

demand:
	$(PY) -m factory.main demand

# Part D novelty gates on the submitted tasks and growth ideas (report only)
novelty-recheck:
	$(PY) -m factory.main novelty-recheck

# Code each accepted task changes, and overlaps between tasks: cache/run/territory.json
territory:
	$(PY) -m factory.main territory

# A different model solves each task from instruction.md alone. TASKS=task_01
solvability:
	$(PY) -m factory.main solvability $(TASKS)

quality:
	$(PY) -m factory.main quality

mutate:
	$(PY) -m factory.main mutate

lint-tasks:
	$(PY) -m factory.main lint-tasks

# Full factory: spec, tests, implement, split, instruct, package, validate. TASKS=task_02
run:
	$(PY) -m factory.main run $(TASKS)

# Same run from the cache only: no model calls; fails on any cache miss.
replay:
	$(PY) -m factory.main replay $(TASKS)

# Pre-pull the pinned base image and pre-build every task image.
images:
	./scripts/images.sh

# Remove only factory-made containers and images.
clean-docker:
	./scripts/clean_docker.sh

docker-build:
	./scripts/in_docker.sh true

# The claude_code backend drives the host's `claude` CLI and login, which the image
# does not have: run `make run` on the host, or use llm.backend: api with
# ANTHROPIC_API_KEY set in the environment (passed through, never baked in).
docker-run:
	@if $(PY) -c "import yaml,sys; sys.exit(yaml.safe_load(open('config.yaml'))['llm'].get('backend') == 'claude_code')" 2>/dev/null; then \
		./scripts/in_docker.sh make run; \
	else \
		echo "docker-run: llm.backend is claude_code, which needs the host's claude CLI. Run 'make run' on the host."; exit 1; \
	fi

# Any target inside the factory image, e.g. make docker-validate
docker-%:
	./scripts/in_docker.sh make $*
