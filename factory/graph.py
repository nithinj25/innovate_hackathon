"""LangGraph flow per task: spec -> tests -> implement (-> arbiter -> tests -> implement)
-> split -> instruct -> package -> validate. Gates are code; a failed gate ends the task
as rejected with the reason. Only accepted tasks are copied into tasks/ and specs/.
"""
import json
import shutil
import time
from pathlib import Path
from typing import Any, TypedDict

import yaml
from langgraph.graph import END, StateGraph

from .config import ROOT, load
from .docker_utils import Container, base_image
from .knowledge.l0_map import CodeMap
from .knowledge.tools import Toolbox
from .llm import LLM
from .repo import Repo, added_lines
from .schemas import Idea, TaskRecord
from .stages import implement as impl_stage
from .stages.instruct import write_instruction
from .stages.package import TaskParts, test_file_name, write_task
from .stages.precheck import compute_pass_to_pass, compute_split, precheck
from .stages.spec import write_spec
from .stages.tests import write_tests

BUILD = ROOT / "build"
RUN_CACHE = ROOT / "cache" / "run"
REPORTS = ROOT / "reports" / "run"


class Rejected(Exception):
    pass


class State(TypedDict, total=False):
    task_id: str
    idea: Idea
    spec: dict
    tests: str
    test_feedback: str
    impl: Any
    arbiter_calls: int
    verdict: dict
    fail_to_pass: list[str]
    pass_to_pass: list[str]
    instruction: str
    task_dir: str
    nop: float | None
    oracle: float | None
    log: list[str]


