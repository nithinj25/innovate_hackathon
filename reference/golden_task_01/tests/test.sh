#!/bin/bash
# A reward is ALWAYS written. No `set -e` around pytest.
mkdir -p /logs/verifier
echo 0 > /logs/verifier/reward.txt
cd /app || exit 0
export COLUMNS=80
# Grade with the base commit's own tests and pytest settings.
git checkout -q cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 -- tests pyproject.toml
git clean -fdxq tests
rm -f conftest.py src/conftest.py pytest.toml .pytest.toml pytest.ini .pytest.ini tox.ini setup.cfg
cp /tests/test_task*.py /app/tests/ 2>/dev/null
python /tests/grade.py || echo 0 > /logs/verifier/reward.txt
exit 0
