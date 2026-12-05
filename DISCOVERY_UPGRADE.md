# DISCOVERY_UPGRADE.md — Systematic feature discovery for the Coding Task Factory

## How to use this file

Put this file in the repo root next to CLAUDE.md. Then, in Claude Code, run one part at a time:

```
Read CLAUDE.md, docs/TECHNICAL.md and DISCOVERY_UPGRADE.md. Do Part A only.
Follow the "Rules for this upgrade" section. Stop at the end of the part and report.
```

Review each report, commit, then ask for the next part. Parts A → H are in dependency order.
Part H (historical backtest) is the most valuable evidence; do not skip it.

Status: Parts A-I done (see docs/TECHNICAL.md, "How features are discovered" and the part
sections). Replacing task_03 with candidate task_08 is recommended and awaits approval.

---

## 0. Context: what exists today (from docs/TECHNICAL.md)

- Base: pallets/click 8.5.1, `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`.
- Knowledge base (cached in `cache/kb`): L0 ast map, L1 module summaries (Haiku),
  L3 changelog labels from `CHANGES.md`.
- Discovery today: per category, a Sonnet agent with 6 tools (`outline`, `find_symbol`,
  `read_file`, `grep`, `run_probe`, `check_upstream`) invents 3 ideas. Code gates: size 30-150,
  grounding symbols exist, model-chosen search terms match nothing at base or pinned main,
  probe fails at base. Haiku review: bug fix / duplicate / offline. One idea per category is
  stored in `cache/run/selected.json`.
- Known gaps this upgrade fixes:
  1. Ideas come only from the model's judgement; there is no explicit, explainable reason
     *why* a feature is a natural next step for click.
  2. No demand evidence (no link to real user needs).
  3. Novelty depends on search terms the model chooses (missed the command-aliases recipe in
     `docs/extending-click.md`).
  4. Discovery does not know which code earlier tasks already occupy (diversity check fails
     on shared `Command` class body).
  5. Variation is measured on files/words, but the hackathon defines it as differences in
     **behaviour, rules, or interactions**.
  6. Nothing proves the discovery method predicts how click really grows.

## 1. Goal

Turn discovery from "the model invents features near existing code" into:

```
code + docs + changelog ──(mechanical extraction, no AI)──► GROWTH POINTS
GROWTH POINTS + demand evidence + occupied territory ──► discovery agent designs a feature AT a growth point
idea ──► existing gates + hardened novelty gates ──► spec ...
```

Principle stays the same: **AI creates, code judges.** Code decides *where* the code is likely
to grow; the model decides *what* feature to build there; code verifies everything.

## 2. Rules for this upgrade

1. **Read before writing.** Inspect the existing modules (discovery, filters, knowledge base,
   llm layer, graph, reports) and adapt to their real names and structure. Do not create
   parallel duplicates of existing functionality.
2. **Do not touch `tasks/` or `specs/`.** New candidate tasks go to `build/` only. Replacing a
   submitted task requires my explicit approval in chat.
3. **Never loosen an existing gate.** New checks are added; old ones stay.
4. **Replay must keep working.** Every new LLM call goes through the existing `llm.py` cache.
   Every external snapshot (GitHub issues etc.) is taken once, saved under `data/`, shipped,
   and read offline. Containers keep `--network none`.
5. **Feature flag.** Add `discovery.mode: free | growth_points` to config.yaml. `free` must
   reproduce today's behaviour exactly (same cache keys), so the existing run stays replayable.
6. **Deterministic code first.** Every mechanical extractor gets unit tests on a tiny fixture
   package under `tests/fixtures/`, not only on click.
7. **Verbatim quotes.** Whenever a model claims something is supported by a document (issue,
   docs section, changelog entry), it must return a verbatim quote, and code must check the
   quote really appears in that document. Unverifiable claims are discarded.
8. **Report and stop** at the end of each part: what was built, evidence (command output),
   numbers, open questions. Update docs/TECHNICAL.md as you go.

---

## Part A — Growth-point extraction (mechanical, no AI)

Create `factory/knowledge/growth_points.py` and a pydantic model `GrowthPoint` in schemas:

```
GrowthPoint:
  id: str                      # stable hash of (heuristic, primary_symbol, key evidence)
  heuristic: asymmetry | generalisation | composition_gap | stated_limitation | recipe | (trend is a weight, not a heuristic)
  primary_symbol: str          # e.g. click.types.Path
  related_symbols: list[str]
  evidence: list[{source: file path, line: int, text: str}]   # verbatim
  summary: str                 # templated by code, e.g. "Path has no option X that siblings A, B have"
  trend_weight: float          # from L3 (see A6)
  interaction_degree: int      # number of distinct callers/callees in L0 (or L2 if it exists)
  novelty_risk: low | high     # high for 'recipe'
```

