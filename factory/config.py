"""Loads config.yaml."""
from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


@lru_cache
def load() -> dict:
    return yaml.safe_load((ROOT / "config.yaml").read_text())
