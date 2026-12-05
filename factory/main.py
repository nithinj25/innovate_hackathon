"""CLI: run, replay, validate, lint-tasks, kb, discover, mutate."""
import argparse
import sys
from pathlib import Path

from .config import ROOT


def cmd_lint() -> int:
    from .lint.task_lint import lint_all

    failed = False
    for name, errors in lint_all().items():
        print(f"{name}: {'ok' if not errors else f'{len(errors)} problem(s)'}")
        for e in errors:
            failed = True
            print(f"  {e}")
    return int(failed)


def cmd_validate(only: list[str]) -> int:
    from .stages.harbor_gate import harbor_gate
    from .stages.precheck import precheck

    tasks = sorted(p for p in (ROOT / "tasks").glob("task_*") if p.is_dir())
    if only:
        tasks = [t for t in tasks if t.name in only]
    if not tasks:
        print("no tasks found")
        return 1
    failed = False
    rows = []
    for task in tasks:
        pre = precheck(task)
        for c in pre.checks:
            print(f"{task.name}  {'ok  ' if c.ok else 'FAIL'}  {c.name}", flush=True)
        if not pre.ok:
            failed = True
            print(pre.feedback())
            rows.append((task.name, "FAIL", "-", "-"))
            continue
        gates = {g.agent: g for g in harbor_gate(task)}
        for g in gates.values():
            if not g.ok:
                failed = True
                print(f"{task.name} {g.agent}: reward {g.reward} {g.error}\n{g.log}")
        rows.append((task.name, "ok", gates["nop"].reward, gates["oracle"].reward))
    print(f"\n{'task':10} {'precheck':9} {'nop':5} oracle")
    for name, pre_state, nop, oracle in rows:
        print(f"{name:10} {pre_state:9} {nop!s:5} {oracle}")
    return int(failed)


def have_credentials(backend: str) -> tuple[bool, str]:
    """(usable, how) for the configured LLM backend. Never prints secrets."""
    import json
    import os
    import subprocess

    if backend == "claude_code":
        from .claude_cli import CLIError, child_env, executable

        try:
            exe = executable()
        except CLIError as e:
            return False, str(e)
        p = subprocess.run([exe, "auth", "status", "--json"], capture_output=True, text=True,
                           env=child_env(), timeout=60)
        try:
            status = json.loads(p.stdout)
        except json.JSONDecodeError:
            return False, "`claude auth status` gave no answer"
        if not status.get("loggedIn"):
            return False, "Claude Code is not logged in (run `claude` and /login)"
        return True, f"Claude Code CLI, {status.get('authMethod')} ({status.get('subscriptionType')})"
    if os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        return True, "API key from the environment"
    if (Path.home() / ".config" / "anthropic").is_dir():
        return True, "`ant auth login` profile"
    return False, "no API key and no `ant auth login` profile"


def cmd_kb(no_llm: bool) -> int:
    from .knowledge import l1_summaries, l3_history
    from .knowledge.l0_map import CodeMap
    from .llm import LLM
    from .repo import base_repo

    repo = base_repo()
    code = CodeMap(repo.path)
    entries = l3_history.load_features(repo.path)
    print(f"L0  {len(code.files)} files, {len(code.symbols)} symbols, ~{len(code.text) // 4} tokens")
    print(f"L3  {len(entries)} past features, ~{sum(len(e.text) for e in entries) // 4} tokens")
    llm = LLM(log_file=ROOT / "reports" / "kb" / "llm.jsonl")
    ok, how = have_credentials(llm.backend)
    if no_llm or not ok:
        print(f"L1 and L3 labels: SKIPPED ({'--no-llm' if no_llm else how})")
        return 0
    print(f"LLM backend: {llm.backend}, {how}; summarise={llm.model('summarise')}, "
          f"filter={llm.model('filter')}")
    import json

    summaries = l1_summaries.summarise(code, llm)
    l1 = l1_summaries.render(summaries)
    print(f"L1  ~{len(l1) // 4} tokens; L0+L1 ~{(len(l1) + len(code.text)) // 4} tokens")
    labels = l3_history.label(entries, llm)
    counts = {c: list(labels.values()).count(c) for c in sorted(set(labels.values()))}
    out = ROOT / "cache" / "kb"
    out.mkdir(parents=True, exist_ok=True)
    (out / "l1_summaries.json").write_text(json.dumps(summaries, indent=1))
    (out / "l3_features.json").write_text(json.dumps(
        [{"version": e.version, "text": e.text, "category": labels.get(i)}
         for i, e in enumerate(entries)], indent=1))
    print(f"L3  {len(labels)} of {len(entries)} labelled: {counts}")
    t = llm.total
    print(f"LLM {t.calls} calls ({t.cached_calls} cached), {t.input + t.cache_write + t.cache_read} "
          f"input and {t.output} output tokens, cost ${t.cost:.4f}"
          f"{' (notional: subscription)' if llm.backend == 'claude_code' else ''}")
    return 0