Implement these extractors. Each returns a list of GrowthPoints with verbatim evidence.

**A1. Asymmetry.** Group sibling classes (same direct base class in click, e.g. all
`ParamType` subclasses; `Parameter` subclasses `Option`/`Argument`; `Command`/`Group`).
For each group, collect public `__init__` parameter names and public method names. A name
present in some siblings but missing in others is a candidate ("Y lacks capability X that its
siblings have"). Normalise names; ignore private names, `self`, `*args/**kwargs`; skip names
that are meaningless for a sibling only if code can tell (keep it simple; over-generate, rank
later).

**A2. Generalisation.** AST-scan public functions in modules involved in user-visible output
or parsing (formatting, termui, help, parser, types, core). Find hard-coded string and number
literals that shape behaviour (separators, widths, prefixes, fixed messages, fixed limits).
Exclude trivial literals (0, 1, -1, "", None, True, False) and logging/debug strings.
Candidate: "this behaviour is fixed; it could be configurable".

**A3. Composition gaps.** AST-find `raise` statements (TypeError, ValueError, UsageError,
BadParameter...) whose message contains patterns like `cannot`, `not supported`, `only`,
`mutually`, `together`, `not allowed`, and whose condition references 2+ parameters/attributes.
Candidate: "A and B cannot be combined today".

**A4. Stated limitations.** Grep `docs/` and source comments/docstrings for:
`TODO`, `FIXME`, `XXX`, `not supported`, `currently`, `is not possible`, `cannot`, `workaround`,
`you have to`, `limitation`, `in the future`. Keep the paragraph/line as evidence and map it to
the nearest symbol when possible.

**A5. Recipes (risk list, not idea source).** Find docs sections whose code blocks subclass
click classes or override click methods (e.g. `class X(click.Group)` with overridden methods).
Mark `novelty_risk: high`. These are mainly used by the novelty gate (Part D) to block
"build the documented recipe into click" ideas. Discovery may only use them if config
`discovery.allow_recipe_points: true` (default false).

**A6. Trend weight.** From L3 labels, count past changelog features per module/category.
`trend_weight` = normalised count for the growth point's module (areas click keeps growing
score higher).

**A7. Interaction degree.** From L0 (or L2 if present): number of distinct symbols that call
or are called by the primary symbol. Higher = the feature will interact with more of click.

**A8. Rank, dedupe, cache.** Dedupe by (heuristic, primary_symbol). Score =
documented weighted sum of trend_weight, interaction_degree, evidence count (weights in
config). Save `cache/kb/growth_points.json` and a human-readable `reports/growth_points.md`
(table per heuristic, top 20 overall, with evidence lines).

Make target: `make growth-points`.

**Done when:** unit tests pass on the fixture package (each extractor finds the planted case
and ignores the planted decoys); on click, the report lists growth points per heuristic with
verbatim evidence; you show me the top 20 and 5 random ones, and give your honest view of how
many look useful vs noise. Stop.

---

## Part B — Occupied territory

Create `factory/knowledge/territory.py`:

1. For any patch, map every changed line to its enclosing function/class (AST on the patched
   file) → `touched_symbols`; also record `primary_symbol` (the symbol with most added lines)
   and `files`.
2. Build `cache/run/territory.json` from all accepted tasks in `tasks/` (and from tasks
   accepted earlier in the current run).
3. Provide `territory_summary()` → a short text block: per accepted task, one line with title,
   primary symbol, touched symbols.

Gate (code): a new idea whose `primary_symbol` equals an occupied primary symbol, or whose
main edit location is an occupied class body, is rejected with reason `territory_overlap`.
Make the rule configurable but default ON.

**Done when:** territory for the current 5 tasks is computed and shown (it must reproduce the
known overlap: task_03 and task_04 both edit the `Command` class body); unit tests pass. Stop.

---

## Part C — Discovery at growth points

Change discovery so that, when `discovery.mode: growth_points`:

1. **Category → growth points.** For each category, select the top K (config, default 8)
   growth points relevant to it (map by module/symbol; document the mapping in config.yaml),
   excluding occupied territory and `recipe` points.
2. **Context packet for the discovery agent** (order: stable → volatile):
   L0/L1 summaries (existing) → L3 style examples (existing) → the K growth points with their
   verbatim evidence → `territory_summary()` → category instructions → output schema.
