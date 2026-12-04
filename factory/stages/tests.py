"""Test writer: spec + two real click test files -> the hidden test file.

The writer never sees a patch. The AST linter is the gate; its errors go back to the
model up to `limits.lint_retries` times.
"""
import re

import yaml

from ..config import ROOT, load
from ..lint.test_lint import lint_tests
from ..llm import LLM, LLMError
from ..repo import Repo

PROMPT = ROOT / "factory" / "prompts" / "tests.md"
FENCE = re.compile(r"```(?:python|py)?\s*\n(.*?)```", re.S)
# What the test writer may see of the spec: no grounding or internals.
VISIBLE = ("title", "summary", "public_api", "behaviours", "defaults", "exact_messages",
           "existing_messages", "in_scope", "out_of_scope")


class TestWriteError(LLMError):
    __test__ = False


def extract_code(text: str) -> str:
    blocks = FENCE.findall(text)
    code = max(blocks, key=len) if blocks else text
    return code.strip() + "\n"


def examples(repo: Repo, category: str) -> str:
    cfg = load()
    limit = cfg["example_chars"]
    parts = []
    for name in cfg["test_examples"][category]:
        text = (repo.path / name).read_text()
        if len(text) > limit:
            text = text[:limit] + "\n# [truncated]\n"
        parts.append(f"## {name}\n\n```python\n{text}```")
    return "\n\n".join(parts)


def visible_spec(spec: dict) -> str:
    return yaml.safe_dump({k: spec.get(k, []) for k in VISIBLE}, sort_keys=False, width=100)


def write_tests(spec: dict, llm: LLM, repo: Repo, feedback: str = "") -> str:
    prompt = (
        "# Spec\n\n```yaml\n" + visible_spec(spec) + "```\n\n"
        "# click's own tests, for style\n\n" + examples(repo, spec["category"])
    )
    if feedback:
        prompt += "\n\n# Review of an earlier test file\n\n" + feedback
    current = prompt
    errors: list[str] = []
    for _ in range(load()["limits"]["lint_retries"] + 1):
        source = extract_code(llm.text("tests", PROMPT.read_text(), current))
        errors = lint_tests(source, spec)
        if not errors:
            return source
        current = (
            f"{prompt}\n\n# Your previous file\n\n```python\n{source}```\n\n"
            "# Linter errors in it\n\n" + "\n".join(f"- {e}" for e in errors)
            + "\n\nSend the complete corrected file."
        )
    raise TestWriteError("tests still fail the linter:\n" + "\n".join(errors))
