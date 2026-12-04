from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def spec():
    return yaml.safe_load((ROOT / "reference/golden_task_01.yaml").read_text())


@pytest.fixture
def task_01():
    return ROOT / "reference/golden_task_01"
