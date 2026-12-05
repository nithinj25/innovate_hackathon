# Discovery at growth points vs free discovery

Selection: 3 distinct heuristics (rule: at least 3).

| category | free mode: selected | growth mode: selected | heuristic | growth point |
|---|---|---|---|---|
| parameter_types | Allowed file extensions on Path | Did-you-mean suggestions for invalid Choice values | generalisation | d78b192751c3 |
| options_arguments | Deduplicated values for multiple options and variadic arguments | Automatic environment variables for arguments | asymmetry | aa6dedd3a6de |
| commands_context | Command aliases registered by Group | Factory for Context.ensure_object and make_pass_decorator | stated_limitation | 2550790e8121 |
| help_errors | Named option groups in help output | Callable show_default that formats the displayed default | generalisation | c3276e895c91 |
| terminal_testing | Terminal hyperlinks in click.style | - | - | - |

## parameter_types

Growth points offered:

- `569c9d07abdc` stated_limitation `click.types.Choice`: click.types.Choice: Readline completes file names. It knows nothing about the parameter, so it cannot complete other val
- `6acf3aa70209` generalisation `click.types.Choice.get_metavar`: types.Choice.get_metavar hard-codes '|', '|'
- `d78b192751c3` generalisation `click.types.Choice.get_invalid_choice_message`: types.Choice.get_invalid_choice_message hard-codes ', ', '{value!r} is not {choice}.', '{value!r} is not one of {choices
- `5ef527f6eacd` stated_limitation `click.types.File`: click.types.File: will be opened immediately. This will give the user direct feedback when a file cannot be opened. File
- `388a402bec50` generalisation `click.types.Choice.get_missing_message`: types.Choice.get_missing_message hard-codes 'Choose from:\n\t{choices}', ',\n\t'
- `2176bc7339a7` generalisation `click.types.DateTime.convert`: types.DateTime.convert hard-codes ', ', '{value!r} does not match the format {format}.', '{value!r} does not match the f
- `515b749b3a81` stated_limitation `click.types.FloatRange`: click.types.FloatRange: boundary instead of failing. This is not supported if either
- `cc619d1510c2` generalisation `click.types.BoolParamType.convert`: types.BoolParamType.convert hard-codes '{value!r} is not a valid boolean. Recognized values: {states}', ', '

| idea | growth point | heuristic | demand | result | failed gates |
|---|---|---|---|---|---|
| Clamping for open FloatRange bounds | `515b749b3a81` | stated_limitation | demand: none | drop | not in click or upstream |
| Per-instance true and false words for BoolParamType | `cc619d1510c2` | generalisation | demand: none | PASS | - |
| Did-you-mean suggestions for invalid Choice values | `d78b192751c3` | generalisation | demand: none | PASS | - |

Free mode, same category:

- drop Unique-prefix matching for Choice
- PASS Allowed file extensions on Path
- PASS Duration parameter type returning timedelta

## options_arguments

Growth points offered:

- `aa6dedd3a6de` asymmetry `click.core.Argument`: Argument lacks allow_from_autoenv, confirmation_prompt, count, flag_activation_value, flag_value, get_help_extra that it
- `b5cba6184198` stated_limitation `click.core.Option.is_bool_flag`: click.core.Option.is_bool_flag: Derived from :attr:`is_flag` and :attr:`type`; computed on access so it cannot
- `61c6dc0d1ea7` generalisation `click.core.Option.__init__`: core.Option.__init__ hard-codes '_', ' '
- `9855052d7bf8` stated_limitation `click.core.Option._resolve_lazy_default`: click.core.Option._resolve_lazy_default: (the introspection path) so the two views cannot drift apart. Callables are
- `e542074fff47` composition_gap `click.core.Option._validate`: core.Option._validate: deprecated, prompt cannot be combined: '`deprecated` options cannot use `prompt`.'
- `e2b6620a614f` composition_gap `click.core.Option._parse_decls`: core.Option._parse_decls: first, second cannot be combined: 'Boolean option {decl!r} cannot use the same flag for true/f
- `9ae678df1c47` generalisation `click.core.Option.get_error_hint`: core.Option.get_error_hint hard-codes ', '
- `bfa06f00a796` stated_limitation `click.core.Parameter.__init__`: click.core.Parameter.__init__: # XXX The default historically embed two concepts:

| idea | growth point | heuristic | demand | result | failed gates |
|---|---|---|---|---|---|
| Automatic environment variables for arguments | `aa6dedd3a6de` | asymmetry | demand: none | PASS | - |
| Default and env var annotations in argument help rows | `aa6dedd3a6de` | asymmetry | demand: none | PASS | - |
| Interactive prompt for missing arguments | `aa6dedd3a6de` | asymmetry | demand: none | drop | not in click or upstream |

Free mode, same category:

- PASS Deduplicated values for multiple options and variadic arguments
- PASS Per-parameter environment variable list separator
- PASS Deprecated aliases for option names

## commands_context

Growth points offered:

