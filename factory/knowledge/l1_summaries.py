"""One-paragraph summary per module, written by the cheap model and cached by the LLM layer."""
from ..llm import LLM
from .l0_map import CodeMap

SYSTEM = (
    "You describe one Python module of the click library for an engineer who will design a "
    "new feature. Write one paragraph of at most 110 words: what the module is responsible "
    "for, its main public names and how they interact with other modules. Use only the "
    "source given. Output the paragraph only."
)


def summarise(code: CodeMap, llm: LLM) -> dict[str, str]:
    result = {}
    for file in code.files:
        source = (code.repo / file).read_text()
        result[file] = llm.text("summarise", SYSTEM, f"File: {file}\n\n{source}").strip()
    return result


def render(summaries: dict[str, str]) -> str:
    return "\n\n".join(f"{file}: {text}" for file, text in summaries.items())
