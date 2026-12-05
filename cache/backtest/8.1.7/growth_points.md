# Growth points

Mechanical extraction (no model). Score = weighted trend + interaction degree + evidence count; weights in config.yaml.

| heuristic | points |
|---|---|
| asymmetry | 7 |
| generalisation | 67 |
| composition_gap | 4 |
| stated_limitation | 23 |
| recipe | 4 |

## Top 20 overall (recipes excluded: they are a novelty risk list)

| score | heuristic | primary symbol | summary | trend | degree | evidence | first evidence |
|---|---|---|---|---|---|---|---|
| 0.806 | stated_limitation | `click.core.Context` | click.core.Context: Click (this currently only affects help | 0.94 | 85 | 2 | `src/click/core.py:192` Click (this currently only affects help<br>`src/click/core.py:209` and arguments cannot be mixed.  The |
| 0.593 | generalisation | `click.core.Context.__init__` | core.Context.__init__ hard-codes '--help', '-', '_' | 0.94 | 7 | 2 | `src/click/core.py:376` help_option_names = ["--help"]<br>`src/click/core.py:411` auto_envvar_prefix = auto_envvar_prefix.replace("-", "_") |
| 0.551 | generalisation | `click.termui.prompt` | termui.prompt hard-codes 'Repeat for confirmation', 'Error: The value you entered was invalid.', 'Error: {e.me | 0.61 | 15 | 4 | `src/click/termui.py:158` confirmation_prompt = _("Repeat for confirmation")<br>`src/click/termui.py:174` echo(_("Error: The value you entered was invalid."), err=err) |
| 0.539 | asymmetry | `click.core.Argument` | Argument lacks allow_from_autoenv, confirmation_prompt, count, flag_value, help, hidden that its siblings Opti | 0.44 | 5 | 14 | `src/click/core.py:2524` allow_from_autoenv: bool = True,<br>`src/click/core.py:2517` confirmation_prompt: t.Union[bool, str] = False, |
| 0.532 | stated_limitation | `click.core.BaseCommand` | click.core.BaseCommand: parts of Click take for granted, they are not supported for all | 0.56 | 22 | 2 | `src/click/core.py:844` parts of Click take for granted, they are not supported for all<br>`src/click/core.py:845` operations.  For instance, they cannot be used with the decorators |
| 0.525 | stated_limitation | `click.utils.echo` | click.utils.echo: *   On Windows 7 and below, there is a limitation where at most 64k | 0.44 | 34 | 2 | `docs/wincmd.rst:57` *   On Windows 7 and below, there is a limitation where at most 64k<br>`docs/wincmd.rst:60` wrappers that work around the limitation. |
| 0.511 | generalisation | `click.utils.echo` | utils.echo hard-codes '\n' | 0.44 | 34 | 1 | `src/click/utils.py:284` out += "\n" |
| 0.503 | generalisation | `click.core.Command.parse_args` | core.Command.parse_args hard-codes 'Got unexpected extra argument ({args})', 'Got unexpected extra arguments ( | 0.61 | 10 | 3 | `src/click/core.py:1413` "Got unexpected extra argument ({args})",<br>`src/click/core.py:1414` "Got unexpected extra arguments ({args})", |
| 0.492 | stated_limitation | `click.core.Parameter` | click.core.Parameter: :class:`Option`\s or :class:`Argument`\s.  Other subclasses are currently | 0.44 | 23 | 2 | `src/click/core.py:2014` :class:`Option`\s or :class:`Argument`\s.  Other subclasses are currently<br>`src/click/core.py:2015` not supported by design as some of the internals for parsing are |
| 0.491 | stated_limitation | `click.core.Context.find_object` | click.core.Context.find_object: which will find the object, and if it cannot find it, will create one and | 0.94 | 2 | 1 | `docs/complex.rst:193` which will find the object, and if it cannot find it, will create one and |
| 0.489 | generalisation | `click.testing.CliRunner.isolation` | testing.CliRunner.isolation hard-codes 80, '<stdin>', 'r', '<stdout>', 'w' | 0.41 | 16 | 5 | `src/click/testing.py:240` formatting.FORCED_WIDTH = 80<br>`src/click/testing.py:252` bytes_input, encoding=self.charset, name="<stdin>", mode="r" |
| 0.486 | generalisation | `click.core.BaseCommand.main` | core.BaseCommand.main hard-codes 'Aborted!' | 0.56 | 15 | 1 | `src/click/core.py:1120` echo(_("Aborted!"), file=sys.stderr) |
| 0.485 | stated_limitation | `click.core.MultiCommand` | click.core.MultiCommand: they cannot have optional arguments but it allows | 0.44 | 25 | 1 | `src/click/core.py:1490` they cannot have optional arguments but it allows |
| 0.472 | generalisation | `click.termui.confirm` | termui.confirm hard-codes 'y/n', 'Y/n', 'y/N', ' ', ' ' | 0.50 | 7 | 6 | `src/click/termui.py:223` "y/n" if default is None else ("Y/n" if default else "y/N"),<br>`src/click/termui.py:230` echo(prompt.rstrip(" "), nl=False, err=err) |
| 0.465 | generalisation | `click.core.Option.get_help_record` | core.Option.get_help_record hard-codes ', ', 'env var: {var}', ', ', '(dynamic)', 'default: {default}' | 0.44 | 7 | 7 | `src/click/core.py:2776` else ", ".join(str(d) for d in envvar)<br>`src/click/core.py:2778` extra.append(_("env var: {var}").format(var=var_str)) |
| 0.454 | stated_limitation | `click.core.Context.forward` | click.core.Context.forward: it.  This cannot invoke callbacks directly, only other commands. | 0.94 | 1 | 1 | `src/click/core.py:790` it.  This cannot invoke callbacks directly, only other commands. |
| 0.448 | generalisation | `click.core.Command.format_help_text` | core.Command.format_help_text hard-codes '\x0c', '(Deprecated) {text}' | 0.61 | 6 | 2 | `src/click/core.py:1365` text = inspect.cleandoc(self.help).partition("\f")[0]<br>`src/click/core.py:1370` text = _("(Deprecated) {text}").format(text=text) |
| 0.441 | generalisation | `click.types.Path.convert` | types.Path.convert hard-codes '-', '{name} {filename!r} does not exist.', '{name} {filename!r} is a file.', "{ | 0.61 | 2 | 7 | `src/click/types.py:861` is_dash = self.file_okay and self.allow_dash and rv in (b"-", "-")<br>`src/click/types.py:877` _("{name} {filename!r} does not exist.").format( |
| 0.434 | generalisation | `click.core.Command.get_short_help_str` | core.Command.get_short_help_str hard-codes '(Deprecated) {text}' | 0.61 | 6 | 1 | `src/click/core.py:1340` text = _("(Deprecated) {text}").format(text=text) |
| 0.434 | generalisation | `click.core.Command.format_usage` | core.Command.format_usage hard-codes ' ' | 0.61 | 6 | 1 | `src/click/core.py:1270` formatter.write_usage(ctx.command_path, " ".join(pieces)) |

## asymmetry (7; top 10)

| score | heuristic | primary symbol | summary | trend | degree | evidence | first evidence |
|---|---|---|---|---|---|---|---|
| 0.539 | asymmetry | `click.core.Argument` | Argument lacks allow_from_autoenv, confirmation_prompt, count, flag_value, help, hidden that its siblings Opti | 0.44 | 5 | 14 | `src/click/core.py:2524` allow_from_autoenv: bool = True,<br>`src/click/core.py:2517` confirmation_prompt: t.Union[bool, str] = False, |
| 0.396 | asymmetry | `click.core.CommandCollection` | CommandCollection lacks add_command, command, commands, group that its siblings Group have | 0.44 | 5 | 4 | `src/click/core.py:1835` def add_command(self, cmd: Command, name: t.Optional[str] = None) -> None:<br>`src/click/core.py:1846` def command(self, __func: t.Callable[..., t.Any]) -> Command: |
| 0.390 | asymmetry | `click.core.Group` | Group lacks add_source, sources that its siblings CommandCollection have | 0.50 | 5 | 2 | `src/click/core.py:1977` def add_source(self, multi_cmd: MultiCommand) -> None:<br>`src/click/core.py:1970` sources: t.Optional[t.List[MultiCommand]] = None, |
| 0.347 | asymmetry | `click.exceptions.UsageError` | UsageError lacks filename, hint that its siblings FileError have | 0.17 | 15 | 2 | `src/click/exceptions.py:260` def __init__(self, filename: str, hint: t.Optional[str] = None) -> None:<br>`src/click/exceptions.py:260` def __init__(self, filename: str, hint: t.Optional[str] = None) -> None: |
| 0.326 | asymmetry | `click.exceptions.BadParameter` | BadParameter lacks option_name that its siblings BadOptionUsage, NoSuchOption have | 0.29 | 8 | 1 | `src/click/exceptions.py:242` self, option_name: str, message: str, ctx: t.Optional["Context"] = None |
| 0.229 | asymmetry | `click.exceptions.FileError` | FileError lacks ctx that its siblings UsageError have | 0.17 | 4 | 1 | `src/click/exceptions.py:58` def __init__(self, message: str, ctx: t.Optional["Context"] = None) -> None: |
| 0.208 | asymmetry | `click.exceptions.BadArgumentUsage` | BadArgumentUsage lacks option_name that its siblings BadOptionUsage, NoSuchOption have | 0.17 | 3 | 1 | `src/click/exceptions.py:242` self, option_name: str, message: str, ctx: t.Optional["Context"] = None |

## generalisation (67; top 10)

| score | heuristic | primary symbol | summary | trend | degree | evidence | first evidence |
|---|---|---|---|---|---|---|---|
| 0.593 | generalisation | `click.core.Context.__init__` | core.Context.__init__ hard-codes '--help', '-', '_' | 0.94 | 7 | 2 | `src/click/core.py:376` help_option_names = ["--help"]<br>`src/click/core.py:411` auto_envvar_prefix = auto_envvar_prefix.replace("-", "_") |
| 0.551 | generalisation | `click.termui.prompt` | termui.prompt hard-codes 'Repeat for confirmation', 'Error: The value you entered was invalid.', 'Error: {e.me | 0.61 | 15 | 4 | `src/click/termui.py:158` confirmation_prompt = _("Repeat for confirmation")<br>`src/click/termui.py:174` echo(_("Error: The value you entered was invalid."), err=err) |
| 0.511 | generalisation | `click.utils.echo` | utils.echo hard-codes '\n' | 0.44 | 34 | 1 | `src/click/utils.py:284` out += "\n" |
| 0.503 | generalisation | `click.core.Command.parse_args` | core.Command.parse_args hard-codes 'Got unexpected extra argument ({args})', 'Got unexpected extra arguments ( | 0.61 | 10 | 3 | `src/click/core.py:1413` "Got unexpected extra argument ({args})",<br>`src/click/core.py:1414` "Got unexpected extra arguments ({args})", |
| 0.489 | generalisation | `click.testing.CliRunner.isolation` | testing.CliRunner.isolation hard-codes 80, '<stdin>', 'r', '<stdout>', 'w' | 0.41 | 16 | 5 | `src/click/testing.py:240` formatting.FORCED_WIDTH = 80<br>`src/click/testing.py:252` bytes_input, encoding=self.charset, name="<stdin>", mode="r" |
| 0.486 | generalisation | `click.core.BaseCommand.main` | core.BaseCommand.main hard-codes 'Aborted!' | 0.56 | 15 | 1 | `src/click/core.py:1120` echo(_("Aborted!"), file=sys.stderr) |
| 0.472 | generalisation | `click.termui.confirm` | termui.confirm hard-codes 'y/n', 'Y/n', 'y/N', ' ', ' ' | 0.50 | 7 | 6 | `src/click/termui.py:223` "y/n" if default is None else ("Y/n" if default else "y/N"),<br>`src/click/termui.py:230` echo(prompt.rstrip(" "), nl=False, err=err) |
| 0.465 | generalisation | `click.core.Option.get_help_record` | core.Option.get_help_record hard-codes ', ', 'env var: {var}', ', ', '(dynamic)', 'default: {default}' | 0.44 | 7 | 7 | `src/click/core.py:2776` else ", ".join(str(d) for d in envvar)<br>`src/click/core.py:2778` extra.append(_("env var: {var}").format(var=var_str)) |
| 0.448 | generalisation | `click.core.Command.format_help_text` | core.Command.format_help_text hard-codes '\x0c', '(Deprecated) {text}' | 0.61 | 6 | 2 | `src/click/core.py:1365` text = inspect.cleandoc(self.help).partition("\f")[0]<br>`src/click/core.py:1370` text = _("(Deprecated) {text}").format(text=text) |
| 0.441 | generalisation | `click.types.Path.convert` | types.Path.convert hard-codes '-', '{name} {filename!r} does not exist.', '{name} {filename!r} is a file.', "{ | 0.61 | 2 | 7 | `src/click/types.py:861` is_dash = self.file_okay and self.allow_dash and rv in (b"-", "-")<br>`src/click/types.py:877` _("{name} {filename!r} does not exist.").format( |

## composition_gap (4; top 10)

| score | heuristic | primary symbol | summary | trend | degree | evidence | first evidence |
|---|---|---|---|---|---|---|---|
| 0.351 | composition_gap | `click.core.MultiCommand.__init__` | core.MultiCommand.__init__: Argument, param, required cannot be combined: 'Multi commands in chain mode cannot | 0.44 | 4 | 2 | `src/click/core.py:1533` if isinstance(param, Argument) and not param.required:<br>`src/click/core.py:1534` raise RuntimeError( |
| 0.305 | composition_gap | `click.core.Argument.__init__` | core.Argument.__init__: default, nargs cannot be combined: "'default' is not supported for nargs=-1." | 0.44 | 2 | 2 | `src/click/core.py:2997` if self.default is not None and self.nargs == -1:<br>`src/click/core.py:2998` raise TypeError("'default' is not supported for nargs=-1.") |
| 0.305 | composition_gap | `click.core.Option._parse_decls` | core.Option._parse_decls: first, second cannot be combined: 'Boolean option {} cannot use the same flag for tr | 0.44 | 2 | 2 | `src/click/core.py:2666` if first == second:<br>`src/click/core.py:2667` raise ValueError( |
| 0.227 | composition_gap | `click.types.FloatRange.__init__` | types.FloatRange.__init__: clamp, max_open, min_open cannot be combined: 'Clamping is not supported for open b | 0.49 | 0 | 2 | `src/click/types.py:580` if (min_open or max_open) and clamp:<br>`src/click/types.py:581` raise TypeError("Clamping is not supported for open bounds.") |

## stated_limitation (23; top 10)

| score | heuristic | primary symbol | summary | trend | degree | evidence | first evidence |
|---|---|---|---|---|---|---|---|
| 0.806 | stated_limitation | `click.core.Context` | click.core.Context: Click (this currently only affects help | 0.94 | 85 | 2 | `src/click/core.py:192` Click (this currently only affects help<br>`src/click/core.py:209` and arguments cannot be mixed.  The |
| 0.532 | stated_limitation | `click.core.BaseCommand` | click.core.BaseCommand: parts of Click take for granted, they are not supported for all | 0.56 | 22 | 2 | `src/click/core.py:844` parts of Click take for granted, they are not supported for all<br>`src/click/core.py:845` operations.  For instance, they cannot be used with the decorators |
| 0.525 | stated_limitation | `click.utils.echo` | click.utils.echo: *   On Windows 7 and below, there is a limitation where at most 64k | 0.44 | 34 | 2 | `docs/wincmd.rst:57` *   On Windows 7 and below, there is a limitation where at most 64k<br>`docs/wincmd.rst:60` wrappers that work around the limitation. |
| 0.492 | stated_limitation | `click.core.Parameter` | click.core.Parameter: :class:`Option`\s or :class:`Argument`\s.  Other subclasses are currently | 0.44 | 23 | 2 | `src/click/core.py:2014` :class:`Option`\s or :class:`Argument`\s.  Other subclasses are currently<br>`src/click/core.py:2015` not supported by design as some of the internals for parsing are |
| 0.491 | stated_limitation | `click.core.Context.find_object` | click.core.Context.find_object: which will find the object, and if it cannot find it, will create one and | 0.94 | 2 | 1 | `docs/complex.rst:193` which will find the object, and if it cannot find it, will create one and |
| 0.485 | stated_limitation | `click.core.MultiCommand` | click.core.MultiCommand: they cannot have optional arguments but it allows | 0.44 | 25 | 1 | `src/click/core.py:1490` they cannot have optional arguments but it allows |
| 0.454 | stated_limitation | `click.core.Context.forward` | click.core.Context.forward: it.  This cannot invoke callbacks directly, only other commands. | 0.94 | 1 | 1 | `src/click/core.py:790` it.  This cannot invoke callbacks directly, only other commands. |
| 0.372 | stated_limitation | `click.termui.progressbar` | click.termui.progressbar: Note: The progress bar is currently designed for use cases where the | 0.61 | 2 | 2 | `src/click/termui.py:314` Note: The progress bar is currently designed for use cases where the<br>`src/click/termui.py:363` automatically disabled if the length cannot be |
| 0.357 | stated_limitation | `click.termui.edit` | click.termui.edit: If the editor cannot be opened a :exc:`UsageError` is raised. | 0.61 | 2 | 1 | `src/click/termui.py:653` If the editor cannot be opened a :exc:`UsageError` is raised. |
| 0.311 | stated_limitation | `click.types.FloatRange` | click.types.FloatRange: boundary instead of failing. This is not supported if either | 0.49 | 2 | 1 | `src/click/types.py:559` boundary instead of failing. This is not supported if either |

## recipe (4; top 10)

| score | heuristic | primary symbol | summary | trend | degree | evidence | first evidence |
|---|---|---|---|---|---|---|---|
| 0.513 | recipe | `click.core.MultiCommand` | docs (docs/commands.rst) subclass MultiCommand and override list_commands, get_command | 0.44 | 25 | 3 | `docs/commands.rst:200` class MyCLI(click.MultiCommand):<br>`docs/commands.rst:202` def list_commands(self, ctx): |
| 0.488 | recipe | `click.types.ParamType` | docs (docs/parameters.rst) subclass ParamType and override convert | 0.38 | 21 | 4 | `docs/parameters.rst:117` class BasedIntParamType(click.ParamType):<br>`docs/parameters.rst:120` def convert(self, value, param, ctx): |
| 0.461 | recipe | `click.core.Group` | docs (docs/advanced.rst) subclass Group and override get_command, resolve_command | 0.50 | 5 | 7 | `docs/advanced.rst:37` class AliasedGroup(click.Group):<br>`docs/advanced.rst:38` def get_command(self, ctx, cmd_name): |
| 0.295 | recipe | `click.shell_completion.ShellComplete` | docs (docs/shell-completion.rst) subclass ShellComplete and override get_completion_args | 0.08 | 9 | 4 | `docs/shell-completion.rst:244` class MyshComplete(ShellComplete):<br>`docs/shell-completion.rst:247` def get_completion_args(self): |