class Factory:
    """Shared resources for one run: the model, the checkout, a probe container."""

    def __init__(self, llm: LLM, repo: Repo, code: CodeMap, probe: Toolbox, base_passing: list[str],
                 hardened: bool = False, build: Path = BUILD):
        """*hardened*: run the Part D novelty gates after implementation (growth-mode
        candidates). Off for the free-mode run, whose replay must stay identical."""
        self.llm, self.repo, self.code, self.probe = llm, repo, code, probe
        self.hardened = hardened
        self.build = build
        self.base_passing = base_passing
        self.image = base_image()

    # ---- nodes -------------------------------------------------------------------

    def spec(self, s: State) -> State:
        spec = write_spec(s["idea"], s["task_id"], self.llm, self.code, self.probe.run_probe)
        return {"spec": spec, "log": s["log"] + [f"spec: {len(spec['behaviours'])} behaviours"]}

    def tests(self, s: State) -> State:
        source = write_tests(s["spec"], self.llm, self.repo, s.get("test_feedback", ""))
        return {"tests": source, "log": s["log"] + [f"tests: {source.count('def test')} functions"]}

    def implement(self, s: State) -> State:
        r = impl_stage.implement(s["spec"], s["tests"], self.llm, self.repo, self.code,
                                 self.image, self.base_passing, test_file_name(s["spec"]))
        line = f"implement: {'ok' if r.ok else 'FAILED'} after {r.rounds} round(s)"
        return {"impl": r, "log": s["log"] + [line]}

    def arbiter(self, s: State) -> State:
        v = impl_stage.arbitrate(s["spec"], s["tests"], s["impl"], self.llm)
        feedback = f"An arbiter found these tests unfair to the spec: {v.reason}"
        return {"verdict": v.model_dump(), "arbiter_calls": s.get("arbiter_calls", 0) + 1,
                "test_feedback": feedback,
                "log": s["log"] + [f"arbiter: fault={v.fault}: {v.reason[:200]}"]}

    def split(self, s: State) -> State:
        work = self.build / "work" / s["task_id"]
        work.mkdir(parents=True, exist_ok=True)
        patch, test = work / "feature.patch", work / test_file_name(s["spec"])
        patch.write_text(s["impl"].patch)
        test.write_text(s["tests"])
        result = compute_split(self.image, patch, test)
        if result.rejected:
            raise Rejected("split rule rejects tests:\n" + "\n".join(result.rejected))
        if not result.fail_to_pass:
            raise Rejected("no test fails before and passes after")
        return {"fail_to_pass": result.fail_to_pass,
                "pass_to_pass": sorted(self.base_passing + result.pass_to_pass),
                "log": s["log"] + [f"split: {len(result.fail_to_pass)} F2P, "
                                   f"{len(result.pass_to_pass)} new P2P"]}

    def instruct(self, s: State) -> State:
        text = write_instruction(s["spec"], s["impl"].patch, self.llm)
        return {"instruction": text, "log": s["log"] + [f"instruct: {len(text)} chars"]}

    def package(self, s: State) -> State:
        dest = self.build / "tasks" / s["task_id"]
        write_task(TaskParts(s["spec"], s["impl"].patch, s["tests"], s["instruction"],
                             s["fail_to_pass"], s["pass_to_pass"]), dest)
        (self.build / "specs").mkdir(parents=True, exist_ok=True)
        (self.build / "specs" / f"{s['task_id']}.yaml").write_text(
            yaml.safe_dump(s["spec"], sort_keys=False, width=100))
        return {"task_dir": str(dest), "log": s["log"] + ["package: written"]}

    def validate(self, s: State) -> State:
        from .lint.task_lint import lint_task
        from .stages.harbor_gate import harbor_gate

        task_dir = Path(s["task_dir"])
        if self.hardened:
            from .stages import novelty

            spec = s["spec"]
            terms = novelty.d1(self.repo, s["impl"].patch, load()["repo"]["upstream_commit"])
            if terms.rejections:
                raise Rejected("novelty D1:\n" + "\n".join(terms.rejections))
            docs = novelty.d2(novelty.feature_text(spec["title"], spec["summary"], spec["public_api"]),
                              novelty.sections(self.repo.path), self.llm)
            if docs.rejection:
                raise Rejected(f"novelty D2: {docs.rejection}")
            from .knowledge.demand import demand

            d = demand(novelty.feature_text(spec["title"], spec["summary"], spec["public_api"]), self.llm)
            if d.rejection:
                raise Rejected(f"demand: {d.rejection}")
        if errors := lint_task(task_dir, s["spec"]):
            raise Rejected("submission lint:\n" + "\n".join(errors))
        pre = precheck(task_dir)
        if not pre.ok:
            raise Rejected("precheck:\n" + pre.feedback())
        gates = {g.agent: g for g in harbor_gate(task_dir)}
        bad = [f"{g.agent}: reward {g.reward} {g.error}" for g in gates.values() if not g.ok]
        if bad:
            raise Rejected("harbor:\n" + "\n".join(bad))
        return {"nop": gates["nop"].reward, "oracle": gates["oracle"].reward,
                "log": s["log"] + ["validate: lint ok, precheck ok, nop 0.0, oracle 1.0"]}

    # ---- edges -------------------------------------------------------------------

    def after_implement(self, s: State) -> str:
        if s["impl"].ok:
            return "split"
        if s.get("arbiter_calls", 0) < load()["limits"]["arbiter_calls"]:
            return "arbiter"
        raise Rejected("implementation failed and the arbiter budget is spent:\n"
                       + s["impl"].feedback[-3000:])

    @staticmethod
    def after_arbiter(s: State) -> str:
        if s["verdict"]["fault"] == "test":
            return "tests"
        raise Rejected(f"arbiter: fault={s['verdict']['fault']}: {s['verdict']['reason']}")

    def graph(self):
        g = StateGraph(State)
        for name in ("spec", "tests", "implement", "arbiter", "split", "instruct",
                     "package", "validate"):
            g.add_node(name, getattr(self, name))
        g.set_entry_point("spec")
        g.add_edge("spec", "tests")
        g.add_edge("tests", "implement")
        g.add_conditional_edges("implement", self.after_implement, ["split", "arbiter"])
        g.add_conditional_edges("arbiter", self.after_arbiter, ["tests"])
        g.add_edge("split", "instruct")
        g.add_edge("instruct", "package")
        g.add_edge("package", "validate")
        g.add_edge("validate", END)
        return g.compile()


def base_passing_tests() -> list[str]:
    """Existing tests that pass twice on base, in the task image; cached per commit."""
    cfg = load()
    file = RUN_CACHE / f"p2p_base_{cfg['repo']['base_commit'][:12]}.json"
    if file.exists():
        return json.loads(file.read_text())
    tests = compute_pass_to_pass(base_image())
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(tests, indent=1))
    return tests


