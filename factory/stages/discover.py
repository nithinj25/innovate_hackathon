"""Discovery: an agent reads and probes click and proposes feature ideas for one category."""
import json
import re

from pydantic import ValidationError

from ..config import ROOT, load
from ..knowledge.l0_map import CodeMap
from ..knowledge.tools import Toolbox
from ..llm import LLM
from ..schemas import IdeaList

PROMPT = ROOT / "factory" / "prompts" / "discover.md"
CATEGORY_LINES = {
    "parameter_types": "parameter_types: types.py, a new or extended ParamType",
    "options_arguments": "options_arguments: how an Option or Argument is declared and parsed",
    "commands_context": "commands_context: Command, Group and Context behaviour",
    "help_errors": "help_errors: help formatting, usage errors and messages",
    "terminal_testing": "terminal_testing: termui, utils and the CliRunner test helper",
}


def system_prompt(category: str) -> str:
    cfg = load()
    return PROMPT.read_text().format(
        category=category, category_line=CATEGORY_LINES[category],
        min_lines=cfg["feature_lines"]["min"], max_lines=cfg["feature_lines"]["max"],
        count=cfg["ideas_per_category"],
    )


def kb_context(code: CodeMap, category: str, avoid: list[str]) -> str:
    """The knowledge base the agent starts from: map, summaries, past features."""
    kb = ROOT / "cache" / "kb"
    summaries = json.loads((kb / "l1_summaries.json").read_text())
    past = json.loads((kb / "l3_features.json").read_text())
    mine = [p for p in past if p["category"] == category]
    parts = [
        "# Module summaries\n\n" + "\n\n".join(f"{f}: {t}" for f, t in summaries.items()),
        "# Code map (public signatures, line numbers)\n\n" + code.text,
        f"# Past click features in {category} (do not repeat these)\n\n"
        + "\n".join(f"- {p['version']}: {p['text']}" for p in mine),
    ]
    if avoid:
        parts.append("# Already chosen for other tasks (do not overlap)\n\n"
                     + "\n".join(f"- {a}" for a in avoid))
    return "\n\n".join(parts)


def parse_ideas(text: str) -> IdeaList | None:
    """The agent's final JSON; tolerate a code fence or leading prose."""
    fenced = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    candidates = [fenced[1]] if fenced else []
    start = text.find("{")
    if start >= 0:
        candidates.append(text[start:text.rfind("}") + 1])
    for raw in candidates:
        try:
            return IdeaList.model_validate_json(raw)
        except ValidationError:
            continue
    return None


def discover(category: str, llm: LLM, box: Toolbox, avoid: list[str] = ()) -> tuple[IdeaList, dict]:
    """(ideas, run info). Falls back to one JSON call if the final answer does not parse."""
    prompt = (kb_context(box.code, category, list(avoid))
              + f"\n\nPropose {load()['ideas_per_category']} ideas for {category}.")
    result = llm.agent("discover", system_prompt(category), prompt, box.tools())
    info = {"steps": result.steps, "stop": result.stop, "repaired": False}
    ideas = parse_ideas(result.text)
    if ideas is None:
        info["repaired"] = True
        ideas = llm.json(
            "filter",
            "Convert the feature proposals below to the JSON schema. Keep every field's "
            "content; do not invent facts.",
            result.text, IdeaList,
        )
    for idea in ideas.ideas:
        idea.category = category  # The category is ours to assign, not the model's.
    return ideas, info
