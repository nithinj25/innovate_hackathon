"""Instruction writer: sees only the spec. Code checks the result; errors go back."""
import re

import yaml

from ..config import ROOT, load
from ..lint.task_lint import leaked_lines
from ..llm import LLM, LLMError

PROMPT = ROOT / "factory" / "prompts" / "instruct.md"
FILE_NAME = re.compile(r"\b\w+\.py\b|src/click")
SPEC_ID = re.compile(r"\bB\d+\b")
VISIBLE = ("title", "summary", "motivation", "public_api", "behaviours", "defaults",
           "exact_messages", "in_scope", "out_of_scope", "docs_change")


class InstructionError(LLMError):
    pass


def strip_fence(text: str) -> str:
    text = text.strip()
    m = re.fullmatch(r"```(?:markdown|md)?\s*\n(.*)\n```", text, re.S)
    return (m[1] if m else text).strip() + "\n"


def check_instruction(text: str, spec: dict, patch: str) -> list[str]:
    errors = []
    if not text.startswith("# "):
        errors.append("start with a '# ' title")
    if m := FILE_NAME.search(text):
        errors.append(f"names a source file: {m[0]!r}")
    if m := SPEC_ID.search(text):
        errors.append(f"mentions a behaviour id: {m[0]!r}")
    for message in spec["exact_messages"]:
        if message not in text:
            errors.append(f"exact message missing or altered: {message!r}")
    errors += [f"repeats implementation code: {x!r}" for x in leaked_lines(patch, text)]
    return errors


def write_instruction(spec: dict, patch: str, llm: LLM) -> str:
    """The patch is used only by the leak check, never shown to the model."""
    prompt = "# Spec\n\n```yaml\n" + yaml.safe_dump(
        {k: spec[k] for k in VISIBLE}, sort_keys=False, width=100) + "```\n"
    current = prompt
    errors: list[str] = []
    for _ in range(load()["limits"]["lint_retries"] + 1):
        text = strip_fence(llm.text("instruct", PROMPT.read_text(), current))
        errors = check_instruction(text, spec, patch)
        if not errors:
            return text
        current = (prompt + "\n# Your previous draft\n\n" + text + "\n\n# Problems\n\n"
                   + "\n".join(f"- {e}" for e in errors) + "\n\nSend the corrected document.")
    raise InstructionError("instruction still invalid:\n" + "\n".join(errors))
