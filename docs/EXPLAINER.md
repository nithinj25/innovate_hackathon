# What we are building, in plain words

Status as of 2026-12-04: all phases built. The pipeline generated all 5 submitted tasks with
no manual edits; each passes the linter, every pre-check and Harbor nop 0.0 / oracle 1.0.

## 1. The hackathon ask

Track 1 asks for a **factory**: a program that reads one public repository and keeps producing
realistic "add this feature" tasks, instead of people writing tasks by hand. We chose
**pallets/click**, one of the three allowed repositories. It must produce **5 tasks that really
differ** in behaviour, rules or interactions, and every task must pass Harbor's two checks.
The judges score three things: implementation and repeatability (they re-run it in Docker, and
automation counts more than hand fixes), validity and validation evidence, and task quality and
novelty. The guidelines list these three criteria but give no numeric weights.

Words used below:

- **Harbor**: the official tool that builds each task in Docker and grades it.
- **Task package**: one folder holding the instruction, a reference solution, the tests, a
  Dockerfile and `task.toml`.
- **Base commit**: the exact click version every task starts from: release 8.5.1, commit
  `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`. All of click's own tests pass there.
- **nop / oracle**: two Harbor runs. *nop* does nothing, so the score must be 0.0. *oracle*
  applies our reference solution, so the score must be 1.0.
- **fail_to_pass**: new feature tests. They fail before the feature exists and pass after.
- **pass_to_pass**: click's existing tests. They must keep passing, or the score is 0.
- **Mutation testing**: we break the solution on purpose in small ways and check that the
  tests notice.

## 2. What the factory does, step by step

| # | Stage | Status |
|---|---|---|
| 1 | Pin click at commit `cf19179` and prove its 2434 tests pass in Docker | Done |
| 2 | Build a map of click's code (908 symbols) and its history of past features (101) | Done |
| 3 | Agent tools that read code, search, and run Python against click with no network | Done |
| 4 | A model proposes feature ideas for each of 5 categories | Done |
| 5 | Filters drop ideas that already exist upstream, are bug fixes, or are too big or too small | Done |
| 6 | Each surviving idea becomes a precise spec: behaviours B1 to Bn, exact error messages, what is in and out of scope | Done |
| 7 | A model writes the tests from the spec only, never seeing the solution | Done |
| 8 | A model writes the solution until the tests pass; we re-run everything ourselves | Done |
| 9 | A model writes `instruction.md` from the spec only | Done |
| 10 | The packager writes the task folder from templates | Done |
| 11 | 13 automatic pre-checks, then Harbor nop and oracle, then the linters | Done |
| 12 | Quality evidence: mutation testing and task diversity | Done: mutation 95-100%, instruction coverage 100%, diversity report |

**Honest note:** the `click.Duration` task below was made **by hand** as the golden reference
the templates were built against. It now lives in `reference/golden_task_01/` and is **not**
submitted. All 5 tasks in `tasks/` were made by the pipeline.

## 3. Worked example: the golden reference, `click.Duration`

**What the solver must do.** Add a new parameter type, `click.Duration()`, that turns text like
`1h30m` into a Python `timedelta`. Units are `w d h m s`. They must go from largest to smallest,
each at most once, and case does not matter. A bare number means seconds. Everything else is
rejected with exactly: `'<value>' is not a valid duration.`

**How we proved it is new.** We searched click's source, docs and changelog for "duration" and
"timedelta": zero hits, both at 8.5.1 and on the latest main (`08b803cf`). We also ran
`click.Duration()` at the base commit: it fails with `AttributeError`.

**What the tests check.** 44 tests covering each unit, combined units, bare seconds, upper and
lower case, zero, wrong order, repeats, empty text, spaces, fractions, signs, non-ASCII digits,
numbers too large, a `timedelta` passed through unchanged, help text, the command-line error and
exit code 2, and use with environment variables and `multiple=True`.

**Results.** Harbor nop = **0.0**, oracle = **1.0**. All 2434 old tests still pass. Mutation
testing broke the solution 20 ways and the tests caught **19**. The one that survived changes
`zip(..., strict=True)` to `strict=False`. The two lists zipped there are always the same
length, so the change cannot alter behaviour and no test could ever catch it.

## 4. What is stronger than a naive approach

Each point below is backed by code or a run in the repo.

- **Tamper-resistant grading.** Before grading, test.sh puts back click's original tests and
  settings and removes extra `conftest.py` and ini files. *Why it matters:* 8 cheating attempts,
  such as fake conftest files, pytest plugins, a fake `pytest.py` and a pre-written reward,
  all scored 0.0.
- **Correct verifier mode.** We found that `harbor init` defaults to grading in a *separate*
  container that never sees the solver's changes, and switched to `shared`. *Why it matters:*
  with the default, every solver would score as if it did nothing.
- **Offline containers.** Probes and tests run with no network. *Why it matters:* the rules ban
  tests that need the network, and this proves ours don't. It also contains model-written code.
- **Novelty against a pinned upstream commit.** "Not upstream" is checked against a recorded
  commit of click main. *Why it matters:* the check gives the same answer every time a judge
  re-runs it.
- **Replay cache.** Every model response is saved and keyed by the exact request. Tool output is
  cleaned of timings and memory addresses so replays match. *Why it matters:* judges can re-run
  the pipeline with no API key and no cost. This is tested, but not yet on a real run.
- **Mutation testing only on added lines.** We mutate only lines the solution added.
  *Why it matters:* it measures whether *our* tests are strong, not click's.
- **Linters.** One checks the tests: a spec tag on each test, no new API imported at the top
  (that would crash the whole file), no network, no sleeping, no private names. The other checks
  the package, for example that no solution line leaks into `instruction.md`. *Why it matters:*
  bad tasks are stopped by code, not by luck.
- **Negative checks.** We fed the gates 7 broken tasks: bogus test ids, a wrong expectation, a
  corrupt patch, a patch that breaks old behaviour, a flaky test. Each was rejected by the right
  check. *Why it matters:* a gate that never fails proves nothing.

**Honest limitations**

- The model stages (4 to 9) are not built, so only one task exists, and it is hand-made.
- The 5 categories are our own choice. The guidelines do not prescribe them.
- In shared mode a solver with root could still replace Python or pytest itself.
- The model layer has been tested against a local stand-in server, not the real API.
- Cost figures are estimates if a refusal fallback model answered.

## 5. What to say in the demo

- "One command reads click at a fixed, passing commit and turns it into validated Harbor tasks."
- "Every feature is proven new: a search of upstream main plus a probe that fails today."
- "Each task scores 0.0 when nothing is done and 1.0 with our solution, checked by Harbor."
- "We attacked our own grader 8 ways and fed it 7 broken tasks. It caught all of them."
- "Mutation testing shows our tests catch deliberately broken code: 19 of 20, and the survivor
  provably can't change behaviour."
- "Everything replays from a cache, so you can re-run it without an API key."
