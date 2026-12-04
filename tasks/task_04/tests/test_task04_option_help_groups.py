import re

import pytest

import click
from click.testing import CliRunner


@pytest.fixture
def runner():
    return CliRunner()


def split_sections(output):
    """Split help output into (ordered headings, {heading: [record lines]})."""
    order = []
    sections = {}
    current = None
    for line in output.splitlines():
        if line and not line[0].isspace() and line.endswith(":"):
            current = line[:-1]
            order.append(current)
            sections.setdefault(current, [])
        elif not line.strip():
            continue
        elif current is not None and line.startswith("  "):
            sections[current].append(line)
        else:
            current = None
    return order, sections


def option_names(section_lines):
    return [line.split()[0] for line in section_lines]


@pytest.mark.spec("B1")
@pytest.mark.parametrize("group_name", ["Network", "Network settings"])
def test_grouped_option_listed_under_heading(runner, group_name):
    @click.command()
    @click.option("--host", help="Host.", help_group=group_name)
    def cli(host):
        pass

    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0, result.output
    lines = result.output.splitlines()
    heading = f"{group_name}:"
    assert heading in lines
    idx = lines.index(heading)
    assert lines[idx + 1] == "  --host TEXT  Host."

    order, sections = split_sections(result.output)
    assert "--host" not in option_names(sections["Options"])
    assert option_names(sections[group_name]) == ["--host"]


@pytest.mark.spec("B2")
def test_ungrouped_options_and_help_stay_in_options_section(runner):
    @click.command()
    @click.option("--host", help="Host.", help_group="Network")
    @click.option("--verbose", is_flag=True, help="Loud.")
    def cli(host, verbose):
        pass

    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0, result.output
    out = result.output
    assert out.index("Options:") < out.index("Network:")

    order, sections = split_sections(out)
    assert order == ["Options", "Network"]
    assert option_names(sections["Options"]) == ["--verbose", "--help"]
    assert option_names(sections["Network"]) == ["--host"]


@pytest.mark.spec("B2")
def test_options_section_first_even_when_grouped_declared_first(runner):
    cli = click.Command(
        "cli",
        params=[
            click.Option(["--host"], help_group="Network"),
            click.Option(["--port"], help_group="Network"),
            click.Option(["--name"]),
        ],
    )
    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0, result.output
    order, sections = split_sections(result.output)
    assert order == ["Options", "Network"]
    assert option_names(sections["Options"]) == ["--name", "--help"]


@pytest.mark.spec("B3")
def test_group_sections_follow_first_appearance(runner):
    cli = click.Command(
        "cli",
        params=[
            click.Option(["--host"], help_group="Network"),
            click.Option(["--verbose"], is_flag=True),
            click.Option(["--port"], help_group="Network"),
            click.Option(["--user"], help_group="Auth"),
        ],
    )
    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0, result.output
    out = result.output
    assert out.index("Network:") < out.index("Auth:")

    order, sections = split_sections(out)
    assert order == ["Options", "Network", "Auth"]
    assert option_names(sections["Network"]) == ["--host", "--port"]
    assert option_names(sections["Auth"]) == ["--user"]
    assert option_names(sections["Options"]) == ["--verbose", "--help"]


@pytest.mark.spec("B3")
def test_group_order_flips_with_declaration_order(runner):
    cli = click.Command(
        "cli",
        params=[
            click.Option(["--user"], help_group="Auth"),
            click.Option(["--host"], help_group="Network"),
            click.Option(["--token"], help_group="Auth"),
        ],
    )
    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0, result.output
    out = result.output
    assert out.index("Auth:") < out.index("Network:")
    order, sections = split_sections(out)
    assert order == ["Options", "Auth", "Network"]
    assert option_names(sections["Auth"]) == ["--user", "--token"]


@pytest.mark.spec("B3")
def test_decorator_declaration_order_is_respected(runner):
    @click.command()
    @click.option("--zeta", help_group="Network")
    @click.option("--alpha", help_group="Network")
    def cli(zeta, alpha):
        pass

    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0, result.output
    order, sections = split_sections(result.output)
    assert option_names(sections["Network"]) == ["--zeta", "--alpha"]


@pytest.mark.spec("B4")
def test_same_group_collected_into_one_section(runner):
    @click.command()
    @click.option("--host", help_group="Network")
    @click.option("--verbose", is_flag=True)
    @click.option("--user", help_group="Auth")
    @click.option("--port", help_group="Network")
    def cli(host, verbose, user, port):
        pass

    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0, result.output
    out = result.output
    assert out.count("Network:") == 1
    assert out.count("Auth:") == 1
    order, sections = split_sections(out)
    assert order == ["Options", "Network", "Auth"]
    assert option_names(sections["Network"]) == ["--host", "--port"]


