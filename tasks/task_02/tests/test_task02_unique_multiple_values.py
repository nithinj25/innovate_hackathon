import re

import pytest

import click
from click.testing import CliRunner


UNIQUE_ERROR = "'unique' is only valid with 'multiple' or nargs=-1."


def _run(cmd, args=None, **kwargs):
    runner = CliRunner()
    return runner.invoke(cmd, args or [], standalone_mode=False, **kwargs)


def _run_standalone(cmd, args=None, **kwargs):
    runner = CliRunner()
    return runner.invoke(cmd, args or [], **kwargs)


@pytest.mark.spec("B1")
def test_multiple_option_removes_duplicates_in_output():
    @click.command()
    @click.option("--tag", multiple=True, unique=True)
    def cli(tag):
        click.echo(repr(tag))

    result = _run_standalone(cli, ["--tag", "a", "--tag", "b", "--tag", "a"])
    assert result.exit_code == 0, result.output
    assert result.output == "('a', 'b')\n"


@pytest.mark.spec("B1")
def test_multiple_option_unique_return_value_is_tuple():
    @click.command()
    @click.option("--tag", multiple=True, unique=True)
    def cli(tag):
        return tag

    result = _run(cli, ["--tag", "a", "--tag", "b", "--tag", "a"])
    assert result.exception is None
    assert isinstance(result.return_value, tuple)
    assert result.return_value == ("a", "b")


@pytest.mark.spec("B2")
def test_variadic_argument_keeps_first_occurrence_order():
    @click.command()
    @click.argument("files", nargs=-1, unique=True)
    def cli(files):
        return files

    result = _run(cli, ["x", "y", "x", "z", "y"])
    assert result.exception is None
    assert result.return_value == ("x", "y", "z")


@pytest.mark.spec("B2")
def test_variadic_argument_order_not_sorted():
    @click.command()
    @click.argument("files", nargs=-1, unique=True)
    def cli(files):
        return files

    result = _run(cli, ["c", "a", "b", "a", "c"])
    assert result.exception is None
    assert result.return_value == ("c", "a", "b")


@pytest.mark.spec("B2")
def test_argument_process_value_deduplicates_directly():
    ctx = click.Context(click.Command("cli"))
    argument = click.Argument(["files"], nargs=-1, unique=True)
    value = argument.process_value(ctx, ["x", "x", "y", "x"])
    assert value == ("x", "y")
    assert isinstance(value, tuple)


@pytest.mark.spec("B3")
def test_default_unique_false_keeps_duplicates():
    @click.command()
    @click.option("--tag", multiple=True)
    def cli(tag):
        return tag

    result = _run(cli, ["--tag", "a", "--tag", "b", "--tag", "a"])
    assert result.exception is None
    assert result.return_value == ("a", "b", "a")


@pytest.mark.spec("B3")
def test_unique_attribute_values():
    assert click.Option(["--tag"], multiple=True).unique is False
    assert click.Argument(["files"], nargs=-1).unique is False
    assert click.Option(["--tag"], multiple=True, unique=True).unique is True
    assert click.Argument(["files"], nargs=-1, unique=True).unique is True


@pytest.mark.spec("B4")
def test_duplicates_removed_after_type_conversion():
    @click.command()
    @click.option("--n", type=int, multiple=True, unique=True)
    def cli(n):
        return n

    result = _run(cli, ["--n", "1", "--n", "01", "--n", "2"])
    assert result.exception is None
    assert result.return_value == (1, 2)


@pytest.mark.spec("B5")
def test_multiple_nargs_two_compares_whole_tuples():
    @click.command()
    @click.option("--pt", type=int, nargs=2, multiple=True, unique=True)
    def cli(pt):
        return pt

    result = _run(cli, ["--pt", "1", "2", "--pt", "1", "2", "--pt", "2", "1"])
    assert result.exception is None
    assert result.return_value == ((1, 2), (2, 1))


@pytest.mark.spec("B6")
def test_default_is_deduplicated():
    @click.command()
    @click.option("--tag", multiple=True, unique=True, default=("a", "b", "a"))
    def cli(tag):
        return tag

    result = _run(cli, [])
    assert result.exception is None
    assert result.return_value == ("a", "b")


@pytest.mark.spec("B6")
def test_default_is_deduplicated_after_conversion():
    @click.command()
    @click.option("--n", type=int, multiple=True, unique=True, default=("1", "01"))
    def cli(n):
        return n

    result = _run(cli, [])
    assert result.exception is None
    assert result.return_value == (1,)


@pytest.mark.spec("B7")
def test_envvar_is_deduplicated():
    @click.command()
    @click.option("--tag", multiple=True, unique=True, envvar="TAGS")
    def cli(tag):
        return tag

    result = _run(cli, [], env={"TAGS": "a b a"})
    assert result.exception is None
    assert result.return_value == ("a", "b")


@pytest.mark.spec("B7")
def test_envvar_variadic_argument_is_deduplicated():
    @click.command()
    @click.argument("files", nargs=-1, unique=True, envvar="FILES")
    def cli(files):
        return files

    result = _run(cli, [], env={"FILES": "x y x"})
    assert result.exception is None
    assert result.return_value == ("x", "y")


@pytest.mark.spec("B8")
def test_callback_receives_deduplicated_tuple():
    seen = []

    def callback(ctx, param, value):
        seen.append(value)
        return value + ("end",)

    @click.command()
    @click.option("--tag", multiple=True, unique=True, callback=callback)
    def cli(tag):
        return tag

    result = _run(cli, ["--tag", "a", "--tag", "a"])
    assert result.exception is None
    assert seen == [("a",)]
    assert result.return_value == ("a", "end")


