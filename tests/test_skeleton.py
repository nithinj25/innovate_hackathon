"""The skeleton imports and the config is well formed."""
import importlib
import pkgutil
import re
from pathlib import Path

import yaml

import factory

ROOT = Path(__file__).resolve().parent.parent


def test_all_modules_import():
    for mod in pkgutil.walk_packages(factory.__path__, "factory."):
        importlib.import_module(mod.name)


def test_base_commit_is_full_hash():
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text())
    assert re.fullmatch(r"[0-9a-f]{40}", cfg["repo"]["base_commit"])
