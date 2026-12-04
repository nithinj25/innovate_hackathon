import os
import pathlib

import pytest

import click
import click.testing


def _make_cli(**option_kwargs):
    @click.command()
    @click.option("--cfg", **option_kwargs)
    def cli(cfg):
        click.echo(f"cfg={cfg!r}")

    return cli


# B1


@pytest.mark.spec("B1")
def test_extensions_attribute_stored_as_tuple():
    path_type = click.Path(extensions=(".json", ".yaml"))
    assert path_type.extensions == (".json", ".yaml")
    assert isinstance(path_type.extensions, tuple)


@pytest.mark.spec("B1")
def test_extensions_list_converted_to_tuple_preserving_order_and_case():
    path_type = click.Path(extensions=[".YAML", ".json", ".Tar.Gz"])
    assert path_type.extensions == (".YAML", ".json", ".Tar.Gz")
    assert isinstance(path_type.extensions, tuple)


@pytest.mark.spec("B1")
def test_extensions_default_is_none():
    assert click.Path().extensions is None


# B2


@pytest.mark.spec("B2")
@pytest.mark.parametrize(
    "value",
    ["cfg.JSON", "cfg.json", "dump.tar.gz", "DUMP.TAR.GZ", "cfg.Json"],
)
def test_matching_extension_returns_value_unchanged(tmp_path, monkeypatch, value):
    monkeypatch.chdir(tmp_path)
    path_type = click.Path(dir_okay=False, extensions=(".json", ".tar.gz"))
    assert path_type.convert(value, None, None) == value