def cmd_discover(categories: list[str]) -> int:
    """Phase 4: ideas per category, filtered by code gates, one selected per category."""
    import json

    from .config import load
    from .docker_utils import Container, base_image
    from .knowledge.l0_map import CodeMap
    from .knowledge.tools import Toolbox
    from .llm import LLM
    from .repo import base_repo
    from .stages.discover import discover
    from .stages.filters import filter_ideas, select

    cfg = load()
    categories = categories or cfg["categories"]
    unknown = set(categories) - set(cfg["categories"])
    if unknown:
        print(f"unknown categories: {sorted(unknown)}")
        return 1
    out = ROOT / "reports" / "discover"
    out.mkdir(parents=True, exist_ok=True)
    llm = LLM(log_file=out / "llm.jsonl")
    ok, how = have_credentials(llm.backend)
    if not ok:
        print(f"discover needs a model: {how}")
        return 1
    print(f"LLM backend: {llm.backend}, {how}; discover={llm.model('discover')}, "
          f"filter={llm.model('filter')}", flush=True)
    repo = base_repo()
    code = CodeMap(repo.path)
    selected_file = out / "selected.json"
    chosen = json.loads(selected_file.read_text()) if selected_file.exists() else {}
    with Container(base_image()) as c:
        box = Toolbox(repo, code, c, cfg["repo"]["upstream_commit"])
        for category in categories:
            avoid = [f"{i['title']} (primary {i['primary_symbol']})"
                     for cat, i in chosen.items() if cat != category]
            ideas, info = discover(category, llm, box, avoid)
            verdicts = filter_ideas(ideas.ideas, llm, repo, code, box.run_probe)
            (out / f"{category}.json").write_text(json.dumps(
                {"run": info, "verdicts": [v.as_dict() for v in verdicts]}, indent=1))
            print(f"\n{category}: {len(verdicts)} ideas, agent {info['steps']} turns ({info['stop']})")
            for v in verdicts:
                print(f"  {'PASS' if v.ok else 'drop'}  {v.idea.title}  [{v.idea.primary_symbol}]")
                for name, problem in v.checks.items():
                    if problem:
                        print(f"        {name}: {problem.splitlines()[0][:160]}")
            others = {cat: i for cat, i in chosen.items() if cat != category}
            used = {i["primary_symbol"] for i in others.values()}
            pick = select({category: [v for v in verdicts if v.idea.primary_symbol not in used]})
            if category in pick:
                chosen[category] = pick[category].model_dump()
            else:
                chosen.pop(category, None)
            selected_file.write_text(json.dumps(chosen, indent=1))
    print("\nselected:")
    for category in cfg["categories"]:
        idea = chosen.get(category)
        print(f"  {category:18} {idea['title'] if idea else '-- none --'}")
    t = llm.total
    print(f"LLM {t.calls} calls ({t.cached_calls} cached), {t.output} output tokens, "
          f"cost ${t.cost:.2f}{' (notional: subscription)' if llm.backend == 'claude_code' else ''}")
    return int(any(c not in chosen for c in categories))