@pytest.mark.spec("B9")
def test_empty_variadic_argument_gives_empty_tuple():
    @click.command()
    @click.argument("files", nargs=-1, unique=True)
    def cli(files):
        return files

    result = _run(cli, [])
    assert result.exception is None
    assert result.return_value == ()


@pytest.mark.spec("B9")
def test_required_variadic_argument_missing():
    @click.command()
    @click.argument("files", nargs=-1, unique=True, required=True)
    def cli(files):
        click.echo(repr(files))

    result = _run_standalone(cli, [])
    assert result.exit_code == 2
    assert "Missing argument" in result.output


@pytest.mark.spec("B9")
def test_required_variadic_argument_with_duplicates():
    @click.command()
    @click.argument("files", nargs=-1, unique=True, required=True)
    def cli(files):
        return files

    result = _run(cli, ["x", "x"])
    assert result.exception is None
    assert result.return_value == ("x",)


@pytest.mark.spec("B9")
def test_required_multiple_option_with_duplicates():
    @click.command()
    @click.option("--tag", multiple=True, unique=True, required=True)
    def cli(tag):
        return tag

    result = _run(cli, ["--tag", "a", "--tag", "a"])
    assert result.exception is None
    assert result.return_value == ("a",)


@pytest.mark.spec("B10")
def test_unhashable_values_compared_by_equality():
    @click.command()
    @click.option("--x", type=lambda s: s.split(","), multiple=True, unique=True)
    def cli(x):
        return x

    result = _run(cli, ["--x", "a,b", "--x", "a,b", "--x", "c"])
    assert result.exception is None
    assert result.return_value == (["a", "b"], ["c"])
    assert isinstance(result.return_value, tuple)


@pytest.mark.spec("B11")
def test_conversion_error_still_reported():
    @click.command()
    @click.option("--n", type=int, multiple=True, unique=True)
    def cli(n):
        click.echo(repr(n))

    result = _run_standalone(cli, ["--n", "1", "--n", "x"])
    assert result.exit_code == 2
    assert "Invalid value for" in result.output


@pytest.mark.spec("B12")
@pytest.mark.parametrize(
    ("kind", "decls", "kwargs"),
    [
        ("option", ["--name"], {}),
        ("option", ["--p"], {"nargs": 2}),
        ("argument", ["name"], {}),
        ("argument", ["pair"], {"nargs": 2}),
    ],
    ids=["option-plain", "option-nargs2", "argument-plain", "argument-nargs2"],
)
def test_unique_without_multiple_raises_type_error(kind, decls, kwargs):
    cls = click.Option if kind == "option" else click.Argument

    with pytest.raises(TypeError) as exc_info:
        cls(decls, unique=True, **kwargs)

    assert str(exc_info.value) == UNIQUE_ERROR


@pytest.mark.spec("B12")
def test_unique_without_multiple_raises_at_decoration_time():
    with pytest.raises(TypeError, match=re.escape(UNIQUE_ERROR)):

        @click.command()
        @click.option("--name", unique=True)
        def cli(name):
            pass


@pytest.mark.spec("B13")
def test_explicit_unique_false_is_accepted():
    option = click.Option(["--name"], unique=False)
    argument = click.Argument(["name"], unique=False)
    assert option.unique is False
    assert argument.unique is False


@pytest.mark.spec("B13")
def test_explicit_unique_false_behaves_as_today():
    @click.command()
    @click.option("--name", unique=False, default="d")
    @click.option("--tag", multiple=True, unique=False)
    @click.argument("files", nargs=-1, unique=False)
    def cli(name, tag, files):
        return name, tag, files

    result = _run(cli, ["--tag", "a", "--tag", "a", "x", "x"])
    assert result.exception is None
    assert result.return_value == ("d", ("a", "a"), ("x", "x"))


@pytest.mark.spec("B14")
def test_info_dict_contains_unique_when_true():
    option = click.Option(["--tag"], multiple=True, unique=True)
    argument = click.Argument(["files"], nargs=-1, unique=True)
    assert option.to_info_dict()["unique"] is True
    assert argument.to_info_dict()["unique"] is True


@pytest.mark.spec("B14")
def test_info_dict_unchanged_when_unique_false():
    plain = click.Option(["--tag"], multiple=True)
    explicit = click.Option(["--tag"], multiple=True, unique=False)
    plain_arg = click.Argument(["files"], nargs=-1)

    assert "unique" not in plain.to_info_dict()
    assert "unique" not in explicit.to_info_dict()
    assert "unique" not in plain_arg.to_info_dict()
    assert explicit.to_info_dict() == plain.to_info_dict()


@pytest.mark.spec("B14")
def test_info_dict_only_adds_unique_key():
    unique_info = click.Option(["--tag"], multiple=True, unique=True).to_info_dict()
    plain_info = click.Option(["--tag"], multiple=True).to_info_dict()
    unique_info.pop("unique")
    assert unique_info == plain_info


@pytest.mark.spec("B15")
@pytest.mark.parametrize(
    "extra",
    [{}, {"show_default": True, "default": ("a", "a")}],
    ids=["plain", "show-default"],
)
def test_help_output_unchanged(extra):
    @click.command("cli")
    @click.option("--tag", multiple=True, unique=True, help="Tags.", **extra)
    def with_unique(tag):
        """Command help."""

    @click.command("cli")
    @click.option("--tag", multiple=True, help="Tags.", **extra)
    def without_unique(tag):
        """Command help."""

    runner = CliRunner()
    result_unique = runner.invoke(with_unique, ["--help"], prog_name="cli")
    result_plain = runner.invoke(without_unique, ["--help"], prog_name="cli")

    assert result_unique.exit_code == 0, result_unique.output
    assert result_plain.exit_code == 0, result_plain.output
    assert "--tag" in result_unique.output
    assert result_unique.output == result_plain.output
