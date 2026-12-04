import json
import os
import subprocess
import sys

OUT = "/logs/verifier/reward.txt"
REPORT = "/tmp/report.json"


def write(r):
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        f.write(f"{r}\n")


def main():
    with open("/tests/fail_to_pass.json") as f:
        f2p = json.load(f)
    with open("/tests/pass_to_pass.json") as f:
        p2p = json.load(f)
    if not f2p:
        return 0.0
    if os.path.exists(REPORT):
        os.remove(REPORT)
    subprocess.run(
        [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-q",
         # click turns warnings into errors; our marker is not registered there.
         "-W", "ignore::pytest.PytestUnknownMarkWarning",
         "--json-report", f"--json-report-file={REPORT}", *f2p, *p2p],
        cwd="/app",
    )
    with open(REPORT) as f:
        tests = json.load(f)["tests"]
    passed = {t["nodeid"] for t in tests if t["outcome"] == "passed"}
    if any(t not in passed for t in p2p):
        return 0.0
    return sum(t in passed for t in f2p) / len(f2p)


try:
    write(main())
except Exception as e:
    print("grader error:", e)
    write(0.0)
