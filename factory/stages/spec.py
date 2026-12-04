"""Spec writer: one approved idea -> a schema-validated Spec.

The model writes behaviours, messages and scope. Code checks ids, symbols and slug, and
code (never the model) fills `observed_facts`, from the idea's probe-backed facts and a
fresh probe run at the base commit.
"""
import re

from ..config import ROOT, load
from ..knowledge.l0_map import CodeMap
from ..llm import LLM
from ..schemas import Idea, Spec
from .filters import probe_failure

PROMPT = ROOT / "factory" / "prompts" / "spec.md"
SLUG = re.compile(r"^[a-z][a-z0-9_]{2,29}$")
FIELD = re.compile(r"\{(\w*)[^{}]*\}")


def system_prompt() -> str:
    cfg = load()
    return PROMPT.read_text().format(
        min_behaviours=cfg["behaviours"]["min"], max_behaviours=cfg["behaviours"]["max"],
        min_lines=cfg["feature_lines"]["min"], max_lines=cfg["feature_lines"]["max"],
    )


def check_spec(spec: Spec, idea: Idea, code: CodeMap) -> list[str]:
    cfg = load()["behaviours"]
    errors = []
    ids = [b.id for b in spec.behaviours]
    if ids != [f"B{i}" for i in range(1, len(ids) + 1)]:
        errors.append(f"behaviour ids must be B1..Bn in order, got {ids}")
    if not cfg["min"] <= len(ids) <= cfg["max"]:
        errors.append(f"{len(ids)} behaviours; need {cfg['min']} to {cfg['max']}")
    if spec.category != idea.category:
        errors.append(f"category must be {idea.category}")
    if not SLUG.match(spec.slug):
        errors.append(f"slug {spec.slug!r} must match {SLUG.pattern}")
    missing = [s for s in spec.grounding_symbols if not code.symbol_exists(s)]
    if missing:
        errors.append(f"grounding symbols not at the base commit: {missing}")
    for m in spec.exact_messages:
        if any(name.isdigit() or name == "" for name in FIELD.findall(m)):
            errors.append(f"use named fields in exact message templates: {m!r}")
    for m in spec.existing_messages:
        if not _in_source(m, code):
            errors.append(f"existing message not found verbatim in src/click: {m!r}")
    if not spec.public_api:
        errors.append("public_api is empty")
    return errors


def _in_source(message: str, code: CodeMap) -> bool:
    for file in code.files:
        if message in (code.repo / file).read_text():
            return True
    return False


def existing_names(public_api: list[str], code: CodeMap) -> list[str]:
    """click.X names in the public API that already exist (e.g. Path in click.Path(...))."""
    names = {m for api in public_api for m in re.findall(r"\bclick\.([A-Za-z]\w*)", api)}
    return sorted(n for n in names if code.symbol_exists(f"click.{n}"))


def context(idea: Idea, code: CodeMap, probe_output: str) -> str:
    sources = []
    for name in [idea.primary_symbol, *idea.grounding_symbols]:
        if src := code.source(name):
            sources.append(f"## {name}\n\n```python\n{src}\n```")
    return (
        "# Approved idea\n\n" + idea.model_dump_json(indent=1)
        + "\n\n# Probe of the new API at the base commit\n\n" + probe_output
        + "\n\n# Source of the symbols it touches (base commit)\n\n" + "\n\n".join(sources)
    )


def write_spec(idea: Idea, task_id: str, llm: LLM, code: CodeMap, run_probe) -> dict:
    """The task spec dict (the YAML form used by the packager and linters)."""
    probe_output = run_probe(idea.probe)
    spec = llm.json(
        "spec", system_prompt(), context(idea, code, probe_output), Spec,
        lambda s: check_spec(s, idea, code),
    )
    failure = probe_failure(probe_output) or "no exception"
    spec.observed_facts = [
        *idea.observed_facts,
        f"Probe of the new API at the base commit ends with {failure}.",
    ]
    data = spec.to_task_spec(task_id)
    data["existing_names"] = existing_names(spec.public_api, code)
    return data