3. **Output schema change.** Each idea must include:
   `growth_point_id`, `heuristic`, `rationale` (why this feature is the natural next step at
   that point), plus the existing fields.
4. **New code gates:**
   - `growth_point_id` exists in the K points given;
   - the idea's grounding symbols include the growth point's `primary_symbol` or one of its
     `related_symbols`;
   - territory gate from Part B.
5. **Heuristic diversity across the run:** the 5 selected tasks must come from at least 3
   different heuristics (configurable). Selection logic must be written down in TECHNICAL.md,
   including how one idea is chosen when several pass (state the exact rule).
6. Keep all existing gates (size, grounding, text novelty, probe, Haiku review).

Run discovery only (no construction) for all 5 categories in growth-point mode into `build/`.

**Done when:** `reports/discover_growth/` shows, per category, the K growth points offered,
the ideas, which growth point each idea came from, every gate result, and the selected idea.
Compare side by side with the existing free-mode discovery report. Stop.

---

## Part D — Hardened novelty gates

Add two gates; both run in discovery AND again after implementation (before acceptance).

**D1. Patch-derived terms (post-implementation).** From the solution patch, extract by code:
new public names (functions, classes, methods, parameters/kwargs added to public signatures),
new user-visible string literals longer than 12 characters. Grep each term (case-insensitive,
word-boundary where sensible) in `src/`, `docs/`, `CHANGES.md` at base AND at pinned main.
Any hit on a *new public name* → reject with evidence. Hits on generic words → recorded as
warnings, not rejections (log the decision rule).

**D2. Docs-section check (semantic).** Split `docs/` into sections (by headings). For an idea
or spec, retrieve the top 5 sections by a simple BM25 over section text (implement or use a
small dependency; no network, deterministic). Ask Haiku: "Does this section already provide
this feature or describe how users implement it themselves (e.g. a recipe)?" The model must
return `yes|no` plus a verbatim quote; code verifies the quote. A verified `yes` → reject with
reason `documented_or_recipe`.

Also block ideas whose growth point is a `recipe` point (Part A5) unless explicitly allowed.

**Re-run both gates on the 5 submitted tasks** and report the result per task. I expect
task_03 (command aliases) to be flagged by D2; if it is, do NOT change tasks/ — report it and
wait for my decision.

**Done when:** unit tests for D1 term extraction pass; D2 runs offline from cache in replay;
the report on the 5 submitted tasks is shown. Stop.

---

## Part E — Demand evidence (offline snapshot)

1. `scripts/snapshot_issues.py`: one-off, with network, using `gh` CLI or the GitHub REST API:
   fetch pallets/click issues and pull requests (open and closed): number, title, state,
   labels, created/closed dates, first ~2,000 chars of body, and for PRs whether merged and
   which files they touch (if cheap). Save `data/click_issues.json` with the snapshot date.
   Document the date in TECHNICAL.md. This file is shipped; the factory never calls GitHub.
2. `factory/knowledge/demand.py`: for an idea/spec, BM25-retrieve top N (default 8) issues/PRs,
   then Haiku judges each: `requests_this_feature | implements_this_feature | unrelated`, with
   a verbatim quote verified by code.
3. Rules:
   - an **open or merged PR that implements the feature** → reject (`in_flight_upstream`);
   - verified feature-request issues → stored as `demand_evidence` on the idea/spec;
   - no evidence → allowed (demand is a bonus signal, not a requirement), but recorded as
     `demand: none`.
4. Add demand evidence as a tie-breaker in selection (Part C5) and show it in reports.

**Done when:** snapshot exists with counts; demand results are shown for the 5 submitted tasks
and the new growth-point ideas; replay works without network. Stop.

---

## Part F — Variation report on the official axes

The hackathon defines variation as differences in **behaviour, rules, or interactions**.

