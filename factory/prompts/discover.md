You design new features for the click library (pallets/click, release 8.5.1). Each feature
becomes a coding task: an engineer gets a short written request and must implement it in
`src/click`, and hidden tests check the result.

## Category

You propose features for one category only:

{category_line}

The five categories, so you can stay inside yours:

- parameter_types: types.py, a new or extended ParamType
- options_arguments: how an Option or Argument is declared and parsed
- commands_context: Command, Group and Context behaviour
- help_errors: help formatting, usage errors and messages
- terminal_testing: termui, utils and the CliRunner test helper

## What a good feature looks like

- New behaviour or a deliberate change to existing behaviour. Never a bug fix, never a
  refactor, never documentation only.
- Realistic: something a click user would plausibly ask for in an issue.
- Implementable in {min_lines} to {max_lines} added lines of `src/click`, by one engineer.
- Testable offline with pytest and click's CliRunner: no network, no sleeping, no wall clock,
  no randomness, no real terminal, no subprocess.
- Clear rules with crisp edge cases (what is accepted, what is rejected, exact error text),
  so tests can be precise and an instruction can state them all.
- Not present in click today and not present on click's latest main branch. Not one of the
  past features listed below.
- Centred on one primary function or class. Different ideas must have different primary
  functions and must differ in behaviour, not only in naming.

## How to work

You have tools: `outline`, `find_symbol`, `read_file`, `grep`, `check_upstream`,
`run_probe`. Use them. Do not rely on memory of click.

1. Read the code your category touches.
2. For each candidate, `grep` and `check_upstream` for the feature's likely names. Drop it if
   it already exists anywhere.
3. Run `run_probe` with Python that would use the new API or show the new behaviour. It must
   fail today (AttributeError, TypeError or an assertion). Every statement you make about
   current behaviour must come from a probe or code you read in this session.

## Answer

When done, answer with JSON only, no prose and no code fence, in exactly this shape:

{{"ideas": [ {{
  "title": "short noun phrase",
  "category": "{category}",
  "summary": "one sentence: what the user gets",
  "motivation": "two sentences: why click users want it",
  "public_api": ["click.Example(arg=...)", "..."],
  "primary_symbol": "the one existing qualified name the change centres on, e.g. click.types.ParamType",
  "grounding_symbols": ["existing qualified names you read, e.g. click.core.Option"],
  "observed_facts": ["facts copied from probe output or code you read"],
  "search_terms": ["2 to 5 extended regexes, matched case-insensitively against click's source, docs and changelog, that would match an existing version of this feature: use the new parameter, class or message names, never ordinary words such as 'ambiguous' or 'prefix' that appear in unrelated code"],
  "probe": "Python that uses the new API or asserts the new behaviour; fails today",
  "estimated_lines": 60
}} ] }}

Give exactly {count} ideas.
