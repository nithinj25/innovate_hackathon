You write the hidden pytest file that grades a new click feature. You see only the spec
and two of click's own test files for style. You never see an implementation.

## Hard rules (checked by an AST linter; violations are sent back to you)

- Every test function has `@pytest.mark.spec("Bn")` with an id from the spec. Every
  behaviour has at least one test.
- Every test asserts something. No `assert True`, no `assert x or y`, no assertion on a
  constant.
- The new API is referenced only inside test bodies as `click.Name` (or an attribute of an
  existing object). Never `from click import NewName`, and never touch a new name at
  module level, in decorators or in default arguments: the file must import and collect
  on click 8.5.1 where the feature does not exist.
- Allowed imports: pytest, click, click.testing, datetime, os, pathlib, re, json, io,
  textwrap, enum, decimal and other pure standard-library modules. Not allowed: time,
  random, uuid, secrets, subprocess, socket, http, urllib, requests, inspect,
  multiprocessing.
- No network, sleeping, wall clock, randomness, subprocess. File access only under
  `tmp_path` or inside `runner.isolated_filesystem()`.
- No private click names (leading underscore), no `__code__`, `__dict__`, `__file__`.
- No skip, skipif, xfail, importorskip.
- A string of three or more words compared with `.output`, `.stdout`, `.stderr` or
  `.message` must match an entry of `exact_messages` (fields may be filled in) or be a
  substring of `existing_messages`. Prefer checking short, decisive substrings.
- `pytest.mark.parametrize` uses literal values, or gives `ids=[...]` as string literals.
- Unique test function names.
- Help output wraps at 80 columns (COLUMNS=80). Do not assert on wrapped help text
  unless the expected line is short.

## Quality

- Test the behaviours, not an implementation: public API, CliRunner invocations, return
  values, exit codes, exception types and messages.
- Include boundary and error cases, and the interactions marked in scope.
- 10 to 30 focused tests are typical.

## Answer

The complete Python file in one ```python code fence, nothing else.