def cmd_discover_growth(categories: list[str]) -> int:
    """Part C: discovery at growth points, into reports/discover_growth and build/ only."""
    import json

    from .config import load
    from .docker_utils import Container, base_image
    from .knowledge.l0_map import CodeMap
    from .knowledge.territory import load_territory, territory_summary
    from .knowledge.tools import Toolbox
    from .llm import LLM
    from .repo import base_repo
    from .schemas import GrowthPoint
    from .knowledge.demand import demand as demand_of
    from .stages import novelty
    from .stages.discover import discover_growth, offered_points
    from .stages.filters import filter_ideas, growth_checks, select_growth

    cfg = load()
    categories = categories or cfg["categories"]
    out = ROOT / "reports" / "discover_growth"
    out.mkdir(parents=True, exist_ok=True)
    llm = LLM(log_file=out / "llm.jsonl")
    ok, how = have_credentials(llm.backend)
    if not ok:
        print(f"discover needs a model: {how}")
        return 1
    points = [GrowthPoint.model_validate(p) for p in
              json.loads((ROOT / "cache" / "kb" / "growth_points.json").read_text())]
    scores = {p.id: p.score for p in points}
    territory = load_territory()
    repo = base_repo()
    code = CodeMap(repo.path)
    passing: dict[str, list] = {}
    demand_info: dict[str, dict] = {}
    demand_count: dict[str, int] = {}
    with Container(base_image()) as c:
        box = Toolbox(repo, code, c, cfg["repo"]["upstream_commit"])
        for category in categories:
            offered = offered_points(category, points, territory)
            ideas, info = discover_growth(category, llm, box, offered, territory_summary(territory))
            verdicts = filter_ideas(ideas.ideas, llm, repo, code, box.run_probe)
            by_id = {p.id: p for p in offered}
            docs = novelty.sections(repo.path)
            for v in verdicts:
                v.checks.update(growth_checks(v.idea, by_id, code, territory))
                i = v.idea
                feature = novelty.feature_text(i.title, i.summary, i.public_api)
                v.checks["not documented or a recipe (D2)"] = novelty.d2(feature, docs, llm).rejection
                d = demand_of(feature, llm)
                v.checks["not in flight upstream (E)"] = d.rejection
                demand_info[i.title] = {"summary": d.summary, "evidence": d.evidence,
                                        "verdicts": d.verdicts}
                demand_count[i.title] = len(d.evidence)
            passing[category] = [v.idea for v in verdicts if v.ok]
            (out / f"{category}.json").write_text(json.dumps({
                "run": info, "offered": [p.model_dump() for p in offered],
                "verdicts": [v.as_dict() | {"demand": demand_info[v.idea.title]} for v in verdicts]},
                indent=1))
            print(f"\n{category}: {len(offered)} growth points offered, {len(verdicts)} ideas, "
                  f"agent {info['steps']} turns ({info['stop']})", flush=True)
            for v in verdicts:
                print(f"  {'PASS' if v.ok else 'drop'}  {v.idea.title}  [{v.idea.heuristic} "
                      f"{v.idea.growth_point_id}] [{v.idea.primary_symbol}] "
                      f"[{demand_info[v.idea.title]['summary'][:80]}]")
                for name, problem in v.checks.items():
                    if problem:
                        print(f"        {name}: {problem.splitlines()[0][:160]}")
    chosen, note = select_growth(passing, scores, cfg["discovery"]["min_heuristics"], demand_count)
    build = ROOT / "build" / "discover_growth"
    build.mkdir(parents=True, exist_ok=True)
    (build / "selected.json").write_text(json.dumps(
        {c: i.model_dump() | {"demand_evidence": demand_info[i.title]["evidence"]}
         for c, i in chosen.items()}, indent=1))
    print(f"\nselected ({note}):")
    for category in categories:
        idea = chosen.get(category)
        print(f"  {category:18} " + (f"{idea.title}  [{idea.heuristic}] "
                                     f"[{demand_info[idea.title]['summary'][:60]}]" if idea else "-- none --"))
    (out / "summary.md").write_text(growth_summary(categories, chosen, note))
    t = llm.total
    print(f"LLM {t.calls} calls ({t.cached_calls} cached), {t.output} output tokens, "
          f"cost ${t.cost:.2f}{' (notional: subscription)' if llm.backend == 'claude_code' else ''}")
    return int(any(c not in chosen for c in categories))


