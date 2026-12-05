"""Historical backtest (DISCOVERY_UPGRADE.md Part H): does discovery predict how click grew?

At an old release, with a knowledge base built only from what existed then, discovery runs in
both modes (free and growth_points). Its ideas are matched against the features click really
added later (CHANGES.md after that release). A model-free metric checks whether the old
growth points sat on the code those later features changed.

No future leakage: the old source is a separate checkout at the old tag; the changelog given
to the model stops at the old release; the agent has no upstream-search tool; the prompt names
the old release. Everything goes through the LLM cache, so `--replay` runs offline.
"""
import ast
import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from packaging.version import Version
from pydantic import Field, create_model

from .config import ROOT, load
from .knowledge import growth_points as gp
from .knowledge import l1_summaries
from .knowledge.l0_map import CodeMap
from .knowledge.l3_history import features, label, parse_changes
from .knowledge.territory import changed_lines
from .knowledge.tools import Toolbox
from .llm import LLM
from .quality.backtranslate import _norm
from .repo import Repo
from .schemas import GrowthIdeaList, IdeaList, Strict
from .stages.discover import CATEGORY_LINES, GROWTH_PROMPT, PROMPT, growth_block, offered_points, parse_ideas
from .stages.novelty import BM25

CLICK = ROOT / "cache" / "click"


# ---- time-sliced checkout and knowledge base --------------------------------------------

def git(*args: str, cwd: Path = CLICK) -> str:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout


def checkout(tag: str) -> Repo:
    """A shared clone of the local click clone, detached at *tag* (cache/backtest/<tag>/click)."""
    commit = git("rev-list", "-n1", tag).strip()
    dest = ROOT / "cache" / "backtest" / tag / "click"
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "clone", "-q", "--shared", "--no-checkout", str(CLICK), str(dest)], check=True)
    repo = Repo(dest, commit)
    repo.reset()
    return repo


def changelog_upto(tag: str, newest: str) -> tuple[str, str]:
    """(entries <= tag, entries in (tag, newest]) as CHANGES.md text, from today's file."""
    text = (CLICK / "CHANGES.md").read_text()
    old, new, keep = [], [], None
    for line in text.splitlines():
        if m := re.match(r"## Version (\S+)", line):
            v = Version(m[1])
            keep = "old" if v <= Version(tag) else "new" if v <= Version(newest) else None
        (old if keep == "old" else new if keep == "new" else []).append(line)
    return "\n".join(old), "\n".join(new)


def pr_refs(text: str) -> dict[str, list[int]]:
    """Cleaned entry text -> PR numbers it cites, from the raw changelog text."""
    refs: dict[str, list[int]] = {}
    bullet: list[str] = []

    def flush():
        if bullet:
            raw = " ".join(bullet)
            clean = re.sub(r"\{(?:pr|issue)\}`\d+`", "", raw)
            clean = re.sub(r"\{\w+\}`([^`]*)`", r"`\1`", clean)
            refs[re.sub(r"\s+", " ", clean).strip()] = [int(n) for n in re.findall(r"\{pr\}`(\d+)`", raw)]

    for line in text.splitlines():
        if line.startswith("- "):
            flush()
            bullet = [line[2:]]
        elif bullet and line.startswith("  "):
            bullet.append(line.strip())
        else:
            flush()
            bullet = []
    flush()
    return refs


