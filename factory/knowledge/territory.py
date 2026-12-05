"""Occupied territory: which code accepted tasks already change (DISCOVERY_UPGRADE.md Part B).

Every changed line of a patch is mapped to its innermost enclosing class or function: added
lines in the patched tree, removed lines in the base tree. A line directly in a class body
(an attribute annotation, a class docstring) maps to the class itself: a "class body" edit.
Lines outside any definition map to the module. The primary symbol is the one with the most
added lines.

Gate: a new idea is rejected (`territory_overlap`) when its primary symbol is an occupied
primary symbol, or is a class whose body an accepted task edits.
"""
import ast
import json
import re
from collections import Counter
from pathlib import Path

from ..config import ROOT, load
from ..repo import Repo, patch_paths
from .growth_points import Package

HUNK = re.compile(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
TERRITORY = ROOT / "cache" / "run" / "territory.json"


def changed_lines(patch: str) -> tuple[dict[str, set[int]], dict[str, set[int]]]:
    """({file: added line numbers in the new file}, {file: removed line numbers in the old}).

    Blank added or removed lines are not counted: a blank line between two methods would
    otherwise look like an edit of the class body (it did, for task_04 and Command).
    """
    added: dict[str, set[int]] = {}
    removed: dict[str, set[int]] = {}
    old_file = new_file = ""
    old_n = new_n = old_left = new_left = 0
    for line in patch.splitlines():
        if old_left <= 0 and new_left <= 0:
            if line.startswith("--- "):
                old_file = line[6:] if line.startswith("--- a/") else ""
            elif line.startswith("+++ "):
                new_file = line[6:] if line.startswith("+++ b/") else ""
            elif m := HUNK.match(line):
                old_n, new_n = int(m[1]), int(m[3])
                old_left = int(m[2]) if m[2] is not None else 1
                new_left = int(m[4]) if m[4] is not None else 1
            continue
        if line.startswith("+"):
            if line[1:].strip():
                added.setdefault(new_file, set()).add(new_n)
            new_n, new_left = new_n + 1, new_left - 1
        elif line.startswith("-"):
            if line[1:].strip():
                removed.setdefault(old_file, set()).add(old_n)
            old_n, old_left = old_n + 1, old_left - 1
        elif not line.startswith("\\"):
            old_n, new_n = old_n + 1, new_n + 1
            old_left, new_left = old_left - 1, new_left - 1
    return added, removed


def enclosing(pkg: Package, file: str, line: int) -> tuple[str, bool]:
    """(innermost symbol or module, True if the line is directly in a class body)."""
    best, span = None, None
    for q, (node, m) in pkg.symbols.items():
        if m.file != file:
            continue
        start = min([node.lineno, *(d.lineno for d in node.decorator_list)])
        if start <= line <= node.end_lineno and (span is None or node.end_lineno - start < span):
            best, span = q, node.end_lineno - start
    if best is None:
        module = next((m.name for m in pkg.modules if m.file == file), file)
        return module, False
    return best, isinstance(pkg.symbols[best][0], ast.ClassDef)


def territory_of(added: dict[str, set[int]], removed: dict[str, set[int]],
                 after: Package, before: Package) -> dict:
    counts: Counter = Counter()
    touched, bodies = set(), set()
    for pkg, lines_by_file, count in ((after, added, True), (before, removed, False)):
        for file, lines in lines_by_file.items():
            for line in lines:
                symbol, in_body = enclosing(pkg, file, line)
                touched.add(symbol)
                if in_body:
                    bodies.add(symbol)
                if count:
                    counts[symbol] += 1
    primary = min(counts, key=lambda s: (-counts[s], s)) if counts else ""
    return {"primary_symbol": primary, "touched_symbols": sorted(touched),
            "class_bodies": sorted(bodies), "added_lines": dict(sorted(counts.items()))}


def patch_territory(repo: Repo, patch: str, package: str = "click") -> dict:
    """Territory of one patch against the repository's base commit."""
    added, removed = changed_lines(patch)
    repo.reset()
    before = Package(repo.path, package)
    repo.apply(patch)
    try:
        after = Package(repo.path, package)
    finally:
        repo.reset()
    t = territory_of(added, removed, after, before)
    t["files"] = sorted(patch_paths(patch))
    return t


def build(repo: Repo, tasks_dir: Path = ROOT / "tasks", specs_dir: Path = ROOT / "specs") -> dict:
    """Territory of every accepted task; saved to cache/run/territory.json."""
    import yaml

    out = {}
    for task in sorted(p for p in tasks_dir.glob("task_*") if p.is_dir()):
        spec_file = specs_dir / f"{task.name}.yaml"
        title = yaml.safe_load(spec_file.read_text())["title"] if spec_file.exists() else ""
        patch = (task / "solution" / "feature.patch").read_text()
        out[task.name] = {"title": title, **patch_territory(repo, patch)}
    TERRITORY.parent.mkdir(parents=True, exist_ok=True)
    TERRITORY.write_text(json.dumps(out, indent=1))
    return out


def load_territory() -> dict:
    return json.loads(TERRITORY.read_text()) if TERRITORY.exists() else {}


def territory_summary(territory: dict) -> str:
    """One line per accepted task, for the discovery agent's context."""
    return "\n".join(
        f"- {name}: {t['title']} | primary {t['primary_symbol']} | touches "
        f"{', '.join(t['touched_symbols'])}"
        + (f" | class bodies {', '.join(t['class_bodies'])}" if t["class_bodies"] else "")
        for name, t in territory.items())


def overlap(primary_symbol: str, territory: dict) -> str:
    """The territory gate: a problem text, or '' when the idea is clear."""
    cfg = load()["territory"]
    if not cfg["enabled"]:
        return ""
    for name, t in territory.items():
        if primary_symbol == t["primary_symbol"]:
            return f"territory_overlap: {primary_symbol} is the primary symbol of {name}"
        if cfg["class_body"] and primary_symbol in t["class_bodies"]:
            return f"territory_overlap: {name} already edits the class body of {primary_symbol}"
    return ""


def pairwise_overlaps(territory: dict) -> list[str]:
    """Overlaps between accepted tasks, by the same rule (for the report)."""
    names = sorted(territory)
    found = []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            ta, tb = territory[a], territory[b]
            shared_bodies = sorted(set(ta["class_bodies"]) & set(tb["class_bodies"]))
            if ta["primary_symbol"] == tb["primary_symbol"]:
                found.append(f"{a} and {b} share the primary symbol {ta['primary_symbol']}")
            if shared_bodies:
                found.append(f"{a} and {b} both edit the class body of {', '.join(shared_bodies)}")
    return found
