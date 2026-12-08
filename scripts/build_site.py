"""Build site/index.html: an animated replay of the recorded factory run.
Every number comes from reports/, specs/ and tasks/ (no hand-typed results). No network."""
import json, pathlib, re, yaml
R = pathlib.Path(__file__).resolve().parents[1]; REP = R / "reports"
rd = lambda p: (R / p).read_text() if (R / p).exists() else ""
logs = "\n".join(p.read_text() for p in REP.glob("*.log"))
quality = json.loads(rd("reports/quality/quality.json") or "{}")
solv = json.loads(rd("reports/quality/solvability.json") or "{}")
selected = json.loads(rd("reports/discover/selected.json") or "{}")
tasks = []
for t in sorted((R / "tasks").glob("task_*")):
    tid = t.name; spec = yaml.safe_load(rd(f"specs/{tid}.yaml"))
    run = json.loads(rd(f"reports/run/{tid}.json") or "{}")
    cat = spec["category"]; disc = json.loads(rd(f"reports/discover/{cat}.json") or '{"verdicts":[],"run":{}}')
    blk = re.search(rf"== {tid} .*?-> \w+", logs, re.S); blk = blk.group(0) if blk else ""
    g = lambda pat, d="?": (re.search(pat, blk) or [None, d])[1]
    mut = re.findall(rf"{tid}: killed (\d+)/(\d+)", logs)
    cov = re.findall(rf"{tid}: instruction covers (\d+/\d+)", logs)
    pre = [l.split(None, 2)[2] for l in rd("reports/final_validate.log").splitlines() if l.startswith(tid + " ") and " ok " in l and not re.match(r"[\d.]+", l.split(None, 2)[2])]
    pre = list(dict.fromkeys(pre))
    tf = next(iter(sorted((t / "tests").glob("test_task*.py"))), None)
    s = solv.get(tid, {})
    tasks.append(dict(
        id=tid, slug=spec["slug"], title=spec["title"], category=cat, summary=spec["summary"],
        commit=re.search(r'[0-9a-f]{40}', rd(f"tasks/{tid}/task.toml")).group(0),
        ideas=[dict(title=v["idea"]["title"], ok=v["ok"], checks=list(v.get("checks", {}))) for v in disc["verdicts"]],
        disc_steps=disc.get("run", {}).get("steps"), chosen=selected.get(cat, {}).get("title", spec["title"]),
        behaviours={k: str(v) for k, v in spec["behaviours"].items()},
        messages=len(spec.get("exact_messages") or []), in_scope=len(spec.get("in_scope") or []),
        out_scope=len(spec.get("out_of_scope") or []), symbols=spec.get("grounding_symbols") or [],
        tests=g(r"tests: (\d+)"), rounds=g(r"after (\d+) round"), f2p=len(json.loads(rd(f"tasks/{tid}/tests/fail_to_pass.json"))),
        p2p=len(json.loads(rd(f"tasks/{tid}/tests/pass_to_pass.json"))), new_p2p=g(r"(\d+) new P2P"),
        files=run.get("files", []), lines=run.get("lines_added"), secs=run.get("seconds"),
        chars=g(r"instruct: (\d+)"), coverage=cov[-1] if cov else "?", prechecks=pre,
        nop=run.get("nop"), oracle=run.get("oracle"),
        mutation=f"{mut[-1][0]}/{mut[-1][1]}" if mut else "?",
        solv=dict(model=s.get("model"), reward=s.get("reward"), passed=s.get("f2p_passed"), total=s.get("f2p_total"), steps=s.get("steps")),
        instruction=rd(f"tasks/{tid}/instruction.md"), patch=rd(f"tasks/{tid}/solution/feature.patch"),
        testcode=tf.read_text() if tf else ""))
div = [d for d in quality.get("diversity", [])]
rejected = []
for f in sorted((REP / "discover").glob("*.json")):
    if f.name == "selected.json": continue
    for v in json.loads(f.read_text())["verdicts"]:
        if not v["ok"]:
            rejected.append(dict(title=v["idea"]["title"], category=f.stem,
                reasons={k: x.splitlines()[0][:220] for k, x in v["checks"].items() if x}))
survived = re.findall(r"survived (.+)", logs)
data = json.dumps(dict(tasks=tasks, diversity=div, rejected=rejected, survived=survived)).replace("</", "<\\/")
tpl = (R / "scripts/site_template.html").read_text()
out = R / "site"; out.mkdir(exist_ok=True)
(out / "index.html").write_text(tpl.replace("/*DATA*/null", data))
print("ok", len(tasks), "tasks")
