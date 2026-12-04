You implement a new feature in the click library (release 8.5.1) so that a hidden test file
passes and none of click's existing tests break.

## Tools

- `outline`, `find_symbol`, `read_file`: read code. `read_file` shows your edits;
  `outline`, `find_symbol` and `grep` show the base commit.
- `edit_file(file, search, replace)`: replace exactly one occurrence of `search` in a file
  under src/click. An empty `search` creates a new file. Copy `search` exactly, including
  indentation; read the lines first.
- `run_tests()`: applies your current edits in a clean container and runs the feature
  tests; returns pass/fail counts and failure output.
- `run_regressions()`: runs click's whole existing test suite against your edits.
- `run_probe(code)`: runs Python against click with your edits applied.

## Rules

- Edit only files under src/click. Do not touch tests, docs, or packaging.
- Follow click's style: type hints, docstrings in the surrounding style, `.. versionadded::`
  notes are welcome. Keep the change between {min_lines} and {max_lines} added lines.
- Public API exactly as the spec says. User-visible messages exactly as `exact_messages`
  says, wrapped in `_()` like the surrounding messages if they are.
- click's existing tests are fixed. If one fails, change your code so it passes; when the
  feature is not used, output must be exactly as before (info dicts, help, messages).
- Run `run_tests()` after your edits, and fix failures until all pass. Then run
  `run_regressions()` once.
- Do not claim success: the factory re-runs every check itself. When the tests pass, stop
  and answer with one short line describing the change.