- `5661b2f21b96` stated_limitation `click.core.Context`: click.core.Context: Click (this currently only affects help
- `bce3afdfd062` generalisation `click.core.Context.__init__`: core.Context.__init__ hard-codes '--help', '-', '_'
- `833e30d34973` stated_limitation `click.core.Context.__init__`: click.core.Context.__init__: # Tracks whether the option that currently owns each parameter slot in
- `735044733c31` generalisation `click.core.Command.parse_args`: core.Command.parse_args hard-codes 'Got unexpected extra argument ({args})', 'Got unexpected extra arguments ({args})', 
- `2550790e8121` stated_limitation `click.core.Context.find_object`: click.core.Context.find_object: which will find the object, and if it cannot find it, will create one and
- `b67aafd07814` stated_limitation `click.core.Context.forward`: click.core.Context.forward: it.  This cannot invoke callbacks directly, only other commands.
- `bf40d98150df` generalisation `click.core.Group.__init__`: core.Group.__init__ hard-codes '[COMMAND1] [ARGS]... [COMMAND2 [ARGS]...]...', 'COMMAND1 [ARGS]... [COMMAND2 [ARGS]...].
- `45cd24961f06` composition_gap `click.core.Group.__init__`: core.Group.__init__: Argument, param, required cannot be combined: 'A group in chain mode cannot have optional arguments

| idea | growth point | heuristic | demand | result | failed gates |
|---|---|---|---|---|---|
| Context.forward for plain callbacks | `b67aafd07814` | stated_limitation | demand: none | PASS | - |
| Factory for Context.ensure_object and make_pass_decorator | `2550790e8121` | stated_limitation | demand: none | PASS | - |
| Non-nested auto envvar prefix for subcommands | `bce3afdfd062` | generalisation | demand: #501, #2424 | PASS | - |

Free mode, same category:

- PASS Command aliases registered by Group
- PASS Unique-prefix subcommand matching on Group
- PASS Context.lookup_param for values in parent contexts

## help_errors

Growth points offered:

- `c3276e895c91` generalisation `click.core.Option.get_help_extra`: core.Option.get_help_extra hard-codes ', ', '(dynamic)', '""'
- `70a32d432a34` generalisation `click.core.Option.get_help_record`: core.Option.get_help_record hard-codes 'env var: {var}', ', ', 'default: {default}', '; '
- `5e2a2d420f08` generalisation `click.core.Command.format_help_text`: core.Command.format_help_text hard-codes '\x0c'
- `d021f65d32b6` generalisation `click.core.Command.format_arguments`: core.Command.format_arguments hard-codes 'Positional arguments'
- `216313ce0f4f` generalisation `click.core.Option.get_help_spec`: core.Option.get_help_spec hard-codes '; ', ' / '
- `a42079849185` generalisation `click.core.Command.format_usage`: core.Command.format_usage hard-codes ' '
- `0fd0ca752ab0` generalisation `click.core.Command.get_usage`: core.Command.get_usage hard-codes '\n'
- `22b93e65f8b9` generalisation `click.core.Command.get_help`: core.Command.get_help hard-codes '\n'

| idea | growth point | heuristic | demand | result | failed gates |
|---|---|---|---|---|---|
| Callable show_default that formats the displayed default | `c3276e895c91` | generalisation | demand: none | PASS | - |
| Required options listed in the usage line | `a42079849185` | generalisation | demand: none | PASS | - |
| Form-feed truncation for option help, argument help and epilogs | `5e2a2d420f08` | generalisation | demand: none | drop | not a bug fix |

Free mode, same category:

- PASS Named option groups in help output
- PASS Actionable tip line on Click exceptions
- drop Custom usage line text for commands

## terminal_testing

Growth points offered:

- `96358f549c2a` generalisation `click.testing.CliRunner.isolation`: testing.CliRunner.isolation hard-codes 80, '<stdin>', 'r', '<stdout>', 'w'
- `ee8b2c9e494f` stated_limitation `click.testing.CliRunner`: click.testing.CliRunner: user code that calls :func:`os.dup2` on ``sys.stdout.fileno()`` cannot
- `5dd584863d09` generalisation `click.testing.CliRunner.invoke`: testing.CliRunner.invoke hard-codes 'fd', 2, '\n'
- `b60cd34aec49` stated_limitation `click.testing.CliRunner.invoke`: click.testing.CliRunner.invoke: overwrite each other's state, so the runner cannot be driven from several
- `aa63c35c711a` generalisation `click.termui.prompt`: termui.prompt hard-codes 'Repeat for confirmation', 'Error: {message}', 'Error: The two entered values do not match.'
- `e8a089ee7f4a` stated_limitation `click.utils.echo`: click.utils.echo: - On Windows 7 and below, there is a limitation where at most 64k characters can be written in one cal
- `12de704fed29` generalisation `click.testing.Result.stdout`: testing.Result.stdout hard-codes '\r\n', '\n'
- `8de9730e3ad0` generalisation `click.utils.echo`: utils.echo hard-codes '\n'

| idea | growth point | heuristic | demand | result | failed gates |
|---|---|---|---|---|---|
| Configurable or disabled forced help width in CliRunner | `96358f549c2a` | generalisation | demand: #1997 | drop | not in click or upstream |
| Custom line terminator for echo via a string nl | `8de9730e3ad0` | generalisation | demand: #438 | drop | not existing or past feature |
| Per-call capture mode override in CliRunner.invoke | `5dd584863d09` | generalisation | demand: none | drop | not in click or upstream; not existing or past feature |

Free mode, same category:

- PASS Terminal hyperlinks in click.style
- PASS Attempt limit for click.prompt
- PASS Exit code assertion helper on CliRunner Result
