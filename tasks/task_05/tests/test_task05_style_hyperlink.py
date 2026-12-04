import io

import pytest

import click
from click.testing import CliRunner

URL = "https://example.com"
OPEN = "\x1b]8;;https://example.com\x1b\\"
CLOSE = "\x1b]8;;\x1b\\"
B1_STRING = OPEN + "docs" + CLOSE
B6_URL = "https://example.com/a;b?q=\xfc"
B6_STRING = "\x1b]8;;" + B6_URL + "\x1b\\" + "x" + CLOSE


@pytest.mark.spec("B1")
def test_style_hyperlink_no_reset_exact():
    styled = click.style("docs", hyperlink="https://example.com", reset=False)
    assert styled == "\x1b]8;;https://example.com\x1b\\docs\x1b]8;;\x1b\\"


@pytest.mark.spec("B1")
def test_style_hyperlink_uses_given_url():
    styled = click.style("here", hyperlink="https://click.example/x", reset=False)
    assert styled == "\x1b]8;;https://click.example/x\x1b\\here\x1b]8;;\x1b\\"


@pytest.mark.spec("B2")
def test_style_hyperlink_default_reset_after_close():
    styled = click.style("docs", hyperlink="https://example.com")
    assert styled == "\x1b]8;;https://example.com\x1b\\docs\x1b]8;;\x1b\\\x1b[0m"


@pytest.mark.spec("B2")
def test_style_hyperlink_explicit_reset_true():
    styled = click.style("docs", hyperlink="https://example.com", reset=True)
    assert styled.endswith(CLOSE + "\x1b[0m")
    assert styled == OPEN + "docs" + CLOSE + "\x1b[0m"


@pytest.mark.spec("B3")
def test_style_hyperlink_after_sgr_codes():
    styled = click.style("docs", fg="red", bold=True, hyperlink="https://example.com")
    assert styled == (
        "\x1b[31m\x1b[1m\x1b]8;;https://example.com\x1b\\docs\x1b]8;;\x1b\\\x1b[0m"
    )


@pytest.mark.spec("B3")
def test_style_hyperlink_with_bg_and_underline_no_reset():
    styled = click.style(
        "docs", bg="blue", underline=True, hyperlink="https://example.com", reset=False
    )
    assert styled == "\x1b[44m\x1b[4m" + OPEN + "docs" + CLOSE


@pytest.mark.spec("B4")
def test_style_without_hyperlink_unchanged():
    assert click.style("docs", fg="red") == "\x1b[31mdocs\x1b[0m"


@pytest.mark.spec("B4")
def test_style_hyperlink_none_unchanged():
    assert click.style("docs", hyperlink=None) == "docs\x1b[0m"
    assert click.style("docs", fg="red", hyperlink=None, reset=False) == "\x1b[31mdocs"


@pytest.mark.spec("B5")
def test_style_hyperlink_non_string_text():
    styled = click.style(42, hyperlink="https://example.com", reset=False)
    assert styled == "\x1b]8;;https://example.com\x1b\\42\x1b]8;;\x1b\\"


@pytest.mark.spec("B5")
def test_style_hyperlink_empty_text_still_wrapped():
    styled = click.style("", hyperlink="https://example.com", reset=False)
    assert styled == "\x1b]8;;https://example.com\x1b\\\x1b]8;;\x1b\\"


@pytest.mark.spec("B6")
def test_style_hyperlink_url_written_unchanged():
    styled = click.style("x", hyperlink="https://example.com/a;b?q=\xfc", reset=False)
    assert styled == "\x1b]8;;https://example.com/a;b?q=\xfc\x1b\\x\x1b]8;;\x1b\\"


@pytest.mark.spec("B7")
def test_style_hyperlink_empty_url_raises():
    with pytest.raises(ValueError) as exc_info:
        click.style("docs", hyperlink="")
    assert str(exc_info.value) == "'' is not a valid hyperlink URL."


@pytest.mark.spec("B7")
@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/\x1b",
        "https://example.com/\x07",
        "https://example.com/\n",
        "\x00",
        "https://exa\x1fmple.com",
        "https://example.com/\x7f",
        "\x1b]8;;evil",
    ],
    ids=["esc", "bel", "newline", "nul", "unit-sep", "del", "injection"],
)
def test_style_hyperlink_control_chars_raise(url):
    with pytest.raises(ValueError) as exc_info:
        click.style("docs", hyperlink=url)
    assert str(exc_info.value) == f"{url!r} is not a valid hyperlink URL."


@pytest.mark.spec("B7")
def test_style_hyperlink_boundary_chars_accepted():
    url = "https://example.com/a b~"
    styled = click.style("x", hyperlink=url, reset=False)
    assert styled == "\x1b]8;;" + url + "\x1b\\x" + CLOSE


