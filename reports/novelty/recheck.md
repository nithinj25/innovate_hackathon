# Novelty recheck (Part D)

| item | D1 rejections | D1 warnings | D2 | recipe overlap (warning) |
|---|---|---|---|---|
| task_01 Allowed file extensions on Path | - | 1 | clear | - |
| task_02 Deduplicated values for multiple options and variadic arguments | - | 1 | clear | - |
| task_03 Command aliases registered by Group | - | 1 | clear | changes click.core.Group.__init__, click.core.Group.get_command, click.core.Group.resolve_command, which docs recipes override (docs/complex.md, docs/extending-click.md) |
| task_04 Named option groups in help output | - | 0 | clear | - |
| task_05 Terminal hyperlinks in click.style | - | 0 | clear | - |
| growth idea (parameter_types) Did-you-mean suggestions for invalid Choice values | n/a (no patch yet) | - | clear | n/a |
| growth idea (options_arguments) Automatic environment variables for arguments | n/a (no patch yet) | - | clear | n/a |
| growth idea (commands_context) Factory for Context.ensure_object and make_pass_decorator | n/a (no patch yet) | - | clear | n/a |
| growth idea (help_errors) Callable show_default that formats the displayed default | n/a (no patch yet) | - | clear | n/a |
