"""Filters for discovered ideas. Every gate is code; the model review only feeds the
bug-fix and duplicate gates, and its answer is recorded with the reason."""
import json
import re
import subprocess
from dataclasses import dataclass, field

from ..config import ROOT, load
from ..knowledge.l0_map import CodeMap
from ..llm import LLM
from ..repo import Repo
from ..schemas import Idea, IdeaReviews

SEARCH_PATHS = ["src", "docs", "CHANGES.md"]
# A probe must fail because the feature is missing, not because the probe is broken.
EXPECTED_FAILURES = {"AttributeError", "TypeError", "ImportError", "AssertionError",
                     "NoSuchOption", "UsageError", "BadParameter"}
LAST_EXCEPTION = re.compile(r"^(?:[\w.]+\.)?(\w+(?:Error|Exception|Option|Parameter))\b", re.M)


@dataclass
class Verdict:
    idea: Idea
    checks: dict[str, str] = field(default_factory=dict)  # name -> problem; "" passed

    @property
    def ok(self) -> bool:
        return not any(self.checks.values())

    def as_dict(self) -> dict:
        return {"idea": self.idea.model_dump(), "ok": self.ok, "checks": self.checks}


def check_lines(idea: Idea) -> str:
    lo, hi = load()["feature_lines"]["min"], load()["feature_lines"]["max"]
    n = idea.estimated_lines
    return "" if lo <= n <= hi else f"estimated {n} lines, outside {lo}-{hi}"


def check_symbols(idea: Idea, code: CodeMap) -> str:
    names = [idea.primary_symbol, *idea.grounding_symbols]
    missing = [n for n in names if not code.symbol_exists(n)]
    return f"not at the base commit: {', '.join(missing)}" if missing else ""


def grep_hits(repo: Repo, pattern: str, ref: str) -> list[str]:
    p = subprocess.run(
        ["git", "grep", "-nIiE", "-e", pattern, ref, "--", *SEARCH_PATHS],
        cwd=repo.path, capture_output=True, text=True, errors="replace",
    )
    if p.returncode > 1:
        raise ValueError(p.stderr.strip())
    return [h.removeprefix(ref + ":")[:200] for h in p.stdout.splitlines()]


def check_novelty(idea: Idea, repo: Repo, upstream: str) -> str:
    terms = idea.search_terms
    if not 2 <= len(terms) <= 5:
        return f"{len(terms)} search terms; need 2 to 5"
    problems = []
    for term in terms:
        try:
            re.compile(term)
        except re.error as e:
            problems.append(f"bad regex {term!r}: {e}")
            continue
        for ref, where in ((repo.commit, "base"), (upstream, "upstream main")):
            try:
                hits = grep_hits(repo, term, ref)
            except ValueError as e:
                problems.append(f"bad regex {term!r}: {e}")
                break
            if hits:
                problems.append(f"{term!r} matches at {where}: {hits[0]}")
    return "\n".join(problems)


def probe_failure(output: str) -> str | None:
    """Name of the exception a probe ended with, or None if it did not raise."""
    if not output.startswith("exit ") or output.startswith("exit 0"):
        return None
    found = LAST_EXCEPTION.findall(output)
    return found[-1] if found else "unknown"


def check_probe(idea: Idea, run_probe) -> str:
    output = run_probe(idea.probe)
    failure = probe_failure(output)
    if failure is None:
        return "probe succeeds at the base commit, so the feature may already exist"
    if failure not in EXPECTED_FAILURES:
        return f"probe fails with {failure}, not a missing-feature error:\n{output[-600:]}"
    return ""


def review(ideas: list[Idea], llm: LLM, past: list[str]) -> IdeaReviews:
    listing = "\n\n".join(
        f"[{i}] {x.title}\n{x.summary}\nAPI: {'; '.join(x.public_api)}\nFacts: {'; '.join(x.observed_facts)}"
        for i, x in enumerate(ideas))

    def complete(value: IdeaReviews) -> list[str]:
        missing = set(range(len(ideas))) - {r.index for r in value.reviews}
        return [f"missing reviews for indexes {sorted(missing)}"] if missing else []

    return llm.json(
        "filter",
        "You review proposed features for the click library. For each, decide whether it is a "
        "bug fix (repairs behaviour that is wrong today) rather than new behaviour, whether "
        "click already offers it, whether it repeats one of the past features listed, and "
        "whether it can be tested offline with pytest and CliRunner. Be strict and brief.",
        f"# Past features\n" + "\n".join(f"- {p}" for p in past) + f"\n\n# Proposals\n\n{listing}",
        IdeaReviews, complete,
    )


