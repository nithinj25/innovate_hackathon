import re

import pytest

import click
import click.testing


@pytest.fixture
def runner():
    return click.testing.CliRunner()


def command_rows(output):
    """Return the rows of the 'Commands:' section as [first_column, help] lists."""
    lines = output.splitlines()
    start = lines.index("Commands:")
    rows = []
    for line in lines[start + 1 :]:
        if not line.startswith("  "):
            break
        if line[2:3] == " ":
            # continuation line of a wrapped help text
            continue
        rows.append(re.split(r"\s{2,}", line.strip(), maxsplit=1))
    return rows


def make_remove_cli(aliases=("rm", "del")):
    @click.group()
    def cli():
        pass

    @cli.command(aliases=list(aliases))
    @click.option("--force", is_flag=True)
    @click.argument("path", required=False)
    @click.pass_context
    def remove(ctx, force, path):
        """Remove files."""
        click.echo(f"{ctx.info_name} {force} {path}")

    @cli.command("list")
    def list_cmd():
        """List files."""
        click.echo("listing")

    return cli


# B1


@pytest.mark.spec("B1")
def test_command_aliases_attribute_is_tuple_in_order():
    cmd = click.Command("remove", aliases=["rm", "del"])
    assert cmd.aliases == ("rm", "del")
    assert isinstance(cmd.aliases, tuple)


@pytest.mark.spec("B1")
def test_command_aliases_default_empty_tuple():
    assert click.Command("remove").aliases == ()
    assert click.Command("remove", aliases=[]).aliases == ()
    assert click.Command("remove", aliases=None).aliases == ()


@pytest.mark.spec("B1")
def test_decorator_and_group_set_aliases():
    @click.command(aliases=["rm"])
    def remove():
        pass

    @click.group(aliases=["r"])
    def repo():
        pass

    assert remove.aliases == ("rm",)
    assert repo.aliases == ("r",)
    assert click.Group("g", aliases=["x"]).aliases == ("x",)


# B2


@pytest.mark.spec("B2")
def test_get_command_resolves_aliases_but_listing_is_canonical():
    @click.group()
    def cli():
        pass

    @cli.command(aliases=["rm", "del"])
    def remove():
        pass

    ctx = click.Context(cli)
    canonical = cli.get_command(ctx, "remove")
    assert canonical is remove
    assert cli.get_command(ctx, "rm") is canonical
    assert cli.get_command(ctx, "del") is canonical
    assert cli.list_commands(ctx) == ["remove"]
    assert "rm" not in cli.commands
    assert "del" not in cli.commands
    assert set(cli.commands) == {"remove"}


# B3


@pytest.mark.spec("B3")
@pytest.mark.parametrize("alias", ["rm", "del"])
def test_invoke_via_alias_uses_canonical_name(runner, alias):
    @click.group()
    def cli():
        pass

    @cli.command(aliases=["rm", "del"])
    @click.option("--force", is_flag=True)
    @click.argument("path")
    @click.pass_context
    def remove(ctx, force, path):
        click.echo(ctx.info_name + " " + ctx.parent.invoked_subcommand)

    result = runner.invoke(cli, [alias, "--force", "a.txt"])
    assert result.exit_code == 0, result.output
    assert result.output == "remove remove\n"


@pytest.mark.spec("B3")
def test_invoke_via_alias_parses_params(runner):
    seen = []

    @click.group()
    def cli():
        pass

    @cli.command(aliases=["rm", "del"])
    @click.option("--force", is_flag=True)
    @click.argument("path")
    def remove(force, path):
        seen.append((force, path))

    result = runner.invoke(cli, ["rm", "--force", "a.txt"])
    assert result.exit_code == 0, result.output
    assert seen == [(True, "a.txt")]


# B4


@pytest.mark.spec("B4")
def test_alias_help_usage_shows_canonical_name(runner):
    cli = make_remove_cli()
    result = runner.invoke(cli, ["rm", "--help"])
    assert result.exit_code == 0, result.output
    words = result.output.splitlines()[0].split()
    assert words[:4] == ["Usage:", "cli", "remove", "[OPTIONS]"]
    assert "rm" not in words


# B5


@pytest.mark.spec("B5")
@pytest.mark.parametrize(
    "aliases", [["rm", "del"], ["del", "rm"]], ids=["rm-del", "del-rm"]
)
def test_group_help_single_row_with_aliases(runner, aliases):
    cli = make_remove_cli(aliases)
    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0, result.output
    rows = command_rows(result.output)
    remove_rows = [r for r in rows if r[0].startswith("remove")]
    assert len(remove_rows) == 1
    first_col, help_text = remove_rows[0]
    match = re.fullmatch(r"(\S+) \((.*)\)", first_col)
    assert match is not None, first_col
    assert match.group(1) == "remove"
    assert match.group(2).split(", ") == aliases
    assert help_text == "Remove files."