def growth_summary(categories: list[str], chosen: dict, note: str) -> str:
    """Per category: offered points, ideas and gates, selection; free mode side by side."""
    import json

    free_dir, growth_dir = ROOT / "reports" / "discover", ROOT / "reports" / "discover_growth"
    free_sel = json.loads((free_dir / "selected.json").read_text()) if (free_dir / "selected.json").exists() else {}
    lines = ["# Discovery at growth points vs free discovery\n", f"Selection: {note}.\n",
             "| category | free mode: selected | growth mode: selected | heuristic | growth point |",
             "|---|---|---|---|---|"]
    for c in categories:
        g = chosen.get(c)
        f = free_sel.get(c, {})
        lines.append(f"| {c} | {f.get('title', '-')} | {g.title if g else '-'} | "
                     f"{g.heuristic if g else '-'} | {g.growth_point_id if g else '-'} |")
    for c in categories:
        data = json.loads((growth_dir / f"{c}.json").read_text())
        lines += [f"\n## {c}\n", "Growth points offered:\n"]
        lines += [f"- `{p['id']}` {p['heuristic']} `{p['primary_symbol']}`: {p['summary'][:120]}"
                  for p in data["offered"]]
        lines += ["\n| idea | growth point | heuristic | demand | result | failed gates |",
                  "|---|---|---|---|---|---|"]
        for v in data["verdicts"]:
            i = v["idea"]
            failed = "; ".join(f"{k}" for k, val in v["checks"].items() if val) or "-"
            dem = v.get("demand", {}).get("summary", "-")
            lines.append(f"| {i['title']} | `{i['growth_point_id']}` | {i['heuristic']} | {dem} | "
                         f"{'PASS' if v['ok'] else 'drop'} | {failed} |")
        if (free_dir / f"{c}.json").exists():
            free = json.loads((free_dir / f"{c}.json").read_text())
            lines += ["\nFree mode, same category:\n"]
            lines += [f"- {'PASS' if v['ok'] else 'drop'} {v['idea']['title']}" for v in free["verdicts"]]
    return "\n".join(lines) + "\n"


def cmd_novelty_recheck() -> int:
    """Part D on the submitted tasks (D1 + D2) and the growth-mode selection (D2). Report
    only: nothing in tasks/ or specs/ is changed."""
    import json

    import yaml

    from .config import load
    from .llm import LLM
    from .repo import base_repo
    from .stages import novelty

    out = ROOT / "reports" / "novelty"
    out.mkdir(parents=True, exist_ok=True)
    llm = LLM(log_file=out / "llm.jsonl")
    ok, how = have_credentials(llm.backend)
    if not ok:
        print(f"novelty-recheck needs a model for D2: {how}")
        return 1
    from .knowledge.territory import load_territory

    repo = base_repo()
    docs = novelty.sections(repo.path)
    upstream = load()["repo"]["upstream_commit"]
    recipes = [p for p in json.loads((ROOT / "cache" / "kb" / "growth_points.json").read_text())
               if p["heuristic"] == "recipe"]
    territory = load_territory()
    result, flagged = {"tasks": {}, "growth_ideas": {}}, 0
    lines = ["# Novelty recheck (Part D)\n",
             "| item | D1 rejections | D1 warnings | D2 | recipe overlap (warning) |",
             "|---|---|---|---|---|"]
    for task in sorted(p for p in (ROOT / "tasks").glob("task_*") if p.is_dir()):
        spec = yaml.safe_load((ROOT / "specs" / f"{task.name}.yaml").read_text())
        t = novelty.d1(repo, (task / "solution" / "feature.patch").read_text(), upstream)
        d = novelty.d2(novelty.feature_text(spec["title"], spec["summary"], spec["public_api"]), docs, llm)
        flagged += bool(t.rejections or d.rejection)
        touched = territory.get(task.name, {}).get("touched_symbols", [])
        recipe = novelty.recipe_overlap(touched, recipes)
        result["tasks"][task.name] = {"names": t.terms.names, "literals": t.terms.literals,
                                      "d1_rejections": t.rejections, "d1_warnings": t.warnings,
                                      "d2": d.rejection, "d2_verdicts": d.verdicts,
                                      "recipe_overlap": recipe}
        print(f"{task.name}: D1 {len(t.rejections)} rejection(s), {len(t.warnings)} warning(s); "
              f"D2 {'FLAGGED: ' + d.rejection[:200] if d.rejection else 'clear'}", flush=True)
        for x in t.rejections:
            print(f"    D1: {x[:200]}")
        for x in recipe:
            print(f"    recipe overlap (warning): {x[:200]}")
        lines.append(f"| {task.name} {spec['title']} | {'<br>'.join(t.rejections) or '-'} | "
                     f"{len(t.warnings)} | {d.rejection or 'clear'} | {'<br>'.join(recipe) or '-'} |")
    sel = ROOT / "build" / "discover_growth" / "selected.json"
    for category, i in (json.loads(sel.read_text()) if sel.exists() else {}).items():
        d = novelty.d2(novelty.feature_text(i["title"], i["summary"], i["public_api"]), docs, llm)
        result["growth_ideas"][category] = {"title": i["title"], "d2": d.rejection,
                                            "d2_verdicts": d.verdicts}
        print(f"growth idea {category}: {i['title']}: D2 "
              f"{'FLAGGED: ' + d.rejection[:200] if d.rejection else 'clear'}", flush=True)
        lines.append(f"| growth idea ({category}) {i['title']} | n/a (no patch yet) | - | "
                     f"{d.rejection or 'clear'} | n/a |")
    (out / "recheck.json").write_text(json.dumps(result, indent=1))
    (out / "recheck.md").write_text("\n".join(lines) + "\n")
    t = llm.total
    print(f"LLM {t.calls} calls ({t.cached_calls} cached), ${t.cost:.2f} notional")
    return int(bool(flagged))


