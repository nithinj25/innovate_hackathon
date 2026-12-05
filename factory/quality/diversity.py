"""Pairwise comparison of the tasks: category, files, functions touched, wording."""
import itertools
import re
from dataclasses import dataclass
from pathlib import Path

from ..repo import Repo, patch_paths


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
    """Symbols a patch changes (added and removed lines); see knowledge.territory."""
    from ..knowledge.territory import patch_territory

    return set(patch_territory(repo, patch)["touched_symbols"])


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


# ---- Variation on the guide's axes (DISCOVERY_UPGRADE.md Part F) ---------------------------
# Official criterion: no two tasks are the same on all three axes (behaviour, rules,
# interactions), and instruction wording overlap stays below the threshold. Category and
# primary function stay hard rules (CLAUDE.md section 4); shared files, touched functions and
# class bodies are reported as warnings.

from pydantic import Field  # noqa: E402

from ..schemas import Strict  # noqa: E402


class Quoted(Strict):
    text: str = Field(description="One short sentence or phrase")
    quote: str = Field(description="Verbatim excerpt of the spec that supports it")


class Interaction(Strict):
    feature: str = Field(description="Existing click feature the new feature interacts with")
    symbol: str = Field(description="Qualified name of the existing click class or function, "
                        "e.g. click.core.Option.get_help_record")
    quote: str = Field(description="Verbatim excerpt of the spec that shows the interaction")


class Axes(Strict):
    behaviour: Quoted
    rules: list[Quoted]
    interactions: list[Interaction]


def spec_text(spec: dict) -> str:
    import yaml

    keys = ["title", "summary", "public_api", "behaviours", "defaults", "in_scope", "out_of_scope"]
    return yaml.safe_dump({k: spec.get(k) for k in keys}, sort_keys=False, width=1000)


def axes(spec: dict, touched: set[str], llm) -> dict:
    """The three axes for one task: derived by the model, every item verified by code."""
    from .backtranslate import _norm

    text = spec_text(spec)
    a = llm.json(
        "filter",
        "Describe a click feature on three axes, using only the spec. behaviour: what the "
        "feature does, one sentence. rules: the constraints, validation and decision logic it "
        "introduces, one item each. interactions: existing click features it touches or "
        "combines with (defaults, envvars, prompts, help output, multiple, nargs, ...), with "
        "the qualified name of the existing click symbol. Every item needs a verbatim quote "
        "from the spec.",
        text, Axes)
    norm = _norm(text)

    def ok(q: str) -> bool:
        return bool(q.strip()) and _norm(q) in norm

    def in_patch(symbol: str) -> bool:
        s = symbol.removeprefix("click.")
        return any(t == symbol or t.endswith("." + s) or t.startswith(symbol + ".")
                   or symbol.startswith(t + ".") and t.count(".") >= 2 for t in touched)

    inter = [{"feature": i.feature, "symbol": i.symbol, "quote_ok": ok(i.quote),
              "in_patch": in_patch(i.symbol)} for i in a.interactions]
    return {
        "behaviour": a.behaviour.text if ok(a.behaviour.quote) else "",
        "rules": [r.text for r in a.rules if ok(r.quote)],
        "interactions": sorted({i["symbol"] for i in inter if i["quote_ok"] and i["in_patch"]}),
        "dropped": {"rules": [r.text for r in a.rules if not ok(r.quote)],
                    "interactions": [i for i in inter if not (i["quote_ok"] and i["in_patch"])]},
    }


def variation(tasks: dict[str, dict], instructions: dict[str, str], cfg: dict) -> list[dict]:
    """Pairwise official verdict. *tasks*: name -> axes()."""
    rows = []
    for a, b in itertools.combinations(sorted(tasks), 2):
        x, y = tasks[a], tasks[b]
        beh = jaccard(_words(x["behaviour"]), _words(y["behaviour"]))
        rules = jaccard(_words(" ".join(x["rules"])), _words(" ".join(y["rules"])))
        inter = (jaccard(set(x["interactions"]), set(y["interactions"]))
                 if x["interactions"] or y["interactions"] else 1.0)
        words = jaccard(_words(instructions[a]), _words(instructions[b]))
        same = {"behaviour": beh >= cfg["same_behaviour"], "rules": rules >= cfg["same_rules"],
                "interactions": inter >= cfg["same_interactions"]}
        problems = []
        if all(same.values()):
            problems.append("same on all three axes")
        if words >= cfg["max_instruction_overlap"]:
            problems.append(f"instruction overlap {words:.2f}")
        rows.append({"a": a, "b": b, "behaviour": round(beh, 2), "rules": round(rules, 2),
                     "interactions": round(inter, 2), "instruction_overlap": round(words, 2),
                     "same": same, "ok": not problems, "problems": problems})
    return rows