@pytest.mark.spec("B5")
def test_group_help_no_row_for_alias_names(runner):
    cli = make_remove_cli()
    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    first_cols = [r[0] for r in command_rows(result.output)]
    assert len(first_cols) == 2
    assert "rm" not in first_cols
    assert "del" not in first_cols


# B6


@pytest.mark.spec("B6")
def test_command_without_aliases_listed_bare(runner):
    cli = make_remove_cli()
    result = runner.invoke(cli, ["--help"])
    rows = command_rows(result.output)
    assert ["list", "List files."] in rows


@pytest.mark.spec("B6")
def test_help_unchanged_when_no_aliases(runner):
    def make_cli(**kwargs):
        @click.group()
        def cli():
            pass

        @cli.command(**kwargs)
        def delete():
            """Delete things."""

        @cli.command("list", **kwargs)
        def list_cmd():
            """List things."""

        return cli

    plain = runner.invoke(make_cli(), ["--help"])
    with_none = runner.invoke(make_cli(aliases=None), ["--help"])
    with_empty = runner.invoke(make_cli(aliases=[]), ["--help"])
    assert plain.exit_code == 0
    assert command_rows(plain.output) == [
        ["delete", "Delete things."],
        ["list", "List things."],
    ]
    assert "(" not in plain.output.split("Commands:")[1]
    assert with_none.output == plain.output
    assert with_empty.output == plain.output


# B7


@pytest.mark.spec("B7")
def test_hidden_aliased_command_not_listed_but_invokable(runner):
    @click.group()
    def cli():
        pass

    @cli.command(hidden=True, aliases=["rm"])
    def remove():
        """Remove files."""
        click.echo("removed")

    @cli.command("list")
    def list_cmd():
        """List files."""

    help_result = runner.invoke(cli, ["--help"])
    assert help_result.exit_code == 0
    first_cols = [r[0] for r in command_rows(help_result.output)]
    assert first_cols == ["list"]
    assert "remove" not in help_result.output

    result = runner.invoke(cli, ["rm"])
    assert result.exit_code == 0, result.output
    assert result.output == "removed\n"


# B8


@pytest.mark.spec("B8")
def test_alias_clashing_with_command_name_raises():
    cli = click.Group("cli")
    cli.add_command(click.Command("rm"))
    with pytest.raises(ValueError) as excinfo:
        cli.add_command(click.Command("remove", aliases=["rm"]))
    assert (
        str(excinfo.value)
        == "Alias 'rm' of command 'remove' conflicts with an existing command or alias."
    )


@pytest.mark.spec("B8")
def test_alias_clashing_with_other_alias_raises():
    cli = click.Group("cli")
    cli.add_command(click.Command("remove", aliases=["rm"]))
    with pytest.raises(ValueError) as excinfo:
        cli.add_command(click.Command("delete", aliases=["rm"]))
    assert (
        str(excinfo.value)
        == "Alias 'rm' of command 'delete' conflicts with an existing command or alias."
    )


# B9


@pytest.mark.spec("B9")
def test_failed_registration_leaves_group_unchanged_alias_clash():
    cli = click.Group("cli")
    remove = click.Command("remove", aliases=["rm"])
    cli.add_command(remove)
    with pytest.raises(ValueError):
        cli.add_command(click.Command("delete", aliases=["del", "rm"]))
    ctx = click.Context(cli)
    assert "delete" not in cli.commands
    assert cli.get_command(ctx, "delete") is None
    assert cli.get_command(ctx, "del") is None
    assert cli.get_command(ctx, "rm") is remove
    assert cli.list_commands(ctx) == ["remove"]


@pytest.mark.spec("B9")
def test_failed_registration_leaves_group_unchanged_name_clash():
    cli = click.Group("cli")
    rm = click.Command("rm")
    cli.add_command(rm)
    with pytest.raises(ValueError):
        cli.add_command(click.Command("remove", aliases=["del", "rm"]))
    ctx = click.Context(cli)
    assert "remove" not in cli.commands
    assert cli.get_command(ctx, "del") is None
    assert cli.get_command(ctx, "rm") is rm


# B10


@pytest.mark.spec("B10")
def test_re_adding_same_command_does_not_raise(runner):
    @click.group()
    def cli():
        pass

    @cli.command(aliases=["rm", "del"])
    def remove():
        click.echo("removed")

    cli.add_command(remove)
    ctx = click.Context(cli)
    assert cli.get_command(ctx, "rm") is remove
    assert cli.get_command(ctx, "del") is remove
    assert cli.list_commands(ctx) == ["remove"]
    result = runner.invoke(cli, ["rm"])
    assert result.exit_code == 0
    assert result.output == "removed\n"


# B11


@pytest.mark.spec("B11")
def test_registered_name_used_for_alias_invocation(runner):
    @click.command("remove", aliases=["rm"])
    @click.pass_context
    def remove(ctx):
        """Remove files."""
        click.echo(ctx.info_name)

    cli = click.Group("cli")
    cli.add_command(remove, name="delete")
    result = runner.invoke(cli, ["rm"])
    assert result.exit_code == 0, result.output
    assert result.output == "delete\n"


