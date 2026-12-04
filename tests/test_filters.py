"""Offline tests of the discovery filters: no Docker, no model."""
import json

import pytest

from factory.config import ROOT, load
from factory.knowledge.l0_map import CodeMap
from factory.repo import Repo
from factory.schemas import Idea
from factory.stages.discover import parse_ideas
from factory.stages.filters import (
    Verdict, check_lines, check_novelty, check_probe, check_symbols, probe_failure, select,
)

CLICK = ROOT / "cache" / "click"
needs_clone = pytest.mark.skipif(not (CLICK / ".git").exists(), reason="no click clone in cache/")


def idea(**changes) -> Idea:
    base = dict(
        title="Example", category="parameter_types", summary="s", motivation="m",
        public_api=["click.Example()"], primary_symbol="click.types.ParamType",
        grounding_symbols=["click.types.ParamType"], observed_facts=["f"],
        search_terms=["zzqq_no_such_thing_1", "zzqq_no_such_thing_2"],
        probe="import click; click.Example()", estimated_lines=60,
    )
    return Idea(**(base | changes))


def test_check_lines_bounds():
    lo, hi = load()["feature_lines"]["min"], load()["feature_lines"]["max"]
    assert check_lines(idea(estimated_lines=lo)) == ""
    assert check_lines(idea(estimated_lines=hi)) == ""
    assert "outside" in check_lines(idea(estimated_lines=lo - 1))
    assert "outside" in check_lines(idea(estimated_lines=hi + 1))


@pytest.fixture(scope="module")
def code():
    if not (CLICK / "src" / "click").is_dir():
        pytest.skip("no click clone in cache/")
    return CodeMap(CLICK)


@pytest.fixture(scope="module")
def repo():
    # Constructed directly: base_repo() would reset a clone a live run may be using.
    return Repo(CLICK, load()["repo"]["base_commit"])


def test_check_symbols(code):
    assert check_symbols(idea(primary_symbol="click.Option",
                              grounding_symbols=["click.core.Context"]), code) == ""
    problem = check_symbols(idea(grounding_symbols=["click.types.ParamType", "click.Nope"]), code)
    assert "click.Nope" in problem and "ParamType" not in problem
    assert "click.Missing" in check_symbols(idea(primary_symbol="click.Missing"), code)


@needs_clone
def test_check_novelty(repo):
    upstream = load()["repo"]["upstream_commit"]
    assert "1 search terms" in check_novelty(idea(search_terms=["a"]), repo, upstream)
    assert "6 search terms" in check_novelty(idea(search_terms=["a"] * 6), repo, upstream)
    assert "bad regex" in check_novelty(idea(search_terms=["(", "zzqq_none"]), repo, upstream)
    hit = check_novelty(idea(search_terms=["class DateTime", "zzqq_none"]), repo, upstream)
    assert "matches at base" in hit and "matches at upstream main" in hit
    assert "zzqq" not in hit
    assert check_novelty(idea(), repo, upstream) == ""


@pytest.mark.parametrize(
    ("output", "expected"),
    [
        ("exit 0\nok", None),
        ("exit 1\nTraceback (most recent call last):\nAttributeError: module 'click' has no "
         "attribute 'Example'", "AttributeError"),
        ("exit 1\n  File \"<string>\", line 1\nSyntaxError: invalid syntax", "SyntaxError"),
        ("exit 1\nTraceback:\nclick.exceptions.BadParameter: nope", "BadParameter"),
        ("exit 2\nno traceback here", "unknown"),
        ("garbage", None),
    ],
    ids=["exit0", "attribute", "syntax", "qualified", "unknown", "no-exit-line"],
)
def test_probe_failure(output, expected):
    assert probe_failure(output) == expected


def test_check_probe():
    def fake(output):
        return lambda code: output

    assert check_probe(idea(), fake("exit 1\nAttributeError: no attribute 'Example'")) == ""
    assert check_probe(idea(), fake("exit 1\nclick.exceptions.BadParameter: bad")) == ""
    assert "succeeds" in check_probe(idea(), fake("exit 0\n"))
    assert "SyntaxError" in check_probe(idea(), fake("exit 1\nSyntaxError: invalid syntax"))


def verdict(title: str, primary: str, ok: bool = True) -> Verdict:
    return Verdict(idea(title=title, primary_symbol=primary),
                   {"size": "" if ok else "too big"})


def test_select_unique_primary_and_skips_failures():
    chosen = select({
        "parameter_types": [verdict("A", "click.types.ParamType", ok=False),
                            verdict("B", "click.types.ParamType")],
        "options_arguments": [verdict("C", "click.types.ParamType"),
                              verdict("D", "click.core.Option")],
        "help_errors": [verdict("E", "click.core.Command", ok=False)],
    })
    assert {c: i.title for c, i in chosen.items()} == {
        "parameter_types": "B", "options_arguments": "D"}


def test_parse_ideas():
    payload = json.dumps({"ideas": [idea().model_dump()]})
    fenced = parse_ideas(f"Here you go:\n```json\n{payload}\n```\nDone.")
    assert fenced is not None and fenced.ideas[0].title == "Example"
    prose = parse_ideas(f"After probing, my answer is {payload}")
    assert prose is not None and len(prose.ideas) == 1
    assert parse_ideas("no json at all") is None
    assert parse_ideas('{"ideas": [{"title": "missing fields"}]}') is None
