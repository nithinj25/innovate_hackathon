"""Pairwise comparison of the tasks: category, files, functions touched, wording."""
import itertools
import re
from dataclasses import dataclass
from pathlib import Path

from ..knowledge.l0_map import CodeMap
from ..repo import Repo, patch_paths
from .mutate import added_line_numbers


@dataclass
class Pair:
    a: str
    b: str
    same_category: bool
    shared_files: list[str]
    shared_symbols: list[str]
    text_similarity: float


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]{4,}", text.lower())}


def jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


def touched_symbols(repo: Repo, patch: str) -> set[str]:
    """Innermost symbols containing an added line, in the patched tree."""
    repo.apply(patch)
    try:
        code = CodeMap(repo.path)
        found = set()
        for file, lines in added_line_numbers(patch).items():
            for n in lines:
                inside = [s for s in code.symbols.values()
                          if s.file == file and s.kind != "data" and s.line <= n <= s.end]
                if inside:
                    found.add(min(inside, key=lambda s: s.end - s.line).qualname)
        return found
    finally:
        repo.reset()


def compare(tasks: dict[str, dict]) -> list[Pair]:
    """*tasks*: name -> {category, files, symbols, text}."""
    pairs = []
    for a, b in itertools.combinations(sorted(tasks), 2):
        x, y = tasks[a], tasks[b]
        pairs.append(Pair(
            a, b, x["category"] == y["category"],
            sorted((x["files"] & y["files"]) - {"src/click/__init__.py"}),
            sorted(x["symbols"] & y["symbols"]),
            round(jaccard(_words(x["text"]), _words(y["text"])), 2),
        ))
    return pairs


def describe(task_dir: Path, spec: dict, repo: Repo) -> dict:
    patch = (task_dir / "solution/feature.patch").read_text()
    return {
        "category": spec["category"], "files": patch_paths(patch),
        "symbols": touched_symbols(repo, patch),
        "text": (task_dir / "instruction.md").read_text(),
    }
