from datetime import timedelta

import pytest

import click


def convert(value):
    return click.Duration().convert(value, None, None)


def assert_invalid(value):
    with pytest.raises(click.BadParameter) as exc_info:
        convert(value)

    assert exc_info.value.message == f"{value!r} is not a valid duration."


@pytest.mark.spec("B1")
@pytest.mark.parametrize(
    ("value", "expect"),
    [
        ("2w", timedelta(weeks=2)),
        ("3d", timedelta(days=3)),
        ("4h", timedelta(hours=4)),
        ("5m", timedelta(minutes=5)),
        ("6s", timedelta(seconds=6)),
    ],
    ids=["w", "d", "h", "m", "s"],
)
def test_single_unit(value, expect):
    assert convert(value) == expect


@pytest.mark.spec("B2")
@pytest.mark.parametrize(
    ("value", "expect"),
    [
        ("1h30m", timedelta(hours=1, minutes=30)),
        ("1w1s", timedelta(weeks=1, seconds=1)),
        ("1w2d3h4m5s", timedelta(weeks=1, days=2, hours=3, minutes=4, seconds=5)),
    ],
    ids=["adjacent", "gap", "all"],
)
def test_combined_units(value, expect):
    assert convert(value) == expect


@pytest.mark.spec("B3")
def test_bare_number_is_seconds():
    assert convert("90") == timedelta(seconds=90)


@pytest.mark.spec("B4")
def test_units_ignore_case():
    assert convert("1W2D3H4M5S") == convert("1w2d3h4m5s")


@pytest.mark.spec("B5")
@pytest.mark.parametrize("value", ["0", "0s", "0h0m"], ids=["bare", "unit", "many"])
def test_zero(value):
    assert convert(value) == timedelta(0)


@pytest.mark.spec("B6")
def test_amount_larger_than_next_unit():
    assert convert("1h90m") == timedelta(hours=2, minutes=30)


@pytest.mark.spec("B7")
@pytest.mark.parametrize(
    "value", ["30m1h", "1s1w", "1h1h", "1h2H"], ids=["m-h", "s-w", "dup", "dup-case"]
)
def test_order_and_repeats(value):
    assert_invalid(value)


@pytest.mark.spec("B8")
@pytest.mark.parametrize(
    "value",
    ["", "h", "5x", "1h30", "1.5h", "-5s", "+5s", "1h 30m", " 5s", "5s ", "5s\n", "5 "],
    ids=[
        "empty",
        "no-number",
        "unknown-unit",
        "trailing-number",
        "fraction",
        "minus",
        "plus",
        "inner-space",
        "leading-space",
        "trailing-space",
        "newline",
        "bare-space",
    ],
)
def test_malformed(value):
    assert_invalid(value)


@pytest.mark.spec("B9")
@pytest.mark.parametrize(
    "value", ["٣s", "٣", "²"], ids=["unit", "bare", "superscript"]
)
def test_non_ascii_digits(value):
    assert_invalid(value)


@pytest.mark.spec("B10")
@pytest.mark.parametrize(
    "value",
    ["9" * 30, "9" * 30 + "w", "9" * 5000 + "s"],
    ids=["bare", "weeks", "thousands-of-digits"],
)
def test_too_large(value):
    assert_invalid(value)


@pytest.mark.spec("B11")
def test_timedelta_is_returned_unchanged():
    value = timedelta(milliseconds=-5)
    assert convert(value) is value


@pytest.mark.spec("B12")
def test_help_metavar(runner):
    @click.command()
    @click.option("--timeout", type=click.Duration())
    def cli(timeout):
        pass

    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    assert "--timeout DURATION" in result.output


@pytest.mark.spec("B13")
def test_usage_error(runner):
    @click.command()
    @click.option("--timeout", type=click.Duration())
    def cli(timeout):
        pass

    result = runner.invoke(cli, ["--timeout", "30m1h"])
    assert result.exit_code == 2
    assert (
        "Error: Invalid value for '--timeout': '30m1h' is not a valid duration."
        in result.output
    )


@pytest.mark.spec("B14")
def test_name():
    assert click.Duration().name == "duration"


@pytest.mark.spec("B15")
def test_repr():
    assert repr(click.Duration()) == "Duration"


@pytest.mark.spec("B1")
def test_argument_and_multiple_option(runner):
    @click.command()
    @click.argument("first", type=click.Duration())
    @click.option("--wait", type=click.Duration(), multiple=True)
    def cli(first, wait):
        click.echo(int(first.total_seconds()))
        for item in wait:
            click.echo(int(item.total_seconds()))

    result = runner.invoke(cli, ["1m", "--wait", "2m", "--wait", "3s"])
    assert result.exit_code == 0
    assert result.output.split() == ["60", "120", "3"]


@pytest.mark.spec("B2")
def test_envvar_and_string_default(runner):
    @click.command()
    @click.option("--wait", type=click.Duration(), envvar="WAIT", default="1m30s")
    def cli(wait):
        click.echo(int(wait.total_seconds()))

    assert runner.invoke(cli, []).output == "90\n"
    assert runner.invoke(cli, [], env={"WAIT": "1h1s"}).output == "3601\n"


@pytest.mark.spec("B11")
def test_timedelta_default(runner):
    @click.command()
    @click.option("--wait", type=click.Duration(), default=timedelta(minutes=2))
    def cli(wait):
        click.echo(int(wait.total_seconds()))

    assert runner.invoke(cli, []).output == "120\n"
