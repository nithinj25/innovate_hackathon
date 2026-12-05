"""Hardened novelty gates (DISCOVERY_UPGRADE.md Part D).

D1, patch-derived terms (after implementation): new public names and new user-visible
strings are taken from the patch by code and searched in src/, docs/ and CHANGES.md at the
base commit and at pinned upstream main.

Decision rule for a new public name:
- a "mirrored" name is not new: a new method whose short name already exists in the package
  (an override) or a new parameter that another function already has (the asymmetry
  heuristic: Argument gaining Option's `allow_from_autoenv`). Its hits are warnings; that the
  behaviour is new is proven by the probe (fails at base) and the F2P tests.
- "specific" names (contain an underscore, are CamelCase, or name a new function or class)
  are searched as whole words; any hit rejects.
- a plain single word used as a new parameter or attribute (e.g. `extensions`, `unique`) is
  searched only in code-shaped forms (`name=`, `.name`, `"name"`/`'name'`); a hit rejects. The
  bare word is also searched and its hits are recorded as warnings only (prose).
New string literals (> `novelty.literal_min_chars`) are searched verbatim; hits are warnings.

D2, docs sections (discovery and after implementation): docs/ split by headings, top K
sections by BM25 for the idea, a Haiku judge decides whether a section already provides the
feature or shows users how to build it themselves (a recipe), with a verbatim quote that code
verifies. A verified "yes" rejects (`documented_or_recipe`).
"""
import ast
import math
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import Field

from ..config import load
from ..knowledge.growth_points import FENCE, SKIP_DOCS, Package
from ..llm import LLM
from ..quality.backtranslate import _norm
from ..repo import Repo
from ..schemas import Strict

WORD = re.compile(r"[a-z0-9]+")
SPECIFIC = re.compile(r"_|[a-z][A-Z]")


# ---- D1: terms from the patch ----------------------------------------------------------

@dataclass
class Terms:
    names: dict[str, str] = field(default_factory=dict)  # name -> kind
    literals: list[str] = field(default_factory=list)


def _public(q: str) -> bool:
    return not any(p.startswith("_") and not p.startswith("__") for p in q.split(".")[1:])


def _params(node: ast.AST) -> set[str]:
    a = node.args
    return {x.arg for x in [*a.posonlyargs, *a.args, *a.kwonlyargs]
            if x.arg not in ("self", "cls") and not x.arg.startswith("_")}


def _strings(pkg: Package) -> set[str]:
    min_chars = load()["novelty"]["literal_min_chars"]
    out = set()
    for m in pkg.modules:
        docs = set()
        for n in ast.walk(m.tree):
            if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                if n.body and isinstance(n.body[0], ast.Expr):
                    docs.add(id(getattr(n.body[0], "value", None)))
        for n in ast.walk(m.tree):
            if (isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs
                    and len(n.value) > min_chars):
                out.add(n.value)
    return out