@pytest.mark.spec("B11")
def test_registered_name_used_in_group_help(runner):
    @click.command("remove", aliases=["rm"])
    def remove():
        """Remove files."""

    cli = click.Group("cli")
    cli.add_command(remove, name="delete")
    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    rows = command_rows(result.output)
    assert len(rows) == 1
    first_col, help_text = rows[0]
    match = re.fullmatch(r"(\S+) \((.*)\)", first_col)
    assert match is not None, first_col
    assert match.group(1) == "delete"
    assert match.group(2) == "rm"
    assert help_text == "Remove files."


@pytest.mark.spec("B11")
def test_registered_name_used_in_clash_message():
    cli = click.Group("cli")
    cli.add_command(click.Command("rm"))
    with pytest.raises(ValueError) as excinfo:
        cli.add_command(click.Command("remove", aliases=["rm"]), name="delete")
    assert (
        str(excinfo.value)
        == "Alias 'rm' of command 'delete' conflicts with an existing command or alias."
    )


# B12


@pytest.mark.spec("B12")
def test_same_command_in_two_groups(runner):
    cmd = click.Command("remove", aliases=["rm"], callback=lambda: click.echo("ok"))
    first = click.Group("first")
    second = click.Group("second")
    first.add_command(cmd)
    second.add_command(cmd)
    r1 = runner.invoke(first, ["rm"])
    r2 = runner.invoke(second, ["rm"])
    assert r1.exit_code == 0, r1.output
    assert r2.exit_code == 0, r2.output
    assert r1.output == "ok\n"
    assert r2.output == "ok\n"


@pytest.mark.spec("B12")
def test_direct_command_invocation_ignores_aliases(runner):
    @click.command(aliases=["rm"])
    @click.pass_context
    def remove(ctx):
        click.echo(ctx.info_name)

    result = runner.invoke(remove, [])
    assert result.exit_code == 0, result.output
    assert result.output == "remove\n"
    extra = runner.invoke(remove, ["rm"])
    assert extra.exit_code == 2


@pytest.mark.spec("B12")
def test_nested_group_alias(runner):
    @click.group()
    def cli():
        pass

    @cli.group(aliases=["r"])
    @click.pass_context
    def repo(ctx):
        click.echo(ctx.info_name)

    @repo.command()
    @click.pass_context
    def sub(ctx):
        click.echo(ctx.parent.info_name + ":" + ctx.info_name)

    result = runner.invoke(cli, ["r", "sub"])
    assert result.exit_code == 0, result.output
    assert result.output == "repo\nrepo:sub\n"


# B13


@pytest.mark.spec("B13")
def test_real_command_name_beats_alias(runner):
    cli = click.Group("cli")
    remove = click.Command(
        "remove", aliases=["rm", "del"], callback=lambda: click.echo("remove")
    )
    cli.add_command(remove)
    real_rm = click.Command("rm", callback=lambda: click.echo("real"))
    cli.add_command(real_rm)
    ctx = click.Context(cli)
    assert cli.get_command(ctx, "rm") is real_rm
    assert cli.get_command(ctx, "del") is remove
    result = runner.invoke(cli, ["rm"])
    assert result.exit_code == 0, result.output
    assert result.output == "real\n"


# B14


@pytest.mark.spec("B14")
def test_alias_after_token_normalize(runner):
    @click.group(context_settings={"token_normalize_func": str.lower})
    def cli():
        pass

    @cli.command(aliases=["rm"])
    @click.pass_context
    def remove(ctx):
        click.echo(ctx.info_name)

    result = runner.invoke(cli, ["RM"])
    assert result.exit_code == 0, result.output
    assert result.output == "remove\n"


# B15


@pytest.mark.spec("B15")
def test_unknown_command_suggests_alias(runner):
    cli = make_remove_cli(["rm"])
    result = runner.invoke(cli, ["rmm"])
    assert result.exit_code == 2
    assert "No such command" in result.output
    assert "'rmm'" in result.output
    assert "rm" in result.output.replace("rmm", "")


@pytest.mark.spec("B15")
def test_no_such_command_possibilities_include_alias(runner):
    cli = make_remove_cli(["rm"])
    result = runner.invoke(cli, ["rmm"], standalone_mode=False)
    assert isinstance(result.exception, click.exceptions.NoSuchCommand)
    assert "rm" in result.exception.possibilities


@pytest.mark.spec("B15")
def test_chain_mode_aliases(runner):
    @click.group(chain=True)
    def cli():
        pass

    @cli.command(aliases=["rm"])
    @click.pass_context
    def remove(ctx):
        click.echo(ctx.info_name)

    @cli.command("list", aliases=["ls"])
    @click.pass_context
    def list_cmd(ctx):
        click.echo(ctx.info_name)

    result = runner.invoke(cli, ["rm", "ls"])
    assert result.exit_code == 0, result.output
    assert result.output == "remove\nlist\n"
