# Command aliases for click groups

Many command-line tools accept short alternate names for commands, such as git's `ci` or `co`. Today click users have to subclass `click.Group` to get this. Built-in aliases remove that boilerplate. They also make help output and "did you mean" suggestions handle aliases the same way everywhere.

## API

- `click.Command(name, ..., aliases=None)` takes a new keyword argument, `aliases`. It is a sequence of alternate names. `click.Group` accepts the same keyword because it is a command.
- The decorators accept `aliases` and pass it through to the command:
  - `@click.command(aliases=['rm'])`
  - `@click.group(aliases=['x'])`
  - `@group.command(aliases=['rm', 'del'])`
  - `@group.group(aliases=['r'])`
- `click.Command.aliases` is a `tuple[str, ...]`. It holds the aliases in the order given and is the empty tuple `()` by default.
- `click.Group.add_command(cmd, name=None)` registers the command under its registered name. The registered name is `name` if given, otherwise `cmd.name`. It also registers every entry of `cmd.aliases` as an alternate name for that registered name. It raises `ValueError` if an alias clashes with something already in the group.
- `click.Group.get_command(ctx, 'rm')` returns the command that was registered with alias `'rm'`.

Example:

```
@click.group()
def cli():
    pass

@cli.command(aliases=["rm", "del"])
@click.option("--force", is_flag=True)
@click.argument("path")
def remove(force, path):
    """Remove a file."""
```

## Behaviour

**Storing aliases**

- `click.Command('remove', aliases=['rm', 'del']).aliases` is `('rm', 'del')`. It is a tuple and keeps the given order.
- `click.Command('remove').aliases` is `()`, and so is `click.Command('remove', aliases=[]).aliases`.
- `@click.command(aliases=['rm'])` sets `.aliases` to `('rm',)`.
- `click.Group('g', aliases=['x'])` sets `.aliases` to `('x',)`.

**Registration and lookup**

- Suppose `@cli.command(aliases=['rm', 'del'])` registers a command `remove` on group `cli`.
  - `cli.get_command(ctx, 'rm')` returns the same object as `cli.get_command(ctx, 'remove')`. The same holds for `'del'`.
  - `cli.list_commands(ctx)` still returns `['remove']`.
  - Neither `'rm'` nor `'del'` is a key of `cli.commands`. That mapping contains only registered names.
- Only `add_command` registers aliases. This includes the `@group.command` and `@group.group` decorators, which call it.
- Aliases are registered under the registered name. For example, `group.add_command(cmd, name='delete')` for a command with `name='remove'` and `aliases=['rm']` makes `rm` resolve to it as `delete`.

**Invoking through an alias**

Typing an alias behaves exactly as if the user had typed the registered name.

- `CliRunner().invoke(cli, ['rm', '--force', 'a.txt'])` runs the `remove` callback with the parsed option and argument values and exits with code 0.
  - Inside the callback, `ctx.info_name == 'remove'` and `ctx.parent.invoked_subcommand == 'remove'`.
  - A callback that prints `ctx.info_name + ' ' + ctx.parent.invoked_subcommand` outputs exactly `remove remove` followed by a newline.
- `CliRunner().invoke(cli, ['rm', '--help'])` exits with code 0 and prints `Usage: cli remove [OPTIONS]`. The alias never appears in the usage line, because the command path uses the registered name.
- When registered under a different name with `add_command(cmd, name='delete')`, `cli rm` runs the command with `ctx.info_name == 'delete'`.
- Nested groups work the same way. A group registered with `@cli.group(aliases=['r'])` is invoked by `cli r sub`, and the nested group's `ctx.info_name` is its registered name.
- In a group with `chain=True`, `cli rm ls` runs both commands in order. Here `rm` is an alias of `remove` and `ls` is an alias of `list`. Their `ctx.info_name` values are `'remove'` and `'list'`.

**Token normalization**

- Aliases are resolved after the group's `token_normalize_func` is applied.
- For example, with `context_settings={'token_normalize_func': str.lower}` on the group, `cli RM` runs `remove`, exits with code 0, and has `ctx.info_name == 'remove'`.

**Aliases belong to each group**

- The same command object, with `aliases=['rm']`, can be added to two different groups. `rm` then invokes it through either group.
- Invoking a command directly, outside any group, ignores `aliases`.

**Help output**

- In `cli --help`, an aliased command has exactly one row in the Commands section.
  - The row starts with `remove (rm, del)`: the registered name, a space, then the aliases in the given order, separated by `, ` and wrapped in parentheses.
  - The command's short help appears on the same line.
  - No row has a first column of just `rm` or `del`.