@pytest.mark.spec("B2")
def test_uppercase_listed_extension_accepts_lowercase_value(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    path_type = click.Path(extensions=(".JSON",))
    assert path_type.convert("cfg.json", None, None) == "cfg.json"


@pytest.mark.spec("B2")
def test_bytes_value_with_matching_extension_accepted(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    path_type = click.Path(extensions=(".json",))
    assert path_type.convert(b"cfg.JSON", None, None) == b"cfg.JSON"


@pytest.mark.spec("B2")
def test_existing_file_with_matching_extension_accepted(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "cfg.json").write_text("{}")
    path_type = click.Path(exists=True, dir_okay=False, extensions=(".json",))
    assert path_type.convert("cfg.json", None, None) == "cfg.json"


# B3


@pytest.mark.spec("B3")
def test_rejected_extension_message_file():
    path_type = click.Path(dir_okay=False, extensions=(".json", ".tar.gz"))
    with pytest.raises(click.BadParameter) as exc_info:
        path_type.convert("cfg.txt", None, None)

    expected = "File 'cfg.txt' does not have an allowed extension: '.json', '.tar.gz'."
    assert exc_info.value.message == expected
    assert str(exc_info.value) == expected


@pytest.mark.spec("B3")
def test_rejected_message_uses_configured_case():
    path_type = click.Path(extensions=(".JSON", ".Yaml"))
    with pytest.raises(click.BadParameter) as exc_info:
        path_type.convert("a.txt", None, None)

    assert (
        exc_info.value.message
        == "Path 'a.txt' does not have an allowed extension: '.JSON', '.Yaml'."
    )


@pytest.mark.spec("B3")
def test_rejected_bytes_value_formatted_filename():
    path_type = click.Path(extensions=(".json",))
    with pytest.raises(click.BadParameter) as exc_info:
        path_type.convert(b"a.txt", None, None)

    assert (
        exc_info.value.message
        == "Path 'a.txt' does not have an allowed extension: '.json'."
    )


# B4


@pytest.mark.spec("B4")
def test_rejected_message_path_prefix():
    with pytest.raises(click.BadParameter) as exc_info:
        click.Path(extensions=(".json",)).convert("a.txt", None, None)

    assert (
        exc_info.value.message
        == "Path 'a.txt' does not have an allowed extension: '.json'."
    )


@pytest.mark.spec("B4")
def test_rejected_message_directory_prefix():
    path_type = click.Path(file_okay=False, extensions=(".d",))
    with pytest.raises(click.BadParameter) as exc_info:
        path_type.convert("conf.txt", None, None)

    assert (
        exc_info.value.message
        == "Directory 'conf.txt' does not have an allowed extension: '.d'."
    )


# B5


@pytest.mark.spec("B5")
def test_extension_check_runs_before_exists_check(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    path_type = click.Path(exists=True, extensions=(".json",))
    with pytest.raises(click.BadParameter) as exc_info:
        path_type.convert("missing.txt", None, None)

    assert (
        exc_info.value.message
        == "Path 'missing.txt' does not have an allowed extension: '.json'."
    )
    assert "exist" not in exc_info.value.message


@pytest.mark.spec("B5")
def test_passing_extension_still_checks_exists(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    with pytest.raises(click.BadParameter) as plain_info:
        click.Path(exists=True).convert("missing.json", None, None)

    with pytest.raises(click.BadParameter) as ext_info:
        click.Path(exists=True, extensions=(".json",)).convert(
            "missing.json", None, None
        )

    assert ext_info.value.message == plain_info.value.message
    assert "'missing.json'" in ext_info.value.message
    assert "not exist." in ext_info.value.message


@pytest.mark.spec("B5")
def test_passing_extension_still_checks_dir_okay(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data.json").mkdir()

    with pytest.raises(click.BadParameter) as plain_info:
        click.Path(dir_okay=False).convert("data.json", None, None)

    with pytest.raises(click.BadParameter) as ext_info:
        click.Path(dir_okay=False, extensions=(".json",)).convert(
            "data.json", None, None
        )

    assert ext_info.value.message == plain_info.value.message


@pytest.mark.spec("B5")
def test_extension_check_uses_value_before_resolve_path(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    path_type = click.Path(resolve_path=True, extensions=(".json",))
    with pytest.raises(click.BadParameter) as exc_info:
        path_type.convert("a.txt", None, None)

    assert (
        exc_info.value.message
        == "Path 'a.txt' does not have an allowed extension: '.json'."
    )


@pytest.mark.spec("B5")
def test_resolve_path_applied_after_accepting(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    path_type = click.Path(resolve_path=True, extensions=(".json",))
    rv = path_type.convert("cfg.json", None, None)
    assert os.path.isabs(rv)
    assert rv == os.path.realpath(os.path.join(os.getcwd(), "cfg.json"))


# B6


@pytest.mark.spec("B6")
@pytest.mark.parametrize(
    ("extensions", "value", "accepted"),
    [
        ((".tar.gz",), "a.tar.gz", True),
        ((".tar.gz",), "a.gz", False),
        ((".tar.gz",), "a.tar", False),
        ((".json",), "dir/sub/cfg.json", True),
        ((".json",), "cfg.json.bak", False),
        ((".json",), "cfgjson", False),
        ((".json",), ".json", True),
    ],
)
def test_plain_suffix_matching(tmp_path, monkeypatch, extensions, value, accepted):
    monkeypatch.chdir(tmp_path)
    path_type = click.Path(extensions=extensions)

    if accepted:
        assert path_type.convert(value, None, None) == value
    else:
        with pytest.raises(click.BadParameter) as exc_info:
            path_type.convert(value, None, None)

        assert exc_info.value.message == (
            f"Path {value!r} does not have an allowed extension: {extensions[0]!r}."
        )


# B7


@pytest.mark.spec("B7")
def test_allowed_dash_skips_extension_check():
    path_type = click.Path(allow_dash=True, extensions=(".json",))
    assert path_type.convert("-", None, None) == "-"


@pytest.mark.spec("B7")
def test_dash_rejected_without_allow_dash(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    path_type = click.Path(allow_dash=False, extensions=(".json",))
    with pytest.raises(click.BadParameter) as exc_info:
        path_type.convert("-", None, None)

    assert (
        exc_info.value.message
        == "Path '-' does not have an allowed extension: '.json'."
    )


@pytest.mark.spec("B7")
def test_dash_rejected_when_file_not_okay(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    path_type = click.Path(file_okay=False, allow_dash=True, extensions=(".d",))
    with pytest.raises(click.BadParameter) as exc_info:
        path_type.convert("-", None, None)

    assert (
        exc_info.value.message
        == "Directory '-' does not have an allowed extension: '.d'."
    )


# B8


@pytest.mark.spec("B8")
def test_extension_without_leading_dot_raises_value_error():
    with pytest.raises(ValueError) as exc_info:
        click.Path(extensions=("json",))

    assert str(exc_info.value) == "Extension 'json' must start with '.'."


@pytest.mark.spec("B8")
def test_second_extension_without_leading_dot_raises_value_error():
    with pytest.raises(ValueError) as exc_info:
        click.Path(extensions=(".json", "yaml"))

    assert str(exc_info.value) == "Extension 'yaml' must start with '.'."


@pytest.mark.spec("B8")
def test_empty_extensions_raises_value_error():
    with pytest.raises(ValueError) as exc_info:
        click.Path(extensions=())

    assert str(exc_info.value) == "'extensions' must not be empty."


# B9


@pytest.mark.spec("B9")
def test_path_type_applied_to_accepted_value(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    path_type = click.Path(path_type=pathlib.Path, extensions=(".json",))
    rv = path_type.convert("a.json", None, None)
    assert rv == pathlib.Path("a.json")
    assert isinstance(rv, pathlib.Path)


@pytest.mark.spec("B9")
def test_pathlib_value_checked_via_fsdecode():
    path_type = click.Path(extensions=(".json",))
    with pytest.raises(click.BadParameter) as exc_info:
        path_type.convert(pathlib.Path("a.txt"), None, None)

    assert (
        exc_info.value.message
        == "Path 'a.txt' does not have an allowed extension: '.json'."
    )


@pytest.mark.spec("B9")
def test_pathlib_value_with_matching_extension_accepted(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    path_type = click.Path(path_type=pathlib.Path, extensions=(".json",))
    assert path_type.convert(pathlib.Path("cfg.JSON"), None, None) == pathlib.Path(
        "cfg.JSON"
    )


# B10


@pytest.mark.spec("B10")
def test_cli_rejects_bad_extension(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    cli = _make_cli(type=click.Path(extensions=(".json",)))
    runner = click.testing.CliRunner()
    result = runner.invoke(cli, ["--cfg", "cfg.txt"])

    assert result.exit_code == 2
    assert "Invalid value for" in result.output
    assert "'--cfg'" in result.output
    assert (
        "Path 'cfg.txt' does not have an allowed extension: '.json'." in result.output
    )


@pytest.mark.spec("B10")
def test_cli_accepts_good_extension(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    cli = _make_cli(type=click.Path(extensions=(".json",)))
    runner = click.testing.CliRunner()
    result = runner.invoke(cli, ["--cfg", "cfg.json"])

    assert result.exit_code == 0
    assert "cfg='cfg.json'" in result.output


# B11


@pytest.mark.spec("B11")
def test_cli_multiple_checks_each_value(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    cli = _make_cli(type=click.Path(extensions=(".json",)), multiple=True)
    runner = click.testing.CliRunner()
    result = runner.invoke(cli, ["--cfg", "a.json", "--cfg", "b.txt"])

    assert result.exit_code == 2
    assert "Path 'b.txt' does not have an allowed extension: '.json'." in result.output


@pytest.mark.spec("B11")
def test_cli_multiple_all_valid(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    cli = _make_cli(type=click.Path(extensions=(".json",)), multiple=True)
    runner = click.testing.CliRunner()
    result = runner.invoke(cli, ["--cfg", "a.json", "--cfg", "b.JSON"])

    assert result.exit_code == 0
    assert "cfg=('a.json', 'b.JSON')" in result.output


@pytest.mark.spec("B11")
def test_cli_envvar_value_checked(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    cli = _make_cli(type=click.Path(extensions=(".json",)), envvar="CFG")
    runner = click.testing.CliRunner()
    result = runner.invoke(cli, [], env={"CFG": "b.txt"})

    assert result.exit_code == 2
    assert "Path 'b.txt' does not have an allowed extension: '.json'." in result.output


@pytest.mark.spec("B11")
def test_cli_envvar_value_accepted(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    cli = _make_cli(type=click.Path(extensions=(".json",)), envvar="CFG")
    runner = click.testing.CliRunner()
    result = runner.invoke(cli, [], env={"CFG": "b.json"})

    assert result.exit_code == 0
    assert "cfg='b.json'" in result.output


# B12


@pytest.mark.spec("B12")
def test_info_dict_includes_extensions():
    info = click.Path(dir_okay=False, extensions=(".json", ".tar.gz")).to_info_dict()
    assert info["extensions"] == (".json", ".tar.gz")
    assert info["param_type"] == "Path"
    assert info["name"] == "file"


@pytest.mark.spec("B12")
def test_info_dict_extensions_from_list_is_tuple():
    info = click.Path(extensions=[".yaml", ".JSON"]).to_info_dict()
    assert info["extensions"] == (".yaml", ".JSON")


@pytest.mark.spec("B12")
def test_info_dict_without_extensions_unchanged():
    info = click.Path().to_info_dict()
    assert "extensions" not in info
    assert info == {
        "exists": False,
        "file_okay": True,
        "dir_okay": True,
        "writable": False,
        "readable": True,
        "allow_dash": False,
        "param_type": "Path",
        "name": "path",
    }


# B13


@pytest.mark.spec("B13")
def test_no_extensions_accepts_any_value(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert click.Path().convert("a.txt", None, None) == "a.txt"
    assert click.Path().convert("noext", None, None) == "noext"


@pytest.mark.spec("B13")
def test_no_extensions_existing_error_message_unchanged(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(click.BadParameter) as exc_info:
        click.Path(exists=True).convert("missing.txt", None, None)

    message = exc_info.value.message
    assert message.startswith("Path 'missing.txt'")
    assert "not exist." in message
    assert "extension" not in message


@pytest.mark.spec("B13")
@pytest.mark.parametrize(
    ("file_okay", "dir_okay"),
    [(True, True), (True, False), (False, True)],
    ids=["path", "file", "directory"],
)
def test_shell_complete_unchanged_with_extensions(file_okay, dir_okay):
    plain = click.Path(file_okay=file_okay, dir_okay=dir_okay)
    with_ext = click.Path(
        file_okay=file_okay, dir_okay=dir_okay, extensions=(".json",)
    )

    plain_items = plain.shell_complete(None, None, "cf")
    ext_items = with_ext.shell_complete(None, None, "cf")

    assert len(ext_items) == len(plain_items)
    assert [(i.value, i.type, i.help) for i in ext_items] == [
        (i.value, i.type, i.help) for i in plain_items
    ]
