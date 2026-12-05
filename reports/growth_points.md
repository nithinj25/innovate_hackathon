# Growth points

Mechanical extraction (no model). Score = weighted trend + interaction degree + evidence count; weights in config.yaml.

| heuristic | points |
|---|---|
| asymmetry | 8 |
| generalisation | 71 |
| composition_gap | 6 |
| stated_limitation | 36 |
| recipe | 2 |

## Top 20 overall (recipes excluded: they are a novelty risk list)

| score | heuristic | primary symbol | summary | trend | degree | evidence | first evidence |
|---|---|---|---|---|---|---|---|
| 0.803 | stated_limitation | `click.core.Context` | click.core.Context: Click (this currently only affects help | 0.95 | 143 | 2 | `src/click/core.py:245` Click (this currently only affects help<br>`src/click/core.py:262` and arguments cannot be mixed.  The |
| 0.706 | asymmetry | `click.core.Argument` | Argument lacks allow_from_autoenv, confirmation_prompt, count, flag_activation_value, flag_value, get_help_ext | 0.75 | 12 | 17 | `src/click/core.py:2995` allow_from_autoenv: bool = True,<br>`src/click/core.py:2988` confirmation_prompt: bool \| str = False, |
| 0.660 | stated_limitation | `click.core.Option` | click.core.Option: will be the option name capitalized. A deprecated option cannot be | 0.95 | 27 | 1 | `src/click/core.py:2909` will be the option name capitalized. A deprecated option cannot be |
| 0.645 | generalisation | `click.core.Context.__init__` | core.Context.__init__ hard-codes '--help', '-', '_' | 0.95 | 19 | 2 | `src/click/core.py:461` help_option_names = ["--help"]<br>`src/click/core.py:494` auto_envvar_prefix = auto_envvar_prefix.replace("-", "_") |
| 0.633 | stated_limitation | `click.core.Context.__init__` | click.core.Context.__init__: # Tracks whether the option that currently owns each parameter slot in | 0.95 | 19 | 1 | `src/click/core.py:513` # Tracks whether the option that currently owns each parameter slot in |
| 0.602 | stated_limitation | `click.core.Parameter` | click.core.Parameter: :class:`Option`\s or :class:`Argument`\s.  Other subclasses are currently | 0.55 | 73 | 3 | `src/click/core.py:2211` :class:`Option`\s or :class:`Argument`\s.  Other subclasses are currently<br>`src/click/core.py:2212` not supported by design as some of the internals for parsing are |
| 0.583 | generalisation | `click.core.Option.get_help_extra` | core.Option.get_help_extra hard-codes ', ', '(dynamic)', '""' | 0.95 | 7 | 3 | `src/click/core.py:3470` default_string = ", ".join(str(d) for d in default_value)<br>`src/click/core.py:3474` default_string = _("(dynamic)") |
| 0.569 | stated_limitation | `click.core.Option.is_bool_flag` | click.core.Option.is_bool_flag: Derived from :attr:`is_flag` and :attr:`type`; computed on access so it cannot | 0.95 | 8 | 1 | `src/click/core.py:3064` Derived from :attr:`is_flag` and :attr:`type`; computed on access so it cannot |
| 0.551 | generalisation | `click.core.Command.parse_args` | core.Command.parse_args hard-codes 'Got unexpected extra argument ({args})', 'Got unexpected extra arguments ( | 0.82 | 9 | 3 | `src/click/core.py:1390` "Got unexpected extra argument ({args})",<br>`src/click/core.py:1391` "Got unexpected extra arguments ({args})", |
| 0.545 | generalisation | `click.testing.CliRunner.isolation` | testing.CliRunner.isolation hard-codes 80, '<stdin>', 'r', '<stdout>', 'w' | 0.63 | 15 | 6 | `src/click/testing.py:438` formatting.FORCED_WIDTH = 80<br>`src/click/testing.py:450` bytes_input, encoding=self.charset, name="<stdin>", mode="r" |
| 0.545 | generalisation | `click.core.Option.get_help_record` | core.Option.get_help_record hard-codes 'env var: {var}', ', ', 'default: {default}', '; ' | 0.95 | 4 | 3 | `src/click/core.py:3408` _("env var: {var}").format(var=", ".join(extra["envvars"]))<br>`src/click/core.py:3411` extra_items.append(_("default: {default}").format(default=extra["default"])) |
| 0.536 | generalisation | `click.core.Option.__init__` | core.Option.__init__ hard-codes '_', ' ' | 0.95 | 5 | 1 | `src/click/core.py:3019` prompt_text = self.name.replace("_", " ").capitalize() |
| 0.536 | stated_limitation | `click.core.Option._resolve_lazy_default` | click.core.Option._resolve_lazy_default: (the introspection path) so the two views cannot drift apart. Callabl | 0.95 | 5 | 1 | `src/click/core.py:3158` (the introspection path) so the two views cannot drift apart. Callables are |
| 0.527 | stated_limitation | `click.testing.CliRunner` | click.testing.CliRunner: user code that calls :func:`os.dup2` on ``sys.stdout.fileno()`` cannot | 0.63 | 22 | 2 | `src/click/testing.py:334` user code that calls :func:`os.dup2` on ``sys.stdout.fileno()`` cannot<br>`src/click/testing.py:338` ``fd`` is not supported on Windows. |
| 0.515 | composition_gap | `click.core.Option._validate` | core.Option._validate: deprecated, prompt cannot be combined: '`deprecated` options cannot use `prompt`.' | 0.95 | 3 | 2 | `src/click/core.py:3186` if deprecated and prompt:<br>`src/click/core.py:3187` raise ValueError("`deprecated` options cannot use `prompt`.") |
| 0.509 | generalisation | `click.core.Command.format_help_text` | core.Command.format_help_text hard-codes '\x0c' | 0.82 | 7 | 1 | `src/click/core.py:1282` text = inspect.cleandoc(self.help).partition("\f")[0] |
| 0.509 | generalisation | `click.core.Command.format_arguments` | core.Command.format_arguments hard-codes 'Positional arguments' | 0.82 | 7 | 1 | `src/click/core.py:1318` with formatter.section(_("Positional arguments")): |
| 0.503 | generalisation | `click.core.Option.get_help_spec` | core.Option.get_help_spec hard-codes '; ', ' / ' | 0.95 | 3 | 1 | `src/click/core.py:3396` return ("; " if any_prefix_is_slash else " / ").join(rv) |
| 0.498 | generalisation | `click.core.Command.format_usage` | core.Command.format_usage hard-codes ' ' | 0.82 | 6 | 1 | `src/click/core.py:1165` formatter.write_usage(ctx.command_path, " ".join(pieces)) |
| 0.493 | generalisation | `click.testing.CliRunner.invoke` | testing.CliRunner.invoke hard-codes 'fd', 2, '\n' | 0.63 | 12 | 3 | `src/click/testing.py:656` if self.capture == "fd":<br>`src/click/testing.py:658` cap_err = _FDCapture(2) |

## asymmetry (8; top 10)

| score | heuristic | primary symbol | summary | trend | degree | evidence | first evidence |
|---|---|---|---|---|---|---|---|
| 0.706 | asymmetry | `click.core.Argument` | Argument lacks allow_from_autoenv, confirmation_prompt, count, flag_activation_value, flag_value, get_help_ext | 0.75 | 12 | 17 | `src/click/core.py:2995` allow_from_autoenv: bool = True,<br>`src/click/core.py:2988` confirmation_prompt: bool \| str = False, |
| 0.323 | asymmetry | `click.exceptions.UsageError` | UsageError lacks filename, hint that its siblings FileError have | 0.14 | 19 | 2 | `src/click/exceptions.py:348` def __init__(self, filename: str, hint: str \| None = None) -> None:<br>`src/click/exceptions.py:348` def __init__(self, filename: str, hint: str \| None = None) -> None: |
| 0.307 | asymmetry | `click.exceptions.BadParameter` | BadParameter lacks option_name, possibilities that its siblings BadOptionUsage, NoSuchCommand, NoSuchOption ha | 0.24 | 9 | 2 | `src/click/exceptions.py:317` self, option_name: str, message: str, ctx: Context \| None = None<br>`src/click/exceptions.py:281` possibilities: cabc.Iterable[str] \| None = None, |
| 0.254 | asymmetry | `click.exceptions.NoSuchCommand` | NoSuchCommand lacks option_name that its siblings BadOptionUsage, NoSuchOption have | 0.24 | 5 | 1 | `src/click/exceptions.py:317` self, option_name: str, message: str, ctx: Context \| None = None |
| 0.249 | asymmetry | `click.exceptions.NoArgsIsHelpError` | NoArgsIsHelpError lacks option_name, possibilities that its siblings BadOptionUsage, NoSuchCommand, NoSuchOpti | 0.14 | 7 | 2 | `src/click/exceptions.py:317` self, option_name: str, message: str, ctx: Context \| None = None<br>`src/click/exceptions.py:281` possibilities: cabc.Iterable[str] \| None = None, |
| 0.234 | asymmetry | `click.exceptions.BadOptionUsage` | BadOptionUsage lacks possibilities that its siblings NoSuchCommand, NoSuchOption have | 0.19 | 5 | 1 | `src/click/exceptions.py:281` possibilities: cabc.Iterable[str] \| None = None, |
| 0.199 | asymmetry | `click.exceptions.FileError` | FileError lacks ctx that its siblings UsageError have | 0.14 | 4 | 1 | `src/click/exceptions.py:82` def __init__(self, message: str, ctx: Context \| None = None) -> None: |
| 0.193 | asymmetry | `click.exceptions.BadArgumentUsage` | BadArgumentUsage lacks option_name, possibilities that its siblings BadOptionUsage, NoSuchCommand, NoSuchOptio | 0.14 | 3 | 2 | `src/click/exceptions.py:317` self, option_name: str, message: str, ctx: Context \| None = None<br>`src/click/exceptions.py:281` possibilities: cabc.Iterable[str] \| None = None, |

## generalisation (71; top 10)

| score | heuristic | primary symbol | summary | trend | degree | evidence | first evidence |
|---|---|---|---|---|---|---|---|
| 0.645 | generalisation | `click.core.Context.__init__` | core.Context.__init__ hard-codes '--help', '-', '_' | 0.95 | 19 | 2 | `src/click/core.py:461` help_option_names = ["--help"]<br>`src/click/core.py:494` auto_envvar_prefix = auto_envvar_prefix.replace("-", "_") |
| 0.583 | generalisation | `click.core.Option.get_help_extra` | core.Option.get_help_extra hard-codes ', ', '(dynamic)', '""' | 0.95 | 7 | 3 | `src/click/core.py:3470` default_string = ", ".join(str(d) for d in default_value)<br>`src/click/core.py:3474` default_string = _("(dynamic)") |
| 0.551 | generalisation | `click.core.Command.parse_args` | core.Command.parse_args hard-codes 'Got unexpected extra argument ({args})', 'Got unexpected extra arguments ( | 0.82 | 9 | 3 | `src/click/core.py:1390` "Got unexpected extra argument ({args})",<br>`src/click/core.py:1391` "Got unexpected extra arguments ({args})", |
| 0.545 | generalisation | `click.testing.CliRunner.isolation` | testing.CliRunner.isolation hard-codes 80, '<stdin>', 'r', '<stdout>', 'w' | 0.63 | 15 | 6 | `src/click/testing.py:438` formatting.FORCED_WIDTH = 80<br>`src/click/testing.py:450` bytes_input, encoding=self.charset, name="<stdin>", mode="r" |
| 0.545 | generalisation | `click.core.Option.get_help_record` | core.Option.get_help_record hard-codes 'env var: {var}', ', ', 'default: {default}', '; ' | 0.95 | 4 | 3 | `src/click/core.py:3408` _("env var: {var}").format(var=", ".join(extra["envvars"]))<br>`src/click/core.py:3411` extra_items.append(_("default: {default}").format(default=extra["default"])) |
| 0.536 | generalisation | `click.core.Option.__init__` | core.Option.__init__ hard-codes '_', ' ' | 0.95 | 5 | 1 | `src/click/core.py:3019` prompt_text = self.name.replace("_", " ").capitalize() |
| 0.509 | generalisation | `click.core.Command.format_help_text` | core.Command.format_help_text hard-codes '\x0c' | 0.82 | 7 | 1 | `src/click/core.py:1282` text = inspect.cleandoc(self.help).partition("\f")[0] |
| 0.509 | generalisation | `click.core.Command.format_arguments` | core.Command.format_arguments hard-codes 'Positional arguments' | 0.82 | 7 | 1 | `src/click/core.py:1318` with formatter.section(_("Positional arguments")): |
| 0.503 | generalisation | `click.core.Option.get_help_spec` | core.Option.get_help_spec hard-codes '; ', ' / ' | 0.95 | 3 | 1 | `src/click/core.py:3396` return ("; " if any_prefix_is_slash else " / ").join(rv) |
| 0.498 | generalisation | `click.core.Command.format_usage` | core.Command.format_usage hard-codes ' ' | 0.82 | 6 | 1 | `src/click/core.py:1165` formatter.write_usage(ctx.command_path, " ".join(pieces)) |

## composition_gap (6; top 10)

| score | heuristic | primary symbol | summary | trend | degree | evidence | first evidence |
|---|---|---|---|---|---|---|---|
| 0.515 | composition_gap | `click.core.Option._validate` | core.Option._validate: deprecated, prompt cannot be combined: '`deprecated` options cannot use `prompt`.' | 0.95 | 3 | 2 | `src/click/core.py:3186` if deprecated and prompt:<br>`src/click/core.py:3187` raise ValueError("`deprecated` options cannot use `prompt`.") |
| 0.459 | composition_gap | `click.core.Option._parse_decls` | core.Option._parse_decls: first, second cannot be combined: 'Boolean option {decl!r} cannot use the same flag  | 0.95 | 1 | 2 | `src/click/core.py:3288` if first == second:<br>`src/click/core.py:3289` raise ValueError( |
| 0.444 | composition_gap | `click.core.Parameter.__init__` | core.Parameter.__init__: deprecated, required cannot be combined: "The {} '{}' is deprecated and still require | 0.55 | 11 | 2 | `src/click/core.py:2402` if required and deprecated:<br>`src/click/core.py:2403` raise ValueError( |
| 0.378 | composition_gap | `click.core.Group.__init__` | core.Group.__init__: Argument, param, required cannot be combined: 'A group in chain mode cannot have optional | 0.53 | 5 | 2 | `src/click/core.py:1780` if isinstance(param, Argument) and not param.required:<br>`src/click/core.py:1781` raise RuntimeError( |
| 0.275 | composition_gap | `click.testing.CliRunner.__init__` | testing.CliRunner.__init__: capture, platform, sys cannot be combined: "capture={} is not supported on Windows | 0.63 | 0 | 2 | `src/click/testing.py:371` if capture == "fd" and sys.platform == "win32":<br>`src/click/testing.py:372` raise ValueError( |
| 0.179 | composition_gap | `click.types.FloatRange.__init__` | types.FloatRange.__init__: clamp, max_open, min_open cannot be combined: 'Clamping is not supported for open b | 0.39 | 0 | 2 | `src/click/types.py:806` if (min_open or max_open) and clamp:<br>`src/click/types.py:807` raise TypeError("Clamping is not supported for open bounds.") |

## stated_limitation (36; top 10)

| score | heuristic | primary symbol | summary | trend | degree | evidence | first evidence |
|---|---|---|---|---|---|---|---|
| 0.803 | stated_limitation | `click.core.Context` | click.core.Context: Click (this currently only affects help | 0.95 | 143 | 2 | `src/click/core.py:245` Click (this currently only affects help<br>`src/click/core.py:262` and arguments cannot be mixed.  The |
| 0.660 | stated_limitation | `click.core.Option` | click.core.Option: will be the option name capitalized. A deprecated option cannot be | 0.95 | 27 | 1 | `src/click/core.py:2909` will be the option name capitalized. A deprecated option cannot be |
| 0.633 | stated_limitation | `click.core.Context.__init__` | click.core.Context.__init__: # Tracks whether the option that currently owns each parameter slot in | 0.95 | 19 | 1 | `src/click/core.py:513` # Tracks whether the option that currently owns each parameter slot in |
| 0.602 | stated_limitation | `click.core.Parameter` | click.core.Parameter: :class:`Option`\s or :class:`Argument`\s.  Other subclasses are currently | 0.55 | 73 | 3 | `src/click/core.py:2211` :class:`Option`\s or :class:`Argument`\s.  Other subclasses are currently<br>`src/click/core.py:2212` not supported by design as some of the internals for parsing are |
| 0.569 | stated_limitation | `click.core.Option.is_bool_flag` | click.core.Option.is_bool_flag: Derived from :attr:`is_flag` and :attr:`type`; computed on access so it cannot | 0.95 | 8 | 1 | `src/click/core.py:3064` Derived from :attr:`is_flag` and :attr:`type`; computed on access so it cannot |
| 0.536 | stated_limitation | `click.core.Option._resolve_lazy_default` | click.core.Option._resolve_lazy_default: (the introspection path) so the two views cannot drift apart. Callabl | 0.95 | 5 | 1 | `src/click/core.py:3158` (the introspection path) so the two views cannot drift apart. Callables are |
| 0.527 | stated_limitation | `click.testing.CliRunner` | click.testing.CliRunner: user code that calls :func:`os.dup2` on ``sys.stdout.fileno()`` cannot | 0.63 | 22 | 2 | `src/click/testing.py:334` user code that calls :func:`os.dup2` on ``sys.stdout.fileno()`` cannot<br>`src/click/testing.py:338` ``fd`` is not supported on Windows. |
| 0.480 | stated_limitation | `click.core.Context.find_object` | click.core.Context.find_object: which will find the object, and if it cannot find it, will create one and | 0.95 | 2 | 1 | `docs/complex.md:193` which will find the object, and if it cannot find it, will create one and |
| 0.470 | stated_limitation | `click.testing.CliRunner.invoke` | click.testing.CliRunner.invoke: overwrite each other's state, so the runner cannot be driven from several | 0.63 | 12 | 1 | `docs/testing.md:171` overwrite each other's state, so the runner cannot be driven from several |
| 0.448 | stated_limitation | `click.core.Context.forward` | click.core.Context.forward: it.  This cannot invoke callbacks directly, only other commands. | 0.95 | 1 | 1 | `src/click/core.py:916` it.  This cannot invoke callbacks directly, only other commands. |

## recipe (2; top 10)

| score | heuristic | primary symbol | summary | trend | degree | evidence | first evidence |
|---|---|---|---|---|---|---|---|
| 0.602 | recipe | `click.core.Group` | docs (docs/complex.md) subclass Group and override __init__, list_commands, get_command | 0.53 | 25 | 11 | `docs/complex.md:252` class LazyGroup(click.Group):<br>`docs/complex.md:253` def __init__(self, *args, lazy_subcommands=None, **kwargs): |
| 0.252 | recipe | `click.shell_completion.ShellComplete` | docs (docs/shell-completion.md) subclass ShellComplete and override get_completion_args | 0.03 | 10 | 4 | `docs/shell-completion.md:243` class MyshComplete(ShellComplete):<br>`docs/shell-completion.md:246` def get_completion_args(self): |
