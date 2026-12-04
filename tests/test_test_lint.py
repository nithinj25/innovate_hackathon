import pytest

from factory.lint.test_lint import lint_tests

SPEC = {
    "public_api": ["click.Duration()"],
    "behaviours": {"B1": "x"},
    "exact_messages": ["{value!r} is not a valid duration."],
}
HEAD = "import click\nimport pytest\n\n"
OK = HEAD + '@pytest.mark.spec("B1")\ndef test_a(runner):\n    assert click.Duration().name == "d"\n'


def body(code, head=HEAD, sig="runner"):
    lines = "\n".join("    " + x for x in code.splitlines())
    return f'{head}@pytest.mark.spec("B1")\ndef test_a({sig}):\n{lines}\n'


def test_clean():
    assert lint_tests(OK, SPEC) == []


def test_golden_task(task_01, spec):
    source = (task_01 / "tests/test_task01_duration.py").read_text()
    assert lint_tests(source, spec) == []


@pytest.mark.parametrize(
    ("source", "expect"),
    [
        ("def f(:", "syntax error"),
        (OK.replace('@pytest.mark.spec("B1")\n', ""), "no @pytest.mark.spec"),
        (OK.replace("B1", "B9"), "unknown spec id"),
        (OK.replace("B1", "B9"), "behaviour B1 has no test"),
        (body("pass"), "asserts nothing"),
        (body("assert True"), "constant"),
        (body("assert runner or click"), "ambiguous"),
        (HEAD + "from click import Duration\n" + OK, "do not import the new name"),
        (HEAD + "D = click.Duration()\n" + OK, "inside test bodies only"),
        (HEAD + '@pytest.mark.spec("B1")\n@pytest.mark.parametrize("d", [click.Duration()], ids=["a"])\n'
         "def test_b(d):\n    assert d\n", "inside test bodies only"),
        (HEAD + '@pytest.mark.spec("B1")\ndef test_b(d=click.Duration()):\n    assert d\n',
         "inside test bodies only"),
        ("import subprocess\n" + OK, "module subprocess"),
        ("from time import sleep\n" + OK, "module time"),
        ("from click import _compat\n" + OK, "private click name"),
        ("import click._compat\n" + OK, "private click module"),
        (body("assert click.Duration()._parse('1s')"), "private attribute"),
        (body("assert click.Duration.__code__"), "inspects"),
        (body("from datetime import datetime\nassert datetime.now()"), "wall clock"),
        (body("pytest.skip()\nassert runner"), "pytest.skip"),
        (OK.replace("@pytest.mark.spec", "@pytest.mark.xfail\n@pytest.mark.spec"), "xfail marker"),
        (body("assert open('/etc/hosts').read() == ''"), "without tmp_path"),
        (body("assert 'Some other error text' in runner.output"), "not in exact_messages"),
        (body("assert f'{runner} was really wrong' == runner.message"), "not in exact_messages"),
        (OK.replace("@pytest.mark.spec", '@pytest.mark.parametrize("v", [object()])\n@pytest.mark.spec'),
         "explicit ids"),
        (OK.replace("@pytest.mark.spec", '@pytest.mark.parametrize("v", [1], ids=str)\n@pytest.mark.spec'),
         "string literals"),
        (OK + OK[len(HEAD):], "duplicate test name"),
        (HEAD, "no tests found"),
    ],
)
def test_violations(source, expect):
    assert any(expect in e for e in lint_tests(source, SPEC)), lint_tests(source, SPEC)


@pytest.mark.parametrize(
    "code",
    [
        "assert f'{runner!r} is not a valid duration.' == runner.message",
        "assert 'Error: x: 5 is not a valid duration.' in runner.output",
        "assert runner.output == 'a b'",
        "with pytest.raises(ValueError):\n    click.Duration()",
    ],
)
def test_allowed(code):
    assert lint_tests(body(code), SPEC) == []


def test_tmp_path_reads_allowed():
    assert lint_tests(body("assert (tmp_path / 'f').read_text() == ''", sig="tmp_path"), SPEC) == []