@pytest.mark.spec("B5")
def test_hidden_grouped_option_not_listed(runner):
    @click.command()
    @click.option("--host", help_group="Network")
    @click.option("--secret", help_group="Network", hidden=True)
    def cli(host, secret):
        pass

    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0, result.output
    out = result.output
    assert "--secret" not in out
    order, sections = split_sections(out)
    assert option_names(sections["Network"]) == ["--host"]


@pytest.mark.spec("B5")
def test_all_hidden_group_heading_absent(runner):
    @click.command()
    @click.option("--host", help_group="Network")
    @click.option("--a", help_group="Hidden", hidden=True)
    @click.option("--b", help_group="Hidden", hidden=True)
    def cli(host, a, b):
        pass

    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0, result.output
    out = result.output
    assert "Hidden:" not in out
    assert "--a" not in out
    assert "--b" not in out
    order, _ = split_sections(out)
    assert order == ["Options", "Network"]


@pytest.mark.spec("B6")
def test_no_options_heading_when_all_grouped_and_no_help(runner):
    @click.command(add_help_option=False)
    @click.option("--host", help_group="Network")
    @click.option("--user", help_group="Auth")
    def cli(host, user):
        pass

    result = runner.invoke(cli, ["--help"])
    # --help is not available, so look at the help via get_help instead.
    ctx = click.Context(cli, info_name="cli")
    out = cli.get_help(ctx)
    assert "Options:" not in out
    order, sections = split_sections(out)
    assert order == ["Network", "Auth"]
    assert option_names(sections["Network"]) == ["--host"]
    assert result.exit_code == 2


@pytest.mark.spec("B6")
def test_no_options_heading_with_hidden_ungrouped_option(runner):
    @click.command(add_help_option=False)
    @click.option("--host", help_group="Network")
    @click.option("--debug", is_flag=True, hidden=True)
    def cli(host, debug):
        pass

    ctx = click.Context(cli, info_name="cli")
    out = cli.get_help(ctx)
    assert "Options:" not in out
    assert "Network:" in out
    assert "--debug" not in out


@pytest.mark.spec("B7")
def test_each_section_aligned_independently(runner):
    @click.command()
    @click.option("--very-long-option-name", help="Long.")
    @click.option("--a", is_flag=True, help="Alpha", help_group="Short")
    def cli(very_long_option_name, a):
        pass

    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0, result.output
    order, sections = split_sections(result.output)

    short_lines = sections["Short"]
    assert len(short_lines) == 1
    assert short_lines[0].index("Alpha") == 2 + len("--a") + 2

    options_lines = sections["Options"]
    first_col = len("--very-long-option-name TEXT")
    help_line = [line for line in options_lines if line.startswith("  --help")][0]
    assert help_line.index("Show") == 2 + first_col + 2


@pytest.mark.spec("B8")
def test_output_unchanged_without_groups(runner):
    @click.command()
    @click.option("--host", help="h")
    @click.option("--debug", is_flag=True, hidden=True)
    def cli(host, debug):
        pass

    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0, result.output
    lines = result.output.splitlines()
    assert lines == [
        "Usage: cli [OPTIONS]",
        "",
        "Options:",
        "  --host TEXT  h",
        "  --help       Show this message and exit.",
    ]


@pytest.mark.spec("B8")
def test_output_unchanged_with_explicit_none_group(runner):
    @click.command()
    @click.option("--host", help="h", help_group=None)
    def cli(host):
        pass

    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0, result.output
    lines = result.output.splitlines()
    assert lines == [
        "Usage: cli [OPTIONS]",
        "",
        "Options:",
        "  --host TEXT  h",
        "  --help       Show this message and exit.",
    ]


@pytest.mark.spec("B9")
def test_help_group_attribute_default_none():
    opt = click.Option(["--host"])
    assert opt.help_group is None


@pytest.mark.spec("B9")
def test_help_group_attribute_set():
    opt = click.Option(["--host"], help_group="Network")
    assert opt.help_group == "Network"


@pytest.mark.spec("B9")
def test_help_group_attribute_via_decorator():
    @click.command()
    @click.option("--host", help_group="Network")
    @click.option("--port")
    def cli(host, port):
        pass

    by_name = {p.name: p for p in cli.params}
    assert by_name["host"].help_group == "Network"
    assert by_name["port"].help_group is None


@pytest.mark.spec("B10")
def test_info_dict_includes_help_group_when_set():
    with_group = click.Option(["--host"], help_group="Network").to_info_dict()
    without_group = click.Option(["--host"]).to_info_dict()
    assert with_group["help_group"] == "Network"
    with_group.pop("help_group")
    assert with_group == without_group