- With `add_command(cmd, name='delete')` and `aliases=['rm']`, the row shows `delete (rm)`.
- A command without aliases is listed by its bare name, with no parentheses.
- If no registered command in a group has aliases, the group's `--help` output is byte-for-byte identical to the output before this feature.
- A command with `hidden=True` and `aliases=['rm']` has no row in group help. Neither `remove` nor `rm` appears in the Commands section. It can still be invoked as `cli rm`, which exits with code 0.

**Conflicts**

`add_command` raises `ValueError` (see Messages) in these cases:

- One of the command's aliases equals the name of a command already in the group.
- One of the command's aliases equals an alias already registered in the group for a different registered name.

The message names the registered name, not necessarily `cmd.name`. Examples:

- Adding `remove` with `aliases=['rm']` when a command named `rm` already exists gives `Alias 'rm' of command 'remove' conflicts with an existing command or alias.`
- Adding `delete` with `aliases=['rm']` after `remove` with `aliases=['rm']` gives `Alias 'rm' of command 'delete' conflicts with an existing command or alias.`
- Adding a command named `remove` with `name='delete'` and `aliases=['rm']` when `rm` is taken gives `Alias 'rm' of command 'delete' conflicts with an existing command or alias.`

When this error is raised, the group is left unchanged:

- The rejected command's registered name is not added to `group.commands`.
- None of its aliases resolve through `get_command`, unless they already resolved to another command before the call.

Calling `group.add_command(cmd)` a second time with the same command and the same name does not raise. Afterwards its aliases still resolve to that command.

**Real names take precedence**

- Lookup checks real command names before aliases.
- Suppose `'rm'` is already an alias of `remove`, and a command literally named `rm` is later added to the group. No error is raised, and `get_command(ctx, 'rm')` returns the command named `rm`.

**Suggestions for unknown commands**

Unknown command names are also compared against aliases when building "did you mean" suggestions.

- `CliRunner().invoke(cli, ['rmm'])` exits with code 2. Its output contains `No such command 'rmm'.` and also mentions `rm`.
- With `standalone_mode=False`, `result.exception` is a `click.exceptions.NoSuchCommand`, and `'rm'` is in its `possibilities`.

## Messages

The clash error raised by `add_command`:

    Alias {alias!r} of command {name!r} conflicts with an existing command or alias.

- `{alias!r}` is the repr of the conflicting alias, for example `'rm'`.
- `{name!r}` is the repr of the registered name of the command being added. This is the `name` argument to `add_command` if given, otherwise `cmd.name`.

## Examples

| Setup | Input | Result |
|---|---|---|
| `remove` with `aliases=['rm', 'del']` on `cli` | `cli rm --force a.txt` | runs `remove`, exit 0, `ctx.info_name == 'remove'` |
| same | `cli rm --help` | exit 0, output contains `Usage: cli remove [OPTIONS]` |
| same | `cli --help` | one row starting `remove (rm, del)` with short help |
| same | `cli rmm` | exit 2, `No such command 'rmm'.`, suggests `rm` |
| same | `cli.list_commands(ctx)` | `['remove']` |
| same, group has `token_normalize_func=str.lower` | `cli RM` | runs `remove`, exit 0 |
| `add_command(cmd, name='delete')`, `cmd.aliases == ('rm',)` | `cli rm` | runs it with `ctx.info_name == 'delete'`, help shows `delete (rm)` |
| `remove` with `aliases=['rm']` exists | add `delete` with `aliases=['rm']` | `ValueError: Alias 'rm' of command 'delete' conflicts with an existing command or alias.` |
| `click.Command('remove')` | `.aliases` | `()` |

## Out of scope

The following are not part of this change:

- `Command.to_info_dict` and `Group.to_info_dict` output stays the same, and aliases are not added to any info dict.
- Shell completion still offers only the names from `list_commands`, not aliases.
- Commands passed through the `Group(commands=...)` constructor argument do not get their aliases registered. Only `add_command` and the decorators that call it register aliases.
- `CommandCollection` gets no special alias handling.
- Alias values are not validated. This covers type checks, empty strings, an alias equal to the command's own name, and duplicates within one list.
- No error is raised when a later command's name equals an existing alias.
- Aliases cannot be removed or unregistered.
- Parameter-level features (envvar, default, prompt, multiple, nargs, show_default) are unchanged.