def selected_ideas(mode: str) -> dict[str, Idea]:
    """The discovery selection; copied into the cache so a replay uses the same one."""
    cached = RUN_CACHE / "selected.json"
    source = ROOT / "reports" / "discover" / "selected.json"
    if mode == "live" and source.exists():
        RUN_CACHE.mkdir(parents=True, exist_ok=True)
        shutil.copy(source, cached)
    if not cached.exists():
        raise FileNotFoundError("no discovery selection: run `make discover` first")
    return {c: Idea.model_validate(i) for c, i in json.loads(cached.read_text()).items()}


def promote(task_id: str) -> None:
    dest = ROOT / "tasks" / task_id
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(BUILD / "tasks" / task_id, dest)
    shutil.copy(BUILD / "specs" / f"{task_id}.yaml", ROOT / "specs" / f"{task_id}.yaml")


def run(mode: str, only: list[str]) -> list[TaskRecord]:
    from .repo import base_repo

    cfg = load()
    REPORTS.mkdir(parents=True, exist_ok=True)
    llm = LLM(mode=mode, log_file=REPORTS / "llm.jsonl")
    ideas = selected_ideas(mode)
    repo = base_repo()
    code = CodeMap(repo.path)
    base_passing = base_passing_tests()
    records = []
    with Container(base_image()) as c:
        probe = Toolbox(repo, code, c, cfg["repo"]["upstream_commit"])
        factory = Factory(llm, repo, code, probe, base_passing)
        flow = factory.graph()
        for n, category in enumerate(cfg["categories"], start=1):
            task_id = f"task_{n:02d}"
            if only and task_id not in only and category not in only:
                continue
            idea = ideas.get(category)
            if idea is None:
                records.append(TaskRecord(task_id=task_id, category=category, title="-",
                                          status="rejected", reason="no idea selected"))
                continue
            print(f"\n== {task_id} {category}: {idea.title}", flush=True)
            before = llm.total.billed_tokens, llm.total.cost
            start = time.monotonic()
            state: State = {"task_id": task_id, "idea": idea, "log": []}
            record = TaskRecord(task_id=task_id, category=category, title=idea.title,
                                status="rejected")
            final: State = state
            try:
                for final in flow.stream(state, {"recursion_limit": 30}, stream_mode="values"):
                    pass
                promote(task_id)
                # Later tasks in this run must see what this one occupies (Part B).
                from .knowledge.territory import build as build_territory
                build_territory(repo)
                patch = final["impl"].patch
                record.status, record.nop, record.oracle = "accepted", final["nop"], final["oracle"]
                record.attempts = final["impl"].rounds
                record.retries = final.get("arbiter_calls", 0)
                record.lines_added = len([x for x in added_lines(patch) if x.strip()])
                record.files = sorted({line[6:] for line in patch.splitlines()
                                       if line.startswith("+++ b/")})
                log = final["log"]
            except Exception as e:  # Any failure rejects this task; the run goes on.
                record.reason = f"{type(e).__name__}: {e}"[:4000]
                log = final.get("log", [])
                if impl := final.get("impl"):
                    log = log + [f"  round {h['round']}: {h['problems']}" for h in impl.history]
            finally:
                repo.reset()
            record.tokens = llm.total.billed_tokens - before[0]
            record.cost = round(llm.total.cost - before[1], 4)
            record.seconds = round(time.monotonic() - start, 1)
            for line in log:
                print(f"  {line}")
            print(f"  -> {record.status}{': ' + record.reason[:600] if record.reason else ''}",
                  flush=True)
            (REPORTS / f"{task_id}.json").write_text(record.model_dump_json(indent=1))
            records.append(record)
    write_summary(records, llm)
    return records


def write_summary(records: list[TaskRecord], llm: LLM) -> None:
    rows = ["| task | category | title | status | lines | nop | oracle | tokens | cost | s |",
            "|---|---|---|---|---|---|---|---|---|---|"]
    for r in records:
        rows.append(f"| {r.task_id} | {r.category} | {r.title} | {r.status} | {r.lines_added} "
                    f"| {r.nop} | {r.oracle} | {r.tokens} | ${r.cost:.2f} | {r.seconds} |")
    rejected = [f"- {r.task_id}: {r.reason.splitlines()[0][:300]}" for r in records
                if r.status == "rejected"]
    t = llm.total
    text = ("# Factory run\n\n" + "\n".join(rows)
            + ("\n\n## Rejected\n\n" + "\n".join(rejected) if rejected else "")
            + f"\n\nLLM: {t.calls} calls ({t.cached_calls} cached), {t.output} output tokens, "
              f"${t.cost:.2f}{' notional (subscription)' if llm.backend == 'claude_code' else ''}\n")
    (REPORTS / "summary.md").write_text(text)
    print("\n" + text)