def cmd_demand() -> int:
    """Part E: demand evidence for the submitted tasks (report only; offline snapshot)."""
    import json

    import yaml

    from .knowledge.demand import demand, snapshot
    from .llm import LLM
    from .stages.novelty import feature_text

    out = ROOT / "reports" / "demand"
    out.mkdir(parents=True, exist_ok=True)
    llm = LLM(log_file=out / "llm.jsonl")
    ok, how = have_credentials(llm.backend)
    if not ok:
        print(f"demand needs a model: {how}")
        return 1
    snap = snapshot()
    lines = [f"# Demand evidence (snapshot {snap['taken']}, {snap['counts']})\n",
             "| task | result | evidence (verified quotes) |", "|---|---|---|"]
    result = {}
    for spec_file in sorted((ROOT / "specs").glob("task_*.yaml")):
        spec = yaml.safe_load(spec_file.read_text())
        d = demand(feature_text(spec["title"], spec["summary"], spec["public_api"]), llm)
        result[spec_file.stem] = {"summary": d.summary, "evidence": d.evidence, "verdicts": d.verdicts}
        quotes = "<br>".join(f"#{e['number']} {e['title'][:50]}: \"{e['quote'][:90]}\"" for e in d.evidence)
        lines.append(f"| {spec_file.stem} {spec['title']} | {d.summary} | {quotes or '-'} |")
        print(f"{spec_file.stem}: {d.summary}", flush=True)
        for e in d.evidence:
            print(f"    #{e['number']} ({e['kind']}, {e['state']}) {e['title'][:70]}: {e['quote'][:100]!r}")
    (out / "tasks.json").write_text(json.dumps(result, indent=1))
    (out / "tasks.md").write_text("\n".join(lines) + "\n")
    t = llm.total
    print(f"LLM {t.calls} calls ({t.cached_calls} cached), ${t.cost:.2f} notional")
    return 0