def build_kb(tag: str, repo: Repo, llm: LLM) -> dict:
    cfg = load()["backtest"]
    out = ROOT / "cache" / "backtest" / tag
    code = CodeMap(repo.path)
    summaries = l1_summaries.summarise(code, llm)
    old_text, _ = changelog_upto(tag, cfg["newest"])
    entries = features(parse_changes(old_text))
    labels = label(entries, llm)
    past = [{"version": e.version, "text": e.text, "category": labels.get(i)} for i, e in enumerate(entries)]
    pkg = gp.Package(repo.path, "click", doc_suffixes=(".rst", ".md"))
    points = gp.rank([p for fn in gp.EXTRACTORS.values() for p in fn(pkg)], pkg, past)
    (out / "l1_summaries.json").write_text(json.dumps(summaries, indent=1))
    (out / "l3_features.json").write_text(json.dumps(past, indent=1))
    (out / "growth_points.json").write_text(json.dumps([p.model_dump(mode="json") for p in points], indent=1))
    (out / "growth_points.md").write_text(gp.render(points))
    return {"code": code, "summaries": summaries, "past": past, "points": points, "pkg": pkg}


# ---- ground truth ------------------------------------------------------------------------

class GTRow(Strict):
    index: int
    kind: Literal["feature", "behaviour_change", "bug_fix", "docs_or_tooling"]


class GTRows(Strict):
    rows: list[GTRow]


def ground_truth(tag: str, llm: LLM) -> list[dict]:
    """Feature and behaviour-change entries released after *tag*, up to the base release."""
    cfg = load()["backtest"]
    _, new_text = changelog_upto(tag, cfg["newest"])
    entries = parse_changes(new_text)
    refs = pr_refs(new_text)
    kinds: dict[int, str] = {}
    size = cfg["label_batch"]
    for b in range(0, len(entries), size):
        chunk = entries[b:b + size]

        def check(v, n=len(chunk)) -> list[str]:
            missing = set(range(n)) - {r.index for r in v.rows}
            return [f"missing indexes: {sorted(missing)}"] if missing else []

        rows = llm.json(
            "filter",
            "Classify each click changelog entry. feature: adds a new user-visible capability "
            "(parameter, method, class, option, behaviour that did not exist). behaviour_change: "
            "changes how an existing capability behaves on purpose (not a fix). bug_fix: "
            "corrects wrong behaviour, a crash or a type hint. docs_or_tooling: documentation, "
            "packaging, CI, typing-only or deprecation/removal housekeeping. One row per index.",
            "\n".join(f"{i}: {e.text}" for i, e in enumerate(chunk)), GTRows, check)
        kinds.update({b + r.index: r.kind for r in rows.rows if 0 <= r.index < len(chunk)})
    return [{"id": f"gt{i}", "version": e.version, "text": e.text, "kind": kinds[i],
             "prs": refs.get(e.text, [])}
            for i, e in enumerate(entries) if kinds.get(i) in ("feature", "behaviour_change")]


# ---- discovery at the old commit ---------------------------------------------------------

class OldToolbox(Toolbox):
    """The discovery tools minus upstream search (it would show the future)."""

    def tools(self):
        return [t for t in super().tools() if t.name != "check_upstream"]


def old_system(tag: str, category: str, growth: bool) -> str:
    cfg = load()
    text = PROMPT.read_text().format(
        category=category, category_line=CATEGORY_LINES[category],
        min_lines=cfg["feature_lines"]["min"], max_lines=cfg["feature_lines"]["max"],
        count=cfg["backtest"]["ideas_per_category"])
    text = re.sub(r"release \d+\.\d+\.\d+", f"release {tag}", text)
    text = text.replace("check_upstream", "grep")
    return text + (GROWTH_PROMPT.read_text() if growth else "")


def old_context(kb: dict, category: str, growth: bool) -> str:
    mine = [p for p in kb["past"] if p["category"] == category]
    parts = ["# Module summaries\n\n" + "\n\n".join(f"{f}: {t}" for f, t in kb["summaries"].items()),
             "# Code map (public signatures, line numbers)\n\n" + kb["code"].text,
             f"# Past click features in {category} (do not repeat these)\n\n"
             + "\n".join(f"- {p['version']}: {p['text']}" for p in mine)]
    n = load()["backtest"]["ideas_per_category"]
    if growth:
        parts += [growth_block(offered_points(category, kb["points"], {})),
                  "# Occupied territory (accepted tasks)\n\nnone",
                  f"Propose {n} ideas for {category}, each designed at one of the growth points above."]
    else:
        parts.append(f"Propose {n} ideas for {category}.")
    return "\n\n".join(parts)


