# Demo video script (about 6 minutes)

Record in a terminal at 100-110 columns, large font. Commands are run from the repository
root with Docker running. Timings are what we measured; cut waits in editing.

## 0:00 The problem (30 s)

Say: "Track 1 asks for a factory, not hand-made tasks. Ours reads pallets/click at release
8.5.1 and produces Harbor task packages: new features, hidden tests, a reference patch, and
an instruction, with every gate checked by code."

Show `README.md` (the "How a task is made" list).

## 0:30 The pipeline (60 s)

Show `docs/TECHNICAL.md`, section "Phase 5-6: construction pipeline", the graph:

    spec -> tests -> implement --ok--> split -> instruct -> package -> validate
                        +--fail--> arbiter --fault=test--> tests (once) -> implement

Say: three points.
1. Context is layered: a code map, module summaries and the changelog history, then exact
   code through tools. Claims about current behaviour must come from probes.
2. Roles are isolated: the test writer never sees the solution; the instruction writer sees
   only the spec.
3. The model's "done" is ignored. The factory re-runs everything itself.

## 1:30 One task, end to end (90 s)

    ls tasks/task_04 tasks/task_04/*
    cat tasks/task_04/instruction.md | head -40
    head -40 tasks/task_04/tests/test_task04_*.py
    cat tasks/task_04/task.toml

Point out: the `@pytest.mark.spec("Bn")` tags, the full 40-character base commit, the
`environment_mode = "shared"` setting.

## 3:00 Repeatability: replay with zero model calls (60 s)

    make replay TASKS=task_04      # about 2.5 minutes; cut the middle

Show the final lines: `5 calls (5 cached), 0 output tokens, $0.00` and
`validate: lint ok, precheck ok, nop 0.0, oracle 1.0`. Say the package is byte-identical to
the live run's (`reports/replay_task04.log`).

## 4:00 The judges' command (45 s)

    harbor run -p tasks/task_02 -a nop    -k 1 -o out/nop    --no-delete -y
    harbor run -p tasks/task_02 -a oracle -k 1 -o out/oracle --no-delete -y

Show the rewards 0.0 and 1.0. Mention `make validate` does this for all five
(`reports/validate.log`).

## 4:45 Evidence (60 s)

    cat reports/run/summary.md
    make lint-tasks
    cat reports/mutate_task01.log reports/mutate_task02.log reports/mutate_task03_05.log
    cat reports/quality.log
    cat reports/solvability.log

Say: 99 of 100 mutants killed (the survivor is equivalent); every behaviour is quoted
verbatim in its instruction; a smaller, different model (Haiku) solved the tasks from the
instruction alone; five categories, no shared primary function.

## 5:45 Honesty (15 s)

Show `MANUAL_FIXES.md` (no edits to generated output) and the "Failure cases" list in
`docs/TECHNICAL.md`: the first live run's failures were fixed in pipeline code, not in output.