@pytest.mark.spec("B10")
def test_info_dict_omits_help_group_when_none():
    opt = click.Option(["--host"])
    assert "help_group" not in opt.to_info_dict()
    explicit = click.Option(["--host"], help_group=None)
    assert "help_group" not in explicit.to_info_dict()


@pytest.mark.spec("B10")
def test_command_info_dict_carries_help_group():
    cli = click.Command(
        "cli",
        params=[
            click.Option(["--host"], help_group="Network"),
            click.Option(["--port"]),
        ],
    )
    ctx = click.Context(cli)
    params = {p["name"]: p for p in cli.to_info_dict(ctx)["params"]}
    assert params["host"]["help_group"] == "Network"
    assert "help_group" not in params["port"]


@pytest.mark.spec("B11")
def test_group_sections_before_commands(runner):
    @click.group()
    @click.option("--host", help_group="Network")
    @click.option("--verbose", is_flag=True)
    def cli(host, verbose):
        pass

    @cli.command()
    def sub():
        pass

    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0, result.output
    out = result.output
    assert out.index("Options:") < out.index("Network:")
    assert out.index("Network:") < out.index("Commands:")
    order, _ = split_sections(out)
    assert order == ["Options", "Network", "Commands"]


@pytest.mark.spec("B12")
def test_help_extras_in_grouped_record(runner):
    @click.command()
    @click.option(
        "--port",
        default=8080,
        envvar="PORT",
        show_envvar=True,
        show_default=True,
        help="Port.",
        help_group="Network",
    )
    def cli(port):
        pass

    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0, result.output
    order, sections = split_sections(result.output)
    network = " ".join(line.strip() for line in sections["Network"])
    assert "[env var: PORT; default: 8080]" in network
    assert "--port" not in " ".join(sections["Options"])


@pytest.mark.spec("B13")
def test_grouped_option_parses_value(runner):
    @click.command()
    @click.option("--host", help_group="Network")
    def cli(host):
        click.echo(f"host={host}")

    result = runner.invoke(cli, ["--host", "x"])
    assert result.exit_code == 0, result.output
    assert result.output == "host=x\n"


@pytest.mark.spec("B13")
def test_grouped_option_default_and_envvar(runner):
    @click.command()
    @click.option("--host", default="d", help_group="Network")
    @click.option("--port", envvar="PORT", type=int, help_group="Network")
    def cli(host, port):
        click.echo(f"{host}:{port}")

    result = runner.invoke(cli, [], env={"PORT": "9000"})
    assert result.exit_code == 0, result.output
    assert result.output == "d:9000\n"


@pytest.mark.spec("B13")
def test_grouped_option_prompt(runner):
    @click.command()
    @click.option("--host", prompt=True, help_group="Network")
    def cli(host):
        click.echo(f"host={host}")

    result = runner.invoke(cli, [], input="p\n")
    assert result.exit_code == 0, result.output
    assert result.output.endswith("host=p\n")


@pytest.mark.spec("B13")
def test_grouped_option_multiple_nargs(runner):
    @click.command()
    @click.option("--pair", nargs=2, multiple=True, help_group="Network")
    def cli(pair):
        click.echo(repr(pair))

    result = runner.invoke(cli, ["--pair", "a", "b", "--pair", "c", "d"])
    assert result.exit_code == 0, result.output
    assert result.output == repr((("a", "b"), ("c", "d"))) + "\n"


@pytest.mark.spec("B14")
@pytest.mark.parametrize(
    ("value", "type_name"),
    [(5, "int"), (1.5, "float"), (b"Net", "bytes"), (["Network"], "list")],
    ids=["int", "float", "bytes", "list"],
)
def test_non_string_help_group_raises_type_error(value, type_name):
    with pytest.raises(TypeError) as excinfo:
        click.Option(["--host"], help_group=value)
    assert (
        str(excinfo.value)
        == f"'help_group' must be a string or None, got {type_name}."
    )


@pytest.mark.spec("B14")
def test_non_string_help_group_via_decorator_raises():
    with pytest.raises(TypeError, match=re.escape("got int.")):

        @click.command()
        @click.option("--host", help_group=5)
        def cli(host):
            pass


@pytest.mark.spec("B15")
def test_empty_help_group_raises_value_error():
    with pytest.raises(ValueError) as excinfo:
        click.Option(["--host"], help_group="")
    assert str(excinfo.value) == "'help_group' must not be an empty string."


@pytest.mark.spec("B15")
def test_empty_help_group_via_decorator_raises():
    with pytest.raises(ValueError, match=re.escape("must not be an empty string.")):

        @click.command()
        @click.option("--host", help_group="")
        def cli(host):
            pass