def discover_old(tag: str, kb: dict, box: OldToolbox, llm: LLM, growth: bool) -> list[dict]:
    ideas = []
    schema = GrowthIdeaList if growth else IdeaList
    for category in load()["categories"]:
        result = llm.agent("discover", old_system(tag, category, growth), old_context(kb, category, growth),
                           box.tools())
        parsed = parse_ideas(result.text, schema)
        if parsed is None:
            parsed = llm.json("filter", "Convert the feature proposals below to the JSON schema. "
                              "Keep every field's content; do not invent facts.", result.text, schema)
        for i in parsed.ideas:
            ideas.append({"category": category, "title": i.title, "summary": i.summary,
                          "public_api": i.public_api, "primary_symbol": i.primary_symbol,
                          "heuristic": getattr(i, "heuristic", "")})
        print(f"  {'growth' if growth else 'free'} {category}: {len(parsed.ideas)} ideas "
              f"({result.steps} turns)", flush=True)
    return ideas


# ---- matching ----------------------------------------------------------------------------

SAME_FEATURE = ("same_feature means the idea and the entry describe the same capability at "
                "the same place in click's API: the same class or function gains the same "
                "ability (names may differ). related means the same area or a similar goal but "
                "a different capability or API place. different otherwise.")


def match(idea: dict, gt: list[dict], index: BM25, llm: LLM) -> dict:
    k = load()["backtest"]["match_top_k"]
    text = f"{idea['title']}\n{idea['summary']}\nAPI: {'; '.join(idea['public_api'])}"
    picked = [gt[i] for i in index.top(text, k)]
    Verdict = create_model(
        "Verdict", __base__=Strict, entry=(int, ...),
        label=(Literal["same_feature", "related", "different"], ...),
        idea_quote=(str, Field(description="Verbatim excerpt of the idea; empty for different")),
        entry_quote=(str, Field(description="Verbatim excerpt of the entry; empty for different")))
    Verdicts = create_model("Verdicts", __base__=Strict, verdicts=(list[Verdict], ...))

    def check(v) -> list[str]:
        missing = set(range(len(picked))) - {x.entry for x in v.verdicts}
        return [f"no verdict for entries {sorted(missing)}"] if missing else []

    answer = llm.json(
        "filter",
        "Compare a proposed feature idea for click with changelog entries of later click "
        f"releases. {SAME_FEATURE} For same_feature and related, quote the decisive words of "
        "the idea and of the entry verbatim.",
        f"# Idea\n\n{text}\n\n# Entries\n\n"
        + "\n\n".join(f"## Entry {n} ({e['version']})\n\n{e['text']}" for n, e in enumerate(picked)),
        Verdicts, check)
    best, rank = {"label": "different"}, {"different": 0, "related": 1, "same_feature": 2}
    rows = []
    for v in answer.verdicts:
        if not 0 <= v.entry < len(picked):
            continue
        e = picked[v.entry]
        ok = (v.label == "different" or (_norm(v.idea_quote) in _norm(text) and v.idea_quote.strip()
                                         and _norm(v.entry_quote) in _norm(e["text"]) and v.entry_quote.strip()))
        row = {"gt": e["id"], "version": e["version"], "entry": e["text"], "label": v.label,
               "idea_quote": v.idea_quote, "entry_quote": v.entry_quote, "verified": bool(ok)}
        rows.append(row)
        if ok and rank[v.label] > rank[best["label"]]:
            best = row
    return {"best": best, "verdicts": rows}


# ---- mechanical recall (no model) --------------------------------------------------------