# ---- Part G: construction from growth-point ideas, into build/growth_run only ---------------

GROWTH_BUILD = BUILD / "growth_run"
GROWTH_REPORTS = ROOT / "reports" / "growth_run"


def run_growth(mode: str, first_id: int, only: list[str] = ()) -> list[dict]:
    """Build the growth-mode selection (build/discover_growth/selected.json) as candidate
    tasks task_NN (NN from *first_id*) in build/growth_run. Nothing is promoted: tasks/,
    specs/ and cache/run/selected.json are not touched."""
    from .repo import base_repo
    from .schemas import GrowthIdea

    cfg = load()
    GROWTH_REPORTS.mkdir(parents=True, exist_ok=True)
    llm = LLM(mode=mode, log_file=GROWTH_REPORTS / "llm.jsonl")
    selected = json.loads((BUILD / "discover_growth" / "selected.json").read_text())
    repo = base_repo()
    code = CodeMap(repo.path)
    base_passing = base_passing_tests()
    rows = []
    with Container(base_image()) as c:
        probe = Toolbox(repo, code, c, cfg["repo"]["upstream_commit"])
        factory = Factory(llm, repo, code, probe, base_passing, hardened=True, build=GROWTH_BUILD)
        flow = factory.graph()
        n = first_id
        for category in cfg["categories"]:
            if category not in selected:
                continue
            raw = dict(selected[category])
            demand_evidence = raw.pop("demand_evidence", [])
            idea = GrowthIdea.model_validate(raw)
            task_id = f"task_{n:02d}"
            n += 1
            if only and task_id not in only:
                saved = GROWTH_REPORTS / f"{task_id}.json"
                if saved.exists():
                    rows.append(json.loads(saved.read_text()))
                continue
            print(f"\n== {task_id} {category}: {idea.title} [{idea.heuristic}]", flush=True)
            before = llm.total.billed_tokens, llm.total.cost
            start = time.monotonic()
            row = {"task_id": task_id, "category": category, "title": idea.title,
                   "heuristic": idea.heuristic, "growth_point": idea.growth_point_id,
                   "demand": [e["number"] for e in demand_evidence], "status": "rejected",
                   "reason": "", "nop": None, "oracle": None, "rounds": None, "arbiter": 0,
                   "f2p": 0, "lines": 0}
            final: State = {"task_id": task_id, "idea": idea, "log": []}
            try:
                for final in flow.stream(final, {"recursion_limit": 30}, stream_mode="values"):
                    pass
                row.update(status="accepted", nop=final["nop"], oracle=final["oracle"],
                           f2p=len(final["fail_to_pass"]),
                           lines=len([x for x in added_lines(final["impl"].patch) if x.strip()]))
            except Exception as e:  # Any failure rejects this candidate; the run goes on.
                row["reason"] = f"{type(e).__name__}: {e}"[:4000]
            finally:
                repo.reset()
            if impl := final.get("impl"):
                row["rounds"] = impl.rounds
            row["arbiter"] = final.get("arbiter_calls", 0)
            row["log"] = final.get("log", [])
            row["tokens"] = llm.total.billed_tokens - before[0]
            row["cost"] = round(llm.total.cost - before[1], 4)
            row["seconds"] = round(time.monotonic() - start, 1)
            for line in row["log"]:
                print(f"  {line}")
            print(f"  -> {row['status']}{': ' + row['reason'][:600] if row['reason'] else ''}", flush=True)
            (GROWTH_REPORTS / f"{task_id}.json").write_text(json.dumps(row, indent=1))
            rows.append(row)
    t = llm.total
    (GROWTH_REPORTS / "run.json").write_text(json.dumps(
        {"rows": rows, "llm": {"calls": t.calls, "cached": t.cached_calls, "cost": t.cost}}, indent=1))
    return rows
