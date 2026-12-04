"""Offline tests of the generation stages with a scripted model."""
import pytest

from factory.knowledge.l0_map import CodeMap
from factory.repo import base_repo
from factory.schemas import Behaviour, Idea, Spec
from factory.stages import instruct, spec as spec_stage, tests as tests_stage


class ScriptedLLM:
    """Returns the queued answers in order and records the prompts."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.prompts = []

    def text(self, role, system, prompt):
        self.prompts.append(prompt)
        return self.answers.pop(0)


@pytest.fixture(scope="module")
def code():
    return CodeMap(base_repo().path)


def make_spec(**over):
    data = dict(
        slug="path_extensions", title="t", category="parameter_types", summary="s",
        motivation="m", public_api=["click.Path(extensions=('.json',))"],
        behaviours=[Behaviour(id=f"B{i}", text="x") for i in range(1, 4)], defaults=[],
        exact_messages=["{name} {filename!r} has no allowed extension."],
        existing_messages=["Invalid value for"], in_scope=[], out_of_scope=[],
        observed_facts=[], grounding_symbols=["click.types.Path"], docs_change="d")
    return Spec(**{**data, **over})


def idea():
    return Idea(title="t", category="parameter_types", summary="s", motivation="m",
                public_api=[], primary_symbol="click.types.Path", grounding_symbols=[],
                observed_facts=[], search_terms=["a", "b"], probe="", estimated_lines=40)


def test_check_spec_accepts_good(code):
    assert spec_stage.check_spec(make_spec(), idea(), code) == []


def test_check_spec_rejects_bad_ids_symbols_and_messages(code):
    bad = make_spec(
        behaviours=[Behaviour(id="B1", text="x"), Behaviour(id="B3", text="y")],
        grounding_symbols=["click.types.Nope"], slug="Bad Slug",
        exact_messages=["{} is bad."], existing_messages=["not in click at all"])
    errors = "\n".join(spec_stage.check_spec(bad, idea(), code))
    for part in ("B1..Bn", "need 3", "Nope", "slug", "named fields", "not found verbatim"):
        assert part in errors


def test_existing_names(code):
    api = ["click.Path(extensions=('.x',))", "click.Duration()"]
    assert spec_stage.existing_names(api, code) == ["Path"]


GOOD_TESTS = '''import pytest
import click


@pytest.mark.spec("B1")
def test_one():
    assert click.Duration() is not None


@pytest.mark.spec("B2")
def test_two():
    assert click.Duration().name == "duration"
'''


def test_write_tests_retries_on_lint_errors(spec, monkeypatch):
    spec = {**spec, "behaviours": {"B1": "a", "B2": "b"}}
    monkeypatch.setattr(tests_stage, "examples", lambda repo, category: "")
    bad = "```python\nimport click\n\ndef test_x():\n    assert True\n```"
    llm = ScriptedLLM(bad, f"```python\n{GOOD_TESTS}```")
    assert tests_stage.write_tests(spec, llm, repo=None) == GOOD_TESTS
    assert "no @pytest.mark.spec tag" in llm.prompts[1]


def test_write_tests_gives_up(spec, monkeypatch):
    monkeypatch.setattr(tests_stage, "examples", lambda repo, category: "")
    llm = ScriptedLLM(*["def test_x():\n    assert True\n"] * 10)
    with pytest.raises(tests_stage.TestWriteError):
        tests_stage.write_tests(spec, llm, repo=None)


def test_test_writer_never_sees_internals(spec):
    shown = tests_stage.visible_spec(spec)
    assert "grounding_symbols" not in shown and "observed_facts" not in shown


def test_check_instruction(spec):
    patch = "+++ b/src/click/types.py\n+        return self.parse_duration_value(text)\n"
    text = ("# Title\n\nSee types.py, rule B3.\n\n"
            "        return self.parse_duration_value(text)\n")
    errors = "\n".join(instruct.check_instruction(text, spec, patch))
    for part in ("source file", "behaviour id", "exact message", "implementation code"):
        assert part in errors


def test_write_instruction_accepts_golden(spec):
    golden = open("reference/golden_task_01/instruction.md").read()
    llm = ScriptedLLM(f"```markdown\n{golden}```")
    assert instruct.write_instruction(spec, "", llm) == golden


def test_graph_compiles():
    from factory.graph import Factory

    f = Factory.__new__(Factory)
    nodes = set(f.graph().get_graph().nodes)
    assert {"spec", "tests", "implement", "arbiter", "split", "instruct", "package",
            "validate"} <= nodes


class JudgeLLM:
    def __init__(self, value):
        self.value = value

    def json(self, role, system, prompt, schema, check=None):
        v = schema.model_validate(self.value)
        assert not (check and check(v))
        return v


def test_coverage_needs_verbatim_quotes():
    from factory.quality.backtranslate import coverage

    instruction = "# T\n\nUnits are **case-insensitive**: `1H` equals `1h`.\n"
    llm = JudgeLLM({"items": [
        {"behaviour": "B1", "covered": True, "quotes": ["Units are case-insensitive"]},
        {"behaviour": "B2", "covered": True, "quotes": ["Zero is allowed"]},
        {"behaviour": "B3", "covered": False, "quotes": []},
    ]})
    r = coverage(instruction, {"B1": "a", "B2": "b", "B3": "c"}, llm)
    assert r.covered == ["B1"] and r.missing == ["B2", "B3"]
    assert r.bad_quotes == ["B2: 'Zero is allowed'"]


def test_solver_model_differs_from_implementer():
    from factory.quality.solvability import SOLVER_TOOLS, check_models

    assert check_models() == ""
    assert "run_tests" not in SOLVER_TOOLS  # the solver never runs the hidden tests