def _qualnames(source: str, module: str) -> list[tuple[str, int, int]]:
    out = []

    def walk(node, prefix):
        for n in getattr(node, "body", []):
            if isinstance(n, ast.If):
                walk(n, prefix)
            elif isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                q = f"{prefix}.{n.name}"
                start = min([n.lineno, *(d.lineno for d in n.decorator_list)])
                out.append((q, start, n.end_lineno))
                if isinstance(n, ast.ClassDef):
                    walk(n, q)

    try:
        walk(ast.parse(source), module)
    except SyntaxError:
        pass
    return out


def _innermost(defs, line: int, module: str) -> str:
    best = min((d for d in defs if d[1] <= line <= d[2]), key=lambda d: d[2] - d[1], default=None)
    return best[0] if best else module


def changed_symbols(commit: str) -> set[str]:
    """Symbols of src/click a commit changes (vs its first parent), by AST, no model."""
    patch = git("diff", "-U0", f"{commit}^1", commit, "--", "src/click")
    added, removed = changed_lines(patch)
    out = set()
    for side, rev, lines_by_file in (("new", commit, added), ("old", f"{commit}^1", removed)):
        for file, lines in lines_by_file.items():
            module = file.removeprefix("src/").removesuffix(".py").replace("/", ".").removesuffix(".__init__")
            try:
                source = git("show", f"{rev}:{file}")
            except subprocess.CalledProcessError:
                continue
            defs = _qualnames(source, module)
            out |= {_innermost(defs, n, module) for n in lines}
    return out


@dataclass
class Recall:
    mapped: int
    unmapped: int
    hits_symbol: int
    hits_module: int
    coverage_symbol: float
    rows: list[dict]


def _hit(points: list[str], symbols: set[str]) -> bool:
    return any(p == s or s.startswith(p + ".") or p.startswith(s + ".") and s.count(".") >= 2
               for p in points for s in symbols)


def mechanical_recall(tag: str, gt: list[dict], points, pkg: gp.Package) -> Recall:
    """For each later feature: the code it changed (its PR's diff, else the symbols its entry
    names); hit if an old growth point's primary or related symbol is on that code."""
    log = git("log", "--format=%H %s", f"{tag}..{load()['backtest']['newest']}")
    by_pr = {}
    for line in log.splitlines():
        sha, subject = line.split(" ", 1)
        for n in re.findall(r"\(#(\d+)\)|pull request #(\d+)", subject):
            by_pr.setdefault(int(n[0] or n[1]), sha)
    point_symbols = [[p.primary_symbol, *p.related_symbols] for p in points]
    point_modules = {s.rsplit(".", 1)[0] if s.count(".") > 1 else s for ps in point_symbols for s in ps}
    rows, hs, hm, unmapped = [], 0, 0, 0
    for e in gt:
        symbols, source = set(), ""
        commits = [by_pr[n] for n in e["prs"] if n in by_pr]
        for c in commits:
            symbols |= changed_symbols(c)
        if symbols:
            source = "pr diff"
        else:
            for ref in gp.CODE_REF.findall(e["text"]):
                head, *rest = ref.removeprefix("click.").split(".")
                for q in pkg.by_short.get(head, []):
                    symbols.add(".".join([q, *rest]))
            source = "entry names" if symbols else ""
        if not symbols:
            unmapped += 1
            rows.append({"gt": e["id"], "text": e["text"], "source": "unmapped"})
            continue
        modules = {".".join(s.split(".")[:2]) for s in symbols}
        hit_s = any(_hit(ps, symbols) for ps in point_symbols)
        hit_m = bool({".".join(m.split(".")[:2]) for m in point_modules} & modules)
        hs += hit_s
        hm += hit_m
        rows.append({"gt": e["id"], "version": e["version"], "text": e["text"], "source": source,
                     "symbols": sorted(symbols)[:12], "hit_symbol": hit_s, "hit_module": hit_m})
    public = [q for q in pkg.symbols if not any(p.startswith("_") and not p.startswith("__")
                                                for p in q.split(".")[1:])]
    covered = sum(1 for q in public if _hit([s for ps in point_symbols for s in ps], {q}))
    return Recall(len(gt) - unmapped, unmapped, hs, hm, covered / len(public) if public else 0.0, rows)