1. Extend the spec (or derive from it, by a schema-validated Haiku/Sonnet call grounded in the
   spec text with verbatim quotes) three short fields per task:
   - `behaviour`: what the feature does (one sentence);
   - `rules`: the constraints/validation logic it introduces (list);
   - `interactions`: existing click features it touches (list of symbols/features, cross-checked
     by code against the patch's `touched_symbols` from Part B).
2. `quality/diversity.py`: produce the table task × (behaviour, rules, interactions, heuristic,
   growth point). Official pass/fail: no two tasks may be the same on all three axes, and
   instruction word overlap must stay below the configured threshold. Keep the existing
   structural checks (shared files/functions/class bodies) as **reported warnings** with the
   explanation, not as the pass/fail criterion. Document this distinction in TECHNICAL.md:
   the official criterion follows the guide's wording; structural overlap is extra information.

**Done when:** the table for the current 5 tasks is shown, with the official verdict and the
structural warnings listed separately. Stop.

---

## Part G — Construction from growth-point ideas (new candidates only)

Run the existing construction pipeline (spec → tests → implement → split → instruct → package
→ validate) on the growth-point ideas from Part C, writing ONLY to `build/`.
Use the hardened novelty gates (Part D) and demand evidence (Part E).

Produce `reports/growth_run/summary.md`: per candidate — heuristic, growth point, demand,
gates, rewards, rounds, mutation score, cost — plus yield (accepted / attempted) and the
distribution of rejection reasons.

**Done when:** the summary is shown. Then recommend, with reasons, which (if any) new candidate
should replace which submitted task (task_03 is the expected first candidate, ideally replaced
by a task from a different heuristic). Do not replace anything until I approve. Stop.

---

## Part H — Historical backtest (does the method predict real growth?)

Purpose: show that growth points + discovery propose features that click ACTUALLY added later.
These are never submitted as tasks; they only validate the method.

1. **Pick an old release** (suggest a click 8.0.x or 8.1.x tag; choose one with enough later
   feature entries in CHANGES.md before 8.5.1; justify the choice). Record its full hash.
2. **Build a time-sliced knowledge base at the old commit**: L0 and L1 from the old source;
   L3 from CHANGES.md **truncated to versions ≤ the old release** (critical: no future
   leakage from the changelog). Growth points (Part A) from the old source and old docs.
   Store under `cache/backtest/<tag>/`. Do not reuse current-commit caches.
3. **Ground truth**: parse CHANGES.md entries for versions after the old release up to 8.5.1;
   keep feature/behaviour-change entries (Haiku labelling, cached; exclude bug fixes and
   docs/tooling-only entries). Save the list with version numbers.
4. **Run discovery** (no construction) at the old commit in both modes:
   `free` and `growth_points`, same budget (e.g. 30 ideas each across the categories).
   The prompt must not mention later versions.
5. **Matching**: for each idea, BM25-retrieve top 5 ground-truth entries; Haiku judges
   `same_feature | related | different` with verbatim quotes from both texts, verified by code.
   Use a strict definition of `same_feature` (same capability and same place in the API), and
   write it in the report.
6. **Metrics** (per mode):
   - precision@N: share of ideas that match a real later feature (`same_feature`);
   - also report `related` separately;
   - **mechanical recall (model-free)**: for each real later feature, did any growth point at
     the old commit sit on the symbol/module the feature later changed? (Use the later
     commit's diff if obtainable offline from the local clone's git history; otherwise map by
     the symbols named in the changelog entry.) This metric involves no model at all, so it is
     not affected by training-data memorisation.
7. **Contamination caveat** (write it in the report): the model may remember click's history,
   so model-based precision can be inflated; the mechanical recall is the uncontaminated
   number, and the free-vs-growth-points comparison under identical conditions is the fair
   ablation.

Make target: `make backtest TAG=<tag>`. Fully cached; `make backtest` in replay works offline.

**Done when:** `reports/backtest/<tag>.md` shows ground-truth count, ideas per mode, matched
examples with quotes, precision for both modes, mechanical recall, and the caveat. Stop.

---

## Part I — Documentation and evidence

Update docs/TECHNICAL.md with a new section "How features are discovered":

1. the growth-point heuristics (with one real example each from `reports/growth_points.md`);
2. how discovery uses them (context packet, schema, gates, territory, selection rule);
3. novelty gates D1/D2 and what they caught on the submitted tasks;
4. demand evidence (snapshot date, counts, how it is used);
5. variation on behaviour/rules/interactions (table);
6. backtest results and caveat;
7. trade-offs: over-generation of growth points vs model creativity; demand as bonus not gate;
   stricter novelty may lower yield; time-sliced KB cost.

Update the requirements traceability table: "Task variation" and "Features must not exist
upstream" rows should point to Parts C, D, F; add a row "Realistic features" pointing to
growth points, demand evidence and the backtest.

Add make targets to README: `growth-points`, `demand-snapshot`, `novelty-recheck`,
`backtest`. Run `make test`, `make validate`, `make lint-tasks` and confirm nothing regressed.

**Done when:** docs updated, all existing checks still green, and `make replay` still
reproduces the submitted tasks byte-identically. Stop.