def patch_terms(before: Package, after: Package) -> Terms:
    """New public names (classes, functions, methods, parameters) and new string literals."""
    t = Terms()
    known_params = {p for n, _ in before.symbols.values()
                    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) for p in _params(n)}
    for q, (node, _) in after.symbols.items():
        if not _public(q):
            continue
        short = q.rsplit(".", 1)[-1]
        if q not in before.symbols:
            if short.startswith("__"):
                continue
            if short in before.by_short:
                # An override (e.g. Argument.resolve_envvar_value over Parameter's) mirrors
                # an existing name: warning only.
                t.names.setdefault(short, "mirrored")
            else:
                t.names[short] = "class" if isinstance(node, ast.ClassDef) else "function"
            continue
        old = before.symbols[q][0]
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and isinstance(
                old, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for p in sorted(_params(node) - _params(old)):
                # A parameter another function already has (Argument gaining Option's
                # allow_from_autoenv: the asymmetry heuristic) mirrors existing API.
                t.names.setdefault(p, "mirrored" if p in known_params else "parameter")
    t.literals = sorted(_strings(after) - _strings(before))
    return t


def name_patterns(name: str, kind: str) -> tuple[list[str], list[str]]:
    """(rejecting regexes, warning-only regexes) for a new public name (see module doc)."""
    if kind in ("class", "function") or SPECIFIC.search(name):
        return [rf"\b{name}\b"], []
    return [rf"\b{name}\s*=", rf"\.{name}\b", rf"[\"']{name}[\"']"], [rf"\b{name}\b"]


@dataclass
class D1Result:
    rejections: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    terms: Terms = field(default_factory=Terms)


def check_terms(terms: Terms, search) -> D1Result:
    """*search(regex) -> list of 'where: hit'* over base and upstream."""
    r = D1Result(terms=terms)
    for name, kind in sorted(terms.names.items()):
        if kind == "mirrored":
            if hits := search(rf"\b{name}\b"):
                r.warnings.append(f"mirrored name {name!r} exists elsewhere in click "
                                  f"({len(hits)} hits): {hits[0]}")
            continue
        hard, soft = name_patterns(name, kind)
        for pattern in hard:
            if hits := search(pattern):
                r.rejections.append(f"new {kind} {name!r} already appears ({pattern}): {hits[0]}")
                break
        else:
            for pattern in soft:
                if hits := search(pattern):
                    r.warnings.append(f"word {name!r} appears in prose ({len(hits)} hits): {hits[0]}")
    for text in terms.literals:
        if hits := search(re.escape(text)):
            r.warnings.append(f"string {text[:60]!r} already appears: {hits[0]}")
    return r


def _grep(repo: Repo, pattern: str, ref: str) -> list[str]:
    """Like filters.grep_hits (same paths, case-insensitive ERE), minus `exclude_paths`."""
    import subprocess

    from .filters import SEARCH_PATHS

    excludes = [f":(exclude){p}" for p in load()["novelty"]["exclude_paths"]]
    p = subprocess.run(["git", "grep", "-nIiE", "-e", pattern, ref, "--", *SEARCH_PATHS, *excludes],
                       cwd=repo.path, capture_output=True, text=True, errors="replace")
    if p.returncode > 1:
        raise ValueError(p.stderr.strip())
    return [h.removeprefix(ref + ":")[:200] for h in p.stdout.splitlines()]


def repo_search(repo: Repo, upstream: str):
    def search(pattern: str) -> list[str]:
        return ([f"base: {h}" for h in _grep(repo, pattern, repo.commit)]
                + [f"upstream main: {h}" for h in _grep(repo, pattern, upstream)])

    return search


def recipe_overlap(touched: list[str], recipe_points: list[dict]) -> list[str]:
    """Methods a patch changes that a documented recipe overrides (a warning, by code)."""
    out = []
    for p in recipe_points:
        shared = sorted(set(touched) & set(p["related_symbols"]))
        if shared:
            src = sorted({e["source"] for e in p["evidence"]})
            out.append(f"changes {', '.join(shared)}, which docs recipes override ({', '.join(src)})")
    return out


def d1(repo: Repo, patch: str, upstream: str, package: str = "click") -> D1Result:
    repo.reset()
    before = Package(repo.path, package)
    repo.apply(patch)
    try:
        after = Package(repo.path, package)
    finally:
        repo.reset()
    return check_terms(patch_terms(before, after), repo_search(repo, upstream))


# ---- D2: docs sections -----------------------------------------------------------------

@dataclass
class Section:
    id: str
    file: str
    line: int
    text: str


def sections(root: Path) -> list[Section]:
    out = []
    for path in sorted((root / "docs").rglob("*.md")):
        if path.name in SKIP_DOCS:
            continue
        file = str(path.relative_to(root))
        lines = path.read_text().splitlines()
        start, heading, in_fence = 1, "(top)", False
        for i, text in enumerate(lines + ["# (end)"], 1):
            if FENCE.match(text):
                in_fence = not in_fence
            if not in_fence and re.match(r"#{1,6} ", text):
                body = "\n".join(lines[start - 1:i - 1]).strip()
                if body:
                    out.append(Section(f"{file}#{heading}", file, start, body))
                start, heading = i, text.lstrip("# ").strip()
    return out


def tokens(text: str) -> list[str]:
    return WORD.findall(text.lower())


class BM25:
    def __init__(self, docs: list[str]):
        cfg = load()["novelty"]["bm25"]
        self.k1, self.b = cfg["k1"], cfg["b"]
        self.docs = [Counter(tokens(d)) for d in docs]
        self.lens = [sum(d.values()) for d in self.docs]
        self.avg = sum(self.lens) / len(self.lens) if self.lens else 1.0
        df = Counter(t for d in self.docs for t in d)
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}

    def scores(self, query: str) -> list[float]:
        q = tokens(query)
        out = []
        for d, length in zip(self.docs, self.lens):
            s = 0.0
            for t in q:
                f = d.get(t, 0)
                if f:
                    s += self.idf[t] * f * (self.k1 + 1) / (
                        f + self.k1 * (1 - self.b + self.b * length / self.avg))
            out.append(s)
        return out

    def top(self, query: str, k: int) -> list[int]:
        s = self.scores(query)
        return sorted(range(len(s)), key=lambda i: (-s[i], i))[:k]