# ---- runner and report -------------------------------------------------------------------

def old_image(tag: str, commit: str) -> str:
    from jinja2 import Environment, FileSystemLoader, StrictUndefined

    from .docker_utils import build

    cfg = load()
    env = Environment(loader=FileSystemLoader(ROOT / "factory" / "templates"),
                      undefined=StrictUndefined, keep_trailing_newline=True)
    text = env.get_template("Dockerfile.j2").render(
        repo_url=cfg["repo"]["url"], base_commit=commit, **cfg["docker"])
    context = ROOT / "cache" / "backtest" / tag / "image"
    context.mkdir(parents=True, exist_ok=True)
    (context / "Dockerfile").write_text(text)
    return build(context, f"tf-backtest-{tag}")


def random_baseline(pkg: gp.Package, gt_rows: list[dict], n_points: int, size: int) -> float:
    """Mean symbol-level recall of *n_points* random public symbols, each with *size*
    symbols like a growth point (seeded; no model)."""
    import random

    cfg = load()["backtest"]
    rng = random.Random(cfg["baseline_seed"])
    public = sorted(q for q in pkg.symbols if not any(p.startswith("_") and not p.startswith("__")
                                                      for p in q.split(".")[1:]))
    mapped = [set(r["symbols"]) for r in gt_rows if r.get("symbols")]
    total = 0.0
    for _ in range(cfg["baseline_trials"]):
        pts = [rng.sample(public, min(size, len(public))) for _ in range(n_points)]
        total += sum(any(_hit(p, s) for p in pts) for s in mapped) / max(len(mapped), 1)
    return total / cfg["baseline_trials"]


def run(tag: str, mode: str) -> int:
    from .docker_utils import Container

    cfg = load()
    out = ROOT / "reports" / "backtest"
    out.mkdir(parents=True, exist_ok=True)
    llm = LLM(mode=mode, log_file=out / f"{tag}_llm.jsonl")
    repo = checkout(tag)
    print(f"backtest at {tag} = {repo.commit}", flush=True)
    kb = build_kb(tag, repo, llm)
    print(f"KB: {len(kb['code'].files)} files, {len(kb['past'])} past features, "
          f"{len(kb['points'])} growth points", flush=True)
    gt = ground_truth(tag, llm)
    print(f"ground truth: {len(gt)} feature/behaviour entries after {tag}", flush=True)
    offered = {p.id: p for c in cfg["categories"] for p in offered_points(c, kb["points"], {})}
    recall_all = mechanical_recall(tag, gt, kb["points"], kb["pkg"])
    recall_offered = mechanical_recall(tag, gt, list(offered.values()), kb["pkg"])
    avg = max(1, round(sum(1 + len(p.related_symbols) for p in kb["points"]) / max(len(kb["points"]), 1)))
    base_all = random_baseline(kb["pkg"], recall_all.rows, len(kb["points"]), avg)
    base_offered = random_baseline(kb["pkg"], recall_all.rows, len(offered), avg)
    print(f"mechanical recall: all {recall_all.hits_symbol}/{recall_all.mapped}, offered "
          f"{recall_offered.hits_symbol}/{recall_offered.mapped}; random {base_all:.2f}/{base_offered:.2f}",
          flush=True)
    with Container(old_image(tag, repo.commit)) as c:
        box = OldToolbox(repo, kb["code"], c, repo.commit)
        ideas = {"free": discover_old(tag, kb, box, llm, False),
                 "growth_points": discover_old(tag, kb, box, llm, True)}
    index = BM25([e["text"] for e in gt])
    results = {m: [{**i, **match(i, gt, index, llm)} for i in ideas[m]] for m in ideas}
    repo.reset()
    data = {"tag": tag, "commit": repo.commit, "ground_truth": gt, "results": results,
            "recall": {"all_points": recall_all.__dict__, "offered_points": recall_offered.__dict__,
                       "random_all": base_all, "random_offered": base_offered,
                       "n_points": len(kb["points"]), "n_offered": len(offered)},
            "llm": {"calls": llm.total.calls, "cached": llm.total.cached_calls, "cost": llm.total.cost}}
    (out / f"{tag}.json").write_text(json.dumps(data, indent=1, default=str))
    (out / f"{tag}.md").write_text(report(data))
    print(report(data))
    return 0


