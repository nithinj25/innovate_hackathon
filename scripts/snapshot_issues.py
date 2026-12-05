"""One-off snapshot of pallets/click issues and pull requests (DISCOVERY_UPGRADE.md Part E).

Needs network and the `gh` CLI (authenticated). Writes data/click_issues.json, which is
shipped; the factory reads it offline and never calls GitHub.

    python scripts/snapshot_issues.py
"""
import datetime
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = "pallets/click"
BODY_CHARS = 2000


def pages(endpoint: str) -> list[dict]:
    out = subprocess.run(["gh", "api", "--paginate", "--slurp", endpoint],
                         capture_output=True, text=True, check=True).stdout
    return [item for page in json.loads(out) for item in page]


def main() -> None:
    issues = pages(f"repos/{REPO}/issues?state=all&per_page=100")
    pulls = {p["number"]: p for p in pages(f"repos/{REPO}/pulls?state=all&per_page=100")}
    items = []
    for i in issues:
        pr = "pull_request" in i
        p = pulls.get(i["number"], {})
        items.append({
            "number": i["number"], "kind": "pr" if pr else "issue", "title": i["title"],
            "state": i["state"], "labels": sorted(l["name"] for l in i["labels"]),
            "created": i["created_at"], "closed": i["closed_at"],
            "merged": bool(p.get("merged_at")) if pr else None,
            "state_reason": i.get("state_reason"),
            "body": (i.get("body") or "")[:BODY_CHARS],
        })
    items.sort(key=lambda x: x["number"])
    snapshot = {"repo": REPO, "taken": datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"),
                "counts": {"issues": sum(x["kind"] == "issue" for x in items),
                           "prs": sum(x["kind"] == "pr" for x in items),
                           "open": sum(x["state"] == "open" for x in items),
                           "merged_prs": sum(bool(x["merged"]) for x in items)},
                "items": items}
    out = ROOT / "data" / "click_issues.json"
    out.write_text(json.dumps(snapshot, indent=0, ensure_ascii=False) + "\n")
    print(out.relative_to(ROOT), snapshot["taken"], snapshot["counts"])


if __name__ == "__main__":
    main()
