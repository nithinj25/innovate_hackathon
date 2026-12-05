"""Demand evidence from a shipped snapshot of click's issues and PRs (DISCOVERY_UPGRADE.md Part E).

For a feature, the top N issues/PRs by BM25 are judged by Haiku: requests_this_feature,
implements_this_feature or unrelated, each "yes" with a quote that code verifies verbatim in
the item's title or body. Rules (code):
- an open or merged PR that implements the feature rejects it (`in_flight_upstream`);
- verified requests are the demand evidence; none is allowed and recorded as `demand: none`.
The snapshot is read offline; the factory never calls GitHub.
"""
import json
from dataclasses import dataclass, field
from functools import cache
from typing import Literal

from pydantic import Field

from ..config import ROOT, load
from ..quality.backtranslate import _norm
from ..schemas import Strict
from ..stages.novelty import BM25


@cache
def snapshot() -> dict:
    return json.loads((ROOT / load()["demand"]["snapshot"]).read_text())


@cache
def _index() -> BM25:
    return BM25([f"{i['title']}\n{i['body']}" for i in snapshot()["items"]])


class ItemVerdict(Strict):
    item: int
    label: Literal["requests_this_feature", "implements_this_feature", "unrelated"]
    quote: str = Field(description="Verbatim excerpt of the item's title or body supporting the "
                       "label; empty for unrelated")


class DemandJudgement(Strict):
    verdicts: list[ItemVerdict]


@dataclass
class Demand:
    rejection: str = ""
    evidence: list[dict] = field(default_factory=list)   # verified requests
    verdicts: list[dict] = field(default_factory=list)

    @property
    def summary(self) -> str:
        if self.rejection:
            return self.rejection
        if not self.evidence:
            return "demand: none"
        return "demand: " + ", ".join(f"#{e['number']}" for e in self.evidence)


def judge(feature: str, items: list[dict], llm) -> Demand:
    chars = load()["demand"]["item_chars"]
    listing = "\n\n".join(
        f"## Item {n}: {i['kind']} #{i['number']} ({i['state']}"
        f"{', merged' if i['merged'] else ''})\n\nTitle: {i['title']}\n\n{i['body'][:chars]}"
        for n, i in enumerate(items))

    def complete(v: DemandJudgement) -> list[str]:
        missing = set(range(len(items))) - {x.item for x in v.verdicts}
        return [f"no verdict for items {sorted(missing)}"] if missing else []

    answer = llm.json(
        "filter",
        "You relate a proposed feature for the click library to GitHub issues and pull "
        "requests. For each item answer: requests_this_feature if the item asks for this same "
        "capability; implements_this_feature if it is a pull request whose change adds this "
        "same capability; otherwise unrelated (related but different features are unrelated). "
        "For a non-unrelated label, quote the decisive excerpt of the item's title or body "
        "verbatim; for unrelated, leave the quote empty.",
        f"# Proposed feature\n\n{feature}\n\n# Items\n\n{listing}",
        DemandJudgement, complete,
    )
    d = Demand()
    for v in sorted(answer.verdicts, key=lambda x: x.item):
        if not 0 <= v.item < len(items):
            continue
        i = items[v.item]
        text = f"{i['title']}\n{i['body'][:chars]}"
        verified = bool(v.quote.strip()) and _norm(v.quote) in _norm(text)
        row = {"number": i["number"], "kind": i["kind"], "state": i["state"], "merged": i["merged"],
               "title": i["title"], "label": v.label, "quote": v.quote, "verified": verified}
        d.verdicts.append(row)
        if not verified or v.label == "unrelated":
            continue
        if (v.label == "implements_this_feature" and i["kind"] == "pr"
                and (i["state"] == "open" or i["merged"]) and not d.rejection):
            d.rejection = (f"in_flight_upstream: PR #{i['number']} ({'merged' if i['merged'] else 'open'}) "
                           f"{i['title']!r}: {v.quote[:160]!r}")
        elif v.label == "requests_this_feature":
            d.evidence.append(row)
    return d


def demand(feature: str, llm) -> Demand:
    items = snapshot()["items"]
    picked = [items[k] for k in _index().top(feature, load()["demand"]["top_n"])]
    return judge(feature, picked, llm)