def report(d: dict) -> str:
    gt, res, rc = d["ground_truth"], d["results"], d["recall"]
    lines = [f"# Historical backtest at click {d['tag']} (`{d['commit']}`)\n",
             f"Ground truth: {len(gt)} feature or behaviour-change entries in CHANGES.md after "
             f"{d['tag']} up to {load()['backtest']['newest']} (Haiku labels, cached).\n",
             f"Definition: {SAME_FEATURE}\n", "## Precision\n",
             "| mode | ideas | same_feature | related | precision@N (same) | same or related |",
             "|---|---|---|---|---|---|"]
    for m, rows in res.items():
        same = sum(r["best"]["label"] == "same_feature" for r in rows)
        rel = sum(r["best"]["label"] == "related" for r in rows)
        n = len(rows) or 1
        lines.append(f"| {m} | {len(rows)} | {same} | {rel} | {same / n:.2f} | {(same + rel) / n:.2f} |")
    a, o = rc["all_points"], rc["offered_points"]
    lines += ["\n## Mechanical recall (no model)\n",
              "For each later feature, the code it changed (its PR's diff in the local git history, "
              "else the symbols its entry names), and whether an old growth point's primary or "
              "related symbol was on that code (same symbol, its class, or a method of it).\n",
              "| growth points | count | features mapped | hit (symbol) | recall | random baseline | hit (module) |",
              "|---|---|---|---|---|---|---|",
              f"| all ranked | {rc['n_points']} | {a['mapped']} (unmapped {a['unmapped']}) | {a['hits_symbol']} | "
              f"{a['hits_symbol'] / max(a['mapped'], 1):.2f} | {rc['random_all']:.2f} | {a['hits_module']} |",
              f"| offered to discovery (top 8 per category) | {rc['n_offered']} | {o['mapped']} | {o['hits_symbol']} | "
              f"{o['hits_symbol'] / max(o['mapped'], 1):.2f} | {rc['random_offered']:.2f} | {o['hits_module']} |",
              "\nRandom baseline: the same number of points, each a random set of public symbols of "
              "the average growth-point size (seeded, mean of the trials).\n",
              "## Matched examples (verified quotes)\n"]
    for m, rows in res.items():
        for r in rows:
            b = r["best"]
            if b["label"] == "same_feature":
                lines.append(f"- **{m}**: idea \"{r['title']}\" = {b['version']}: \"{b['entry'][:160]}\"  \n"
                             f"  idea quote: \"{b['idea_quote'][:120]}\"; entry quote: \"{b['entry_quote'][:120]}\"")
    lines += ["\n## Contamination caveat\n",
              "The model may remember click's history, so model-based precision can be inflated "
              "(the prompt names only the old release, the changelog stops there and the agent "
              "cannot search upstream, but training data cannot be removed). The mechanical recall "
              "uses no model and is not affected by memorisation. The free vs growth_points "
              "comparison runs under identical conditions, so it is the fair ablation.\n",
              f"LLM: {d['llm']['calls']} calls ({d['llm']['cached']} cached), ${d['llm']['cost']:.2f} notional."]
    return "\n".join(lines) + "\n"