def filter_ideas(ideas: list[Idea], llm: LLM, repo: Repo, code: CodeMap, run_probe) -> list[Verdict]:
    upstream = load()["repo"]["upstream_commit"]
    past = json.loads((ROOT / "cache" / "kb" / "l3_features.json").read_text())
    reviews = {r.index: r for r in review(ideas, llm, [p["text"] for p in past]).reviews}
    verdicts = []
    for i, idea in enumerate(ideas):
        v = Verdict(idea)
        v.checks["size"] = check_lines(idea)
        v.checks["grounding symbols exist"] = check_symbols(idea, code)
        if found := code.find_symbol(idea.primary_symbol):  # click.Option -> click.core.Option
            idea.primary_symbol = found.qualname
        v.checks["not in click or upstream"] = check_novelty(idea, repo, upstream)
        v.checks["probe fails at base"] = check_probe(idea, run_probe)
        r = reviews[i]
        v.checks["not a bug fix"] = r.bug_fix and f"review: {r.reason}" or ""
        v.checks["not existing or past feature"] = (
            (r.already_exists or r.same_as_past_feature)
            and f"review: {r.same_as_past_feature or r.reason}" or "")
        v.checks["testable offline"] = (not r.testable_offline) and f"review: {r.reason}" or ""
        verdicts.append(v)
    return verdicts


def select(verdicts_by_category: dict[str, list[Verdict]]) -> dict[str, Idea]:
    """One passing idea per category; no two share a primary symbol."""
    chosen: dict[str, Idea] = {}
    used: set[str] = set()
    for category, verdicts in verdicts_by_category.items():
        for v in verdicts:
            if v.ok and v.idea.primary_symbol not in used:
                chosen[category] = v.idea
                used.add(v.idea.primary_symbol)
                break
    return chosen


# ---- discovery.mode: growth_points (DISCOVERY_UPGRADE.md Part C) -------------------------

def growth_checks(idea, offered: dict, code: CodeMap, territory: dict) -> dict[str, str]:
    """Extra gates for an idea designed at a growth point; '' means passed. The idea's
    heuristic is set from its growth point by code, never taken from the model."""
    from ..knowledge.territory import overlap

    checks = {}
    point = offered.get(idea.growth_point_id)
    if point is None:
        checks["growth point offered"] = f"{idea.growth_point_id!r} is not one of the offered points"
        checks["grounded at the growth point"] = "no growth point"
    else:
        checks["growth point offered"] = ""
        idea.heuristic = point.heuristic
        if point.heuristic == "recipe" and not load()["discovery"]["allow_recipe_points"]:
            checks["growth point offered"] = "recipe points are a novelty risk, not an idea source"
        site = {point.primary_symbol, *point.related_symbols}
        names = set()
        for n in [idea.primary_symbol, *idea.grounding_symbols]:
            found = code.find_symbol(n)
            names.add(found.qualname if found else n)
        checks["grounded at the growth point"] = "" if names & site else (
            f"grounding symbols {sorted(names)[:6]} include none of {sorted(site)[:6]}")
    checks["territory"] = overlap(idea.primary_symbol, territory)
    return checks


def select_growth(passing: dict[str, list], scores: dict[str, float], min_heuristics: int,
                  demand: dict[str, int] | None = None):
    """One idea per category, by an exact rule:

    1. Candidates per category are the ideas that passed every gate, ranked by their growth
       point's score (higher first), then by the order the agent gave them.
    2. Among all combinations (one candidate per category that has any) whose primary
       symbols are all different, keep those with at least *min_heuristics* distinct
       heuristics. If none qualifies, keep those with the most distinct heuristics.
    3. Choose the highest total growth-point score; ties go to the most verified demand
       evidence (issues requesting the feature, Part E), then to the combination whose
       per-category ranks are smallest, compared in category order.

    Returns ({category: idea}, note).
    """
    import itertools

    cats = [c for c in passing if passing[c]]
    ranked = {c: sorted(enumerate(passing[c]),
                        key=lambda x: (-scores.get(x[1].growth_point_id, 0.0), x[0]))
              for c in cats}
    best, best_key = None, None
    for combo in itertools.product(*(range(len(ranked[c])) for c in cats)):
        ideas = [ranked[c][i][1] for c, i in zip(cats, combo)]
        if len({i.primary_symbol for i in ideas}) < len(ideas):
            continue
        distinct = len({i.heuristic for i in ideas})
        total = sum(scores.get(i.growth_point_id, 0.0) for i in ideas)
        asked = sum((demand or {}).get(i.title, 0) for i in ideas)
        key = (min(distinct, min_heuristics), round(total, 6), asked, [-r for r in combo])
        if best_key is None or key > best_key:
            best, best_key = dict(zip(cats, ideas)), key
    if best is None:
        return {}, "no combination with distinct primary symbols"
    distinct = len({i.heuristic for i in best.values()})
    note = (f"{distinct} distinct heuristics (rule: at least {min_heuristics})"
            + ("" if distinct >= min_heuristics else ": RULE NOT MET with the passing ideas"))
    return best, note