def cmd_growth_run(mode: str, first_id: int, only: list[str] = ()) -> int:
    """Part G: build the growth-mode ideas as candidates in build/growth_run; then mutation
    testing and reports/growth_run/summary.md. Nothing is promoted."""
    import json
    from collections import Counter

    from .config import load
    from .graph import GROWTH_BUILD, GROWTH_REPORTS, run_growth
    from .quality.mutate import mutate_task

    rows = run_growth(mode, first_id, only)
    for r in rows:
        if r["status"] == "accepted" and (not only or r["task_id"] in only or "mutation" not in r):
            m = mutate_task(GROWTH_BUILD / "tasks" / r["task_id"])
            r["mutation"] = f"{len(m.killed)}/{len(m.killed) + len(m.survived)}"
            r["mutation_ok"] = m.rate >= load()["mutation"]["min_kill_rate"]
            print(f"{r['task_id']}: mutation killed {r['mutation']}")
    run = json.loads((GROWTH_REPORTS / "run.json").read_text())
    run["rows"] = rows
    (GROWTH_REPORTS / "run.json").write_text(json.dumps(run, indent=1))
    accepted = [r for r in rows if r["status"] == "accepted"]
    reasons = Counter(r["reason"].split(":")[1].strip().split("\n")[0][:60] if ":" in r["reason"] else r["reason"]
                      for r in rows if r["status"] != "accepted")
    lines = ["# Construction from growth-point ideas (Part G)\n",
             f"Yield: {len(accepted)}/{len(rows)} accepted. Candidates live in build/growth_run; "
             "nothing in tasks/ or specs/ was changed.\n",
             "| candidate | category | title | heuristic | growth point | demand | status | nop | oracle "
             "| rounds | arbiter | F2P | lines | mutation | cost | s |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['task_id']} | {r['category']} | {r['title']} | {r['heuristic']} | "
                     f"`{r['growth_point']}` | {', '.join('#%d' % d for d in r['demand']) or 'none'} | "
                     f"{r['status']} | {r['nop']} | {r['oracle']} | {r['rounds']} | {r['arbiter']} | "
                     f"{r['f2p']} | {r['lines']} | {r.get('mutation', '-')} | ${r['cost']:.2f} | {r['seconds']} |")
    if reasons:
        lines += ["\n## Rejection reasons\n"] + [f"- {k}: {v}" for k, v in reasons.most_common()]
        lines += ["\n## Rejections in detail\n"] + [
            f"- {r['task_id']} {r['title']}: {r['reason'].splitlines()[0][:400]}" for r in rows if r["reason"]]
    lines.append(f"\nLLM: {run['llm']['calls']} calls ({run['llm']['cached']} cached), "
                 f"${run['llm']['cost']:.2f} notional")
    (GROWTH_REPORTS / "summary.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0


def cmd_mutate(only: list[str]) -> int:
    from .config import load
    from .quality.mutate import mutate_task

    failed = False
    for task in sorted(p for p in (ROOT / "tasks").glob("task_*") if p.is_dir()):
        if only and task.name not in only:
            continue
        r = mutate_task(task)
        failed |= r.rate < load()["mutation"]["min_kill_rate"]
        print(f"{task.name}: killed {len(r.killed)}/{len(r.killed) + len(r.survived)} ({r.rate:.0%})")
        for m in r.survived:
            print(f"  survived {m.file}:{m.line} {m.kind}: {m.before!r} -> {m.after!r}")
    return int(failed)


def cmd_quality(only: list[str]) -> int:
    """Instruction coverage (judge + verbatim quotes) and pairwise diversity of tasks."""
    import json

    import yaml

    from .llm import LLM
    from .quality import diversity
    from .quality.backtranslate import task_coverage
    from .repo import base_repo

    out = ROOT / "reports" / "quality"
    out.mkdir(parents=True, exist_ok=True)
    llm = LLM(log_file=out / "llm.jsonl")
    tasks = sorted(p for p in (ROOT / "tasks").glob("task_*") if p.is_dir())
    specs = {t.name: yaml.safe_load((ROOT / "specs" / f"{t.name}.yaml").read_text()) for t in tasks}
    result, failed = {"coverage": {}, "diversity": []}, False
    for t in tasks:
        if only and t.name not in only:
            continue
        r = task_coverage(t, specs[t.name], llm)
        failed |= r.rate < 1.0
        result["coverage"][t.name] = {"rate": r.rate, "missing": r.missing, "bad_quotes": r.bad_quotes}
        print(f"{t.name}: instruction covers {len(r.covered)}/{len(r.covered) + len(r.missing)} behaviours"
              + (f"; missing {r.missing}" if r.missing else ""))
    from .config import load
    from .knowledge.territory import patch_territory

    repo = base_repo()
    territory = {t.name: patch_territory(repo, (t / "solution/feature.patch").read_text()) for t in tasks}
    described = {t.name: diversity.describe(t, specs[t.name], repo) for t in tasks}
    # Hard rules (CLAUDE.md section 4): distinct category and primary function.
    # Structural overlap (files, touched functions, class bodies) is a reported warning (Part F).
    print("\nStructural (warnings unless category or primary function is shared):")
    for p in diversity.compare(described):
        ta, tb = territory[p.a], territory[p.b]
        same_primary = ta["primary_symbol"] == tb["primary_symbol"]
        bodies = sorted(set(ta["class_bodies"]) & set(tb["class_bodies"]))
        row = {"a": p.a, "b": p.b, "same_category": p.same_category, "same_primary": same_primary,
               "shared_files": p.shared_files, "shared_symbols": p.shared_symbols,
               "shared_class_bodies": bodies, "text_similarity": p.text_similarity}
        result["diversity"].append(row)
        failed |= p.same_category or same_primary
        print(f"  {p.a} vs {p.b}: category {'SAME' if p.same_category else 'differs'}, primary "
              f"{'SAME' if same_primary else 'differs'}; warnings: symbols {p.shared_symbols or 'none'}, "
              f"class bodies {bodies or 'none'}, files {p.shared_files or 'none'}")
    # Official variation criterion (Part F).
    names = [t.name for t in tasks]
    ax = {n: diversity.axes(specs[n], set(territory[n]["touched_symbols"]), llm) for n in names}
    instructions = {t.name: (t / "instruction.md").read_text() for t in tasks}
    rows = diversity.variation(ax, instructions, load()["variation"])
    result["axes"], result["variation"] = ax, rows
    print("\nVariation (official: behaviour, rules, interactions):")
    for n in names:
        print(f"  {n}: {ax[n]['behaviour']}\n      rules {len(ax[n]['rules'])}, interactions "
              f"{ax[n]['interactions'] or 'none'}")
    for r in rows:
        failed |= not r["ok"]
        print(f"  {r['a']} vs {r['b']}: behaviour {r['behaviour']}, rules {r['rules']}, "
              f"interactions {r['interactions']}, instruction {r['instruction_overlap']} -> "
              f"{'ok' if r['ok'] else 'FAIL: ' + '; '.join(r['problems'])}")
    (out / "quality.json").write_text(json.dumps(result, indent=1))
    (out / "variation.md").write_text(variation_report(names, specs, ax, rows, territory))
    return int(failed)


def variation_report(names, specs, ax, rows, territory) -> str:
    import json

    sel = ROOT / "cache" / "run" / "selected.json"
    selected = json.loads(sel.read_text()) if sel.exists() else {}
    lines = ["# Variation on behaviour, rules and interactions\n",
             "| task | behaviour | rules | interactions (verified against the patch) | heuristic | growth point |",
             "|---|---|---|---|---|---|"]
    for n in names:
        idea = selected.get(specs[n]["category"], {})
        lines.append(f"| {n} | {ax[n]['behaviour']} | {'<br>'.join(ax[n]['rules'])} | "
                     f"{'<br>'.join(ax[n]['interactions']) or '-'} | "
                     f"{idea.get('heuristic', 'free mode')} | {idea.get('growth_point_id', '-')} |")
    lines += ["\n| pair | behaviour | rules | interactions | instruction overlap | verdict |",
              "|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['a']} / {r['b']} | {r['behaviour']} | {r['rules']} | {r['interactions']} | "
                     f"{r['instruction_overlap']} | {'ok' if r['ok'] else '; '.join(r['problems'])} |")
    lines += ["\nStructural warnings (not the official criterion):\n"]
    a = sorted(territory)
    for i, x in enumerate(a):
        for y in a[i + 1:]:
            s = sorted(set(territory[x]["touched_symbols"]) & set(territory[y]["touched_symbols"]))
            f = sorted(set(territory[x]["files"]) & set(territory[y]["files"]) - {"src/click/__init__.py"})
            if s or f:
                lines.append(f"- {x} / {y}: shared files {f or '-'}, shared symbols {s or '-'}")
    return "\n".join(lines) + "\n"


def cmd_solvability(only: list[str]) -> int:
    """A different model solves each task from instruction.md alone; graded like Harbor."""
    import json

    from .knowledge.l0_map import CodeMap
    from .llm import LLM
    from .quality.solvability import check_models, solve
    from .repo import base_repo

    if problem := check_models():
        print(f"solvability: {problem}")
        return 1
    out = ROOT / "reports" / "quality"
    out.mkdir(parents=True, exist_ok=True)
    llm = LLM(log_file=out / "solvability_llm.jsonl")
    ok, how = have_credentials(llm.backend)
    if not ok:
        print(f"solvability needs a model: {how}")
        return 1
    repo = base_repo()
    code = CodeMap(repo.path)
    results = {}
    for task in sorted(p for p in (ROOT / "tasks").glob("task_*") if p.is_dir()):
        if only and task.name not in only:
            continue
        r = solve(task, llm, repo, code)
        results[task.name] = vars(r)
        print(f"{task.name}: {r.model} reward {r.reward:.2f} ({r.f2p_passed}/{r.f2p_total} feature "
              f"tests, {len(r.p2p_failed)} regressions, {r.lines_added} lines, {r.steps} turns, "
              f"{r.stop})", flush=True)
        file = out / "solvability.json"
        old = json.loads(file.read_text()) if file.exists() else {}
        file.write_text(json.dumps({**old, **results}, indent=1))
    return 0


def cmd_growth_points() -> int:
    """Part A: mechanical growth points of click at the base commit (no model)."""
    import json
    from collections import Counter

    from .knowledge import growth_points as gp
    from .repo import base_repo

    repo = base_repo()
    features = gp.load_features(ROOT / "cache" / "kb" / "l3_features.json")
    points = gp.extract(repo.path, "click", features)
    out = ROOT / "cache" / "kb" / "growth_points.json"
    out.write_text(json.dumps([p.model_dump() for p in points], indent=1))
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "growth_points.md").write_text(gp.render(points))
    for h, n in sorted(Counter(p.heuristic for p in points).items()):
        print(f"{h:18} {n}")
    print(f"{len(points)} growth points -> cache/kb/growth_points.json, reports/growth_points.md")
    return 0