@pytest.mark.spec("B8")
def test_unstyle_removes_hyperlink_and_sgr():
    styled = click.style("docs", fg="red", hyperlink="https://example.com")
    assert click.unstyle(styled) == "docs"


@pytest.mark.spec("B8")
def test_unstyle_b1_string():
    assert click.unstyle(B1_STRING) == "docs"


@pytest.mark.spec("B8")
def test_unstyle_url_with_semicolon():
    assert click.unstyle(B6_STRING) == "x"


@pytest.mark.spec("B8")
def test_unstyle_hyperlink_surrounded_by_text():
    text = "see " + click.style("docs", hyperlink="https://example.com/a;b") + " now"
    assert click.unstyle(text) == "see docs now"


@pytest.mark.spec("B9")
@pytest.mark.parametrize(
    ("text", "expect"),
    [
        ("\x1b]8;id=1;https://example.com\x07docs\x1b]8;;\x07", "docs"),
        ("\x1b]8;;https://example.com\x07docs\x1b]8;;\x07", "docs"),
        ("\x1b]8;id=1;https://example.com\x1b\\docs\x1b]8;;\x1b\\", "docs"),
        ("a\x1b]8;id=x:y=z;https://example.com\x07b\x1b]8;;\x1b\\c", "abc"),
    ],
    ids=["params-bel", "bel", "params-st", "mixed-terminators"],
)
def test_unstyle_osc8_variants(text, expect):
    assert click.unstyle(text) == expect


@pytest.mark.spec("B10")
def test_term_len_styled_hyperlink():
    styled = click.style("docs", fg="red", hyperlink="https://example.com")
    assert click.formatting.measure_table([(styled, B1_STRING)]) == (4, 4)


@pytest.mark.spec("B10")
def test_term_len_hyperlink_in_definition_list():
    formatter = click.HelpFormatter(width=80)
    formatter.write_dl(
        [
            (click.style("docs", hyperlink="https://example.com/very/long/url"), "A"),
            ("abcd", "B"),
        ]
    )
    lines = click.unstyle(formatter.getvalue()).splitlines()
    assert lines[0].index("A") == lines[1].index("B")


@pytest.mark.spec("B11")
@pytest.mark.parametrize(
    ("text", "expect"),
    [
        ("\x1b[1mbold\x1b[0m", "bold"),
        ("plain ; text", "plain ; text"),
        ("8;;https://example.com", "8;;https://example.com"),
    ],
    ids=["sgr", "semicolon", "osc-lookalike"],
)
def test_unstyle_without_osc8_unchanged(text, expect):
    assert click.unstyle(text) == expect


@pytest.mark.spec("B12")
def test_echo_color_false_strips_hyperlink():
    buf = io.StringIO()
    click.echo(click.style("docs", hyperlink="https://example.com"), file=buf, color=False)
    assert buf.getvalue() == "docs\n"


@pytest.mark.spec("B12")
def test_echo_color_true_keeps_hyperlink():
    buf = io.StringIO()
    styled = click.style("docs", hyperlink="https://example.com")
    click.echo(styled, file=buf, color=True)
    assert buf.getvalue() == styled + "\n"


@pytest.mark.spec("B12")
def test_echo_runner_default_strips_hyperlink_in_text():
    @click.command()
    def cli():
        click.echo("see " + click.style("docs", hyperlink="https://example.com/a;b"))

    result = CliRunner().invoke(cli)
    assert result.exit_code == 0
    assert result.output == "see docs\n"


@pytest.mark.spec("B13")
def test_secho_hyperlink_runner_default():
    @click.command()
    def cli():
        click.secho("docs", hyperlink="https://example.com", fg="green")

    result = CliRunner().invoke(cli)
    assert result.exit_code == 0
    assert result.output == "docs\n"


@pytest.mark.spec("B13")
def test_secho_hyperlink_runner_color():
    @click.command()
    def cli():
        click.secho("docs", hyperlink="https://example.com", fg="green")

    result = CliRunner().invoke(cli, color=True)
    assert result.exit_code == 0
    expected = click.style("docs", fg="green", hyperlink="https://example.com") + "\n"
    assert result.output == expected
    assert "\x1b]8;;https://example.com\x1b\\" in result.output


@pytest.mark.spec("B14")
def test_secho_bytes_ignores_hyperlink():
    @click.command()
    def cli():
        click.secho(b"docs", hyperlink="https://example.com")

    result = CliRunner().invoke(cli)
    assert result.exit_code == 0
    assert result.stdout_bytes == b"docs\n"
