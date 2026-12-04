"""Past click features from CHANGES.md, labelled with our categories."""
import re
from dataclasses import dataclass
from pathlib import Path

from pydantic import create_model

from ..llm import LLM
from ..schemas import Category, Strict

FEATURE = re.compile(
    r"^(Add(ed|s)?\b|Allow(ed|s)?\b|Support\b|Introduced?\b|Implement(ed)?\b)"
    r"|\baccepts? (a|an|the)\b.*\b(argument|parameter)|\bnew\b.*\b(parameter|argument|method|type|option)\b",
    re.I | re.S,
)


@dataclass(frozen=True)
class Entry:
    version: str
    text: str


def parse_changes(text: str) -> list[Entry]:
    entries: list[Entry] = []
    version, bullet = "", None

    def flush() -> None:
        nonlocal bullet
        if bullet:
            clean = re.sub(r"\{(?:pr|issue)\}`\d+`", "", " ".join(bullet))
            clean = re.sub(r"\{\w+\}`([^`]*)`", r"`\1`", clean)
            entries.append(Entry(version, re.sub(r"\s+", " ", clean).strip()))
        bullet = None

    for line in text.splitlines():
        if m := re.match(r"## Version (\S+)", line):
            flush()
            version = m[1]
        elif line.startswith("- "):
            flush()
            bullet = [line[2:]]
        elif bullet is not None and line.startswith("  "):
            bullet.append(line.strip())
        else:
            flush()
    flush()
    return entries


def features(entries: list[Entry]) -> list[Entry]:
    return [e for e in entries if FEATURE.search(e.text)]


def load_features(repo: Path) -> list[Entry]:
    return features(parse_changes((repo / "CHANGES.md").read_text()))


def label(entries: list[Entry], llm: LLM) -> dict[int, str]:
    """{entry index: category}; entries that fit no category are left out."""
    Row = create_model("Row", __base__=Strict, index=(int, ...), category=(Category | None, ...))
    Rows = create_model("Rows", __base__=Strict, rows=(list[Row], ...))
    listing = "\n".join(f"{i}: {e.text}" for i, e in enumerate(entries))

    def check(value) -> list[str]:
        missing = set(range(len(entries))) - {r.index for r in value.rows}
        return [f"missing indexes: {sorted(missing)}"] if missing else []

    result = llm.json(
        "filter",
        "Label each click changelog entry with the category it fits best. Use null when it "
        "fits none or is not a user-visible feature. Return one row per index.",
        listing, Rows, check,
    )
    return {r.index: r.category for r in result.rows if r.category and 0 <= r.index < len(entries)}
