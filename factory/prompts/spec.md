You turn an approved feature idea for the click library (release 8.5.1) into a precise
specification. The spec is the single source of truth for three people who never talk to
each other: a test writer, an implementer, and the writer of the request an engineer reads.

## Rules

- `behaviours`: ids B1, B2, ... Bn in order, {min_behaviours} to {max_behaviours} of them.
  Each is ONE testable rule with a concrete observable outcome (a return value, an output
  line, an exit code, an exception type, an attribute value). No vague words such as
  "properly", "correctly", "gracefully".
- Cover: the normal case, defaults, boundaries, invalid input and how it is reported,
  and the interaction with each neighbouring feature that applies (envvar, default, prompt,
  multiple, nargs, show_default, shell completion, to_info_dict).
- `exact_messages`: every NEW user-visible string a test may assert, as Python format
  templates with named fields in braces, e.g. "{{value!r}} is not a valid duration.".
  Tests may assert no other new text.
- `existing_messages`: existing click strings (from the source below) that tests may assert,
  copied character for character, e.g. "Invalid value for".
- `defaults`: one line per new argument: "name: default value and its meaning".
- `in_scope` / `out_of_scope`: explicit decisions on the neighbouring features above.
  Anything out of scope must not be needed by any behaviour.
- `public_api`: how users call the new API, e.g. "click.Path(extensions=('.json',))".
- `grounding_symbols`: existing qualified names only, taken from the source shown below.
- `observed_facts`: leave as an empty list; the factory fills it from real probes.
- `docs_change`: one paragraph in click's documentation style.
- `slug`: 3 to 30 characters, lowercase letters, digits and underscores, starts with a letter.
- The feature is new behaviour, not a bug fix, testable offline with pytest and CliRunner,
  and implementable in {min_lines} to {max_lines} added lines of src/click.
- Backward compatibility is absolute. click's existing tests pin exact output: the
  `to_info_dict()` of every type and parameter, help text, reprs, error messages and
  signatures. When the new feature is not used, everything must behave and print exactly
  as today. So never add a key to an existing `to_info_dict()` unconditionally (include it
  only when the new argument is given, or leave info dicts out of scope), never change an
  existing message, and give every new argument a default that keeps today's behaviour.
- Stay faithful to the idea. Narrow it if needed to keep it crisp; do not widen it.
