# Named option groups in help output

A command with dozens of options prints one long, flat `Options:` list that is hard to scan. Today, grouping related flags (as argparse argument groups do) means overriding `Command.format_options` in a subclass. This feature adds a per-option `help_group` string so click renders headed sections itself, and the default output does not change.

## API

- `click.Option(param_decls, ..., help_group=None)`: a new keyword argument.
- `@click.option("--host", help_group="Network")`: the decorator accepts and forwards the same argument.
- `Option.help_group`: a new attribute. It is `None` by default; otherwise it holds the given string.
- `Option.to_info_dict()`: gains a `"help_group"` key only when `help_group` is not `None`.

```python
@click.command()
@click.option("--host", help="Server host.", help_group="Network")
@click.option("--port", type=int, help="Server port.", help_group="Network")
@click.option("--verbose", is_flag=True, help="Chatty output.")
def cli(host, port, verbose):
    ...
```

The documentation should describe the parameter as follows. Options that share the same `help_group` string are listed under a heading of that name. Options without a group stay in `Options:`, which is always shown first. Group sections follow in order of first appearance, and each section aligns its own columns. Hidden options are never listed. The group affects display only. Mark the feature `versionadded:: 8.5.1`.

## Behaviour

**Attribute and validation**

- If `help_group` is not given, `Option.help_group` is `None`. Otherwise it is the given string, so `click.Option(["--host"], help_group="Network").help_group == "Network"`.
- If `help_group` is neither `None` nor a `str` (for example `help_group=5`), constructing the option raises `TypeError` with the message `'help_group' must be a string or None, got int.`
- If `help_group=""`, constructing the option raises `ValueError` with the message `'help_group' must not be an empty string.`

**Help rendering**

- An option with `help_group="Network"` appears under a heading line `Network:`. Its help record is indented two spaces below that heading, for example `  --host TEXT  Host.`. The record does not appear in the `Options:` section.
- Options without a `help_group` are listed in the default `Options:` section. This includes the automatic `--help` option.
- The `Options:` section is written before every named group section, so `out.index("Options:") < out.index("Network:")`.
- Group sections appear in the order their group name first occurs among the command's parameters, following `Command.get_params` order.
- Within a section, options keep that same relative order.
  - Example parameters: `--host` (Network), `--verbose` (no group), `--port` (Network), `--user` (Auth).
  - Result: `Network:` comes before `Auth:`, and `--host` comes before `--port` inside `Network:`.
- All options sharing a `help_group` string go into a single section, even when other options sit between them in declaration order. The heading appears exactly once, so `out.count("Network:") == 1`.
- A hidden option (`hidden=True`) with a `help_group` is not listed anywhere.
- If every option in a group is hidden, that group's heading is not written at all. For example, `"Hidden:" not in out`.
- If every visible option has a `help_group` and the command uses `add_help_option=False`, no `Options:` heading is written. Only the named sections appear.
- Each section aligns its first column on its own, as `HelpFormatter.write_dl` does over that section's rows only.
  - In a group whose only option is `--a`, the help text starts at column `2 + len("--a") + 2` (column 7).
  - This holds however long the options in other sections are.
- Help extras still appear in grouped records. With `show_default=True`, `default=8080` and `envvar="PORT"`, the record under `Network:` contains `[env var: PORT; default: 8080]`.
- In a `click.Group`, all option sections (`Options:` first, then the named groups) come before the `Commands:` section, so `out.index("Network:") < out.index("Commands:")`.
- When no option on a command sets `help_group`, the `--help` output is identical, character for character, to the current output. For a command with `--host` (help `h`) and a hidden `--debug`, the options part is still:
  `Options:\n  --host TEXT  h\n  --help       Show this message and exit.`

**Info dict**

- `Option.to_info_dict()` includes `"help_group": <string>` when `help_group` is not `None`.
- When `help_group` is `None`, the key is absent (`"help_group" not in opt.to_info_dict()`), so the existing dict is unchanged.

**No effect on processing**

- `help_group` does not change parsing, defaults, envvar lookup, prompting, `multiple` or `nargs`.
- Invoking a command with `["--host", "x"]` passes `host="x"` to the callback, and the exit code is 0.

## Messages

    {help_group}:
    'help_group' must be a string or None, got {type_name}.
    'help_group' must not be an empty string.

- In the section heading, `{help_group}` is the group name, printed verbatim.
- `{type_name}` is the type name of the rejected value, for example `int`.

## Examples

| Input | Result |
|---|---|
| `click.Option(["--host"]).help_group` | `None` |
| `click.Option(["--host"], help_group="Network").help_group` | `"Network"` |
| `click.Option(["--host"], help_group=5)` | `TypeError: 'help_group' must be a string or None, got int.` |
| `click.Option(["--host"], help_group="")` | `ValueError: 'help_group' must not be an empty string.` |
| `--host` (Network), `--verbose`, `--port` (Network), `--user` (Auth) | `Options:` (`--verbose`, `--help`), then `Network:` (`--host`, `--port`), then `Auth:` (`--user`) |
| `--secret` with `hidden=True, help_group="Hidden"` as the only option in its group | No `Hidden:` heading, and `--secret` is not listed |
| `click.Option(["--host"]).to_info_dict()` | No `"help_group"` key |

## Out of scope

The following are not part of this change:

- `help_group` on `click.Argument` or the base `click.Parameter`. `Argument` does not accept it.
- Translating group names. Names are printed verbatim.
- Merging a group named `Options` into the default section.
- Any group ordering other than first appearance.
- Group-level descriptions and nested groups.
- Changes to shell completion output.
- Sharing column width across sections.
- Changes to the `--help` option itself or to the `Commands:` section.