class SectionVerdict(Strict):
    section: int
    provides_or_recipe: bool = Field(description="True if the section already provides the "
                                     "feature or shows users how to build it themselves")
    quote: str = Field(description="Verbatim excerpt of the section supporting a True verdict; "
                       "empty when False")


class DocsJudgement(Strict):
    verdicts: list[SectionVerdict]


@dataclass
class D2Result:
    rejection: str = ""
    sections: list[str] = field(default_factory=list)
    verdicts: list[dict] = field(default_factory=list)


def feature_text(title: str, summary: str, public_api: list[str]) -> str:
    return f"{title}\n{summary}\nAPI: {'; '.join(public_api)}"


def d2(feature: str, docs: list[Section], llm: LLM) -> D2Result:
    cfg = load()["novelty"]
    index = BM25([s.text for s in docs])
    picked = [docs[i] for i in index.top(feature, cfg["docs_top_k"])]
    listing = "\n\n".join(f"## Section {n}: {s.id}\n\n{s.text[:cfg['section_chars']]}"
                          for n, s in enumerate(picked))

    def complete(v: DocsJudgement) -> list[str]:
        missing = set(range(len(picked))) - {x.section for x in v.verdicts}
        return [f"no verdict for sections {sorted(missing)}"] if missing else []

    answer = llm.json(
        "filter",
        "You check whether a proposed feature for the click library already exists. For each "
        "documentation section, answer provides_or_recipe=true only if the section already "
        "offers this feature in click, or shows users how to implement this same feature "
        "themselves (for example by subclassing a click class). Related but different features "
        "are false. For true, quote the decisive excerpt of the section verbatim; for false, "
        "leave the quote empty.",
        f"# Proposed feature\n\n{feature}\n\n# Documentation sections\n\n{listing}",
        DocsJudgement, complete,
    )
    r = D2Result(sections=[s.id for s in picked])
    for v in sorted(answer.verdicts, key=lambda x: x.section):
        if not 0 <= v.section < len(picked):
            continue
        s = picked[v.section]
        verified = bool(v.quote.strip()) and _norm(v.quote) in _norm(s.text)
        r.verdicts.append({"section": s.id, "line": s.line, "yes": v.provides_or_recipe,
                           "quote": v.quote, "verified": verified})
        if v.provides_or_recipe and verified and not r.rejection:
            r.rejection = f"documented_or_recipe: {s.id} (docs line {s.line}): {v.quote[:200]!r}"
    return r