def cmd_territory() -> int:
    """Part B: what the accepted tasks already change (cache/run/territory.json)."""
    from .knowledge import territory as tr
    from .repo import base_repo

    data = tr.build(base_repo())
    print(tr.territory_summary(data))
    found = tr.pairwise_overlaps(data)
    print("\noverlaps between accepted tasks:" + "".join(f"\n  {o}" for o in found) if found
          else "\nno overlaps between accepted tasks")
    print(f"saved {tr.TERRITORY.relative_to(ROOT)}")
    return 0


def cmd_run(mode: str, only: list[str]) -> int:
    from .graph import run
    from .llm import LLM

    if mode == "live":
        ok, how = have_credentials(LLM().backend)
        if not ok:
            print(f"run needs a model: {how}")
            return 1
        print(f"LLM: {how}", flush=True)
    records = run(mode, only)
    accepted = sum(r.status == "accepted" for r in records)
    print(f"{accepted}/{len(records)} tasks accepted")
    return int(accepted < len(records))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="factory")
    sub = parser.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate")
    v.add_argument("tasks", nargs="*", help="task names; default all")
    sub.add_parser("growth-points")
    sub.add_parser("territory")
    sub.add_parser("novelty-recheck")
    sub.add_parser("demand")
    bt = sub.add_parser("backtest")
    bt.add_argument("--tag", default=None)
    bt.add_argument("--replay", action="store_true")
    gr = sub.add_parser("growth-run")
    gr.add_argument("--replay", action="store_true")
    gr.add_argument("--first-id", type=int, default=6)
    gr.add_argument("only", nargs="*", help="candidate ids to (re)build; others are read from reports")
    sv = sub.add_parser("solvability")
    sv.add_argument("tasks", nargs="*")
    q = sub.add_parser("quality")
    q.add_argument("tasks", nargs="*")
    m = sub.add_parser("mutate")
    m.add_argument("tasks", nargs="*")
    d = sub.add_parser("discover")
    d.add_argument("categories", nargs="*", help="default: all five")
    d.add_argument("--growth", action="store_true",
                   help="discover at growth points (Part C) into build/ and reports/discover_growth")
    k = sub.add_parser("kb")
    k.add_argument("--no-llm", action="store_true")
    sub.add_parser("lint-tasks")
    for name in ("run", "replay"):
        r = sub.add_parser(name)
        r.add_argument("tasks", nargs="*", help="task ids or categories; default all five")
    args = parser.parse_args(argv)
    if args.cmd == "validate":
        return cmd_validate([Path(t).name for t in args.tasks])
    if args.cmd == "backtest":
        from .backtest import run as run_backtest
        from .config import load

        return run_backtest(args.tag or load()["backtest"]["tag"], "replay" if args.replay else "live")
    if args.cmd == "growth-run":
        return cmd_growth_run("replay" if args.replay else "live", args.first_id, args.only)
    if args.cmd == "demand":
        return cmd_demand()
    if args.cmd == "novelty-recheck":
        return cmd_novelty_recheck()
    if args.cmd == "territory":
        return cmd_territory()
    if args.cmd == "growth-points":
        return cmd_growth_points()
    if args.cmd == "solvability":
        return cmd_solvability([Path(t).name for t in args.tasks])
    if args.cmd == "quality":
        return cmd_quality([Path(t).name for t in args.tasks])
    if args.cmd == "mutate":
        return cmd_mutate([Path(t).name for t in args.tasks])
    if args.cmd == "discover":
        if args.growth:
            return cmd_discover_growth(args.categories)
        return cmd_discover(args.categories)
    if args.cmd == "kb":
        return cmd_kb(args.no_llm)
    if args.cmd == "lint-tasks":
        return cmd_lint()
    if args.cmd in ("run", "replay"):
        return cmd_run("live" if args.cmd == "run" else "replay", args.tasks)
    print(f"{args.cmd}: unknown command", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
