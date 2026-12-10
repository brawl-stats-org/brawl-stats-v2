# 0004: Testing policy

- **Status**: Proposed (the player section is Louis's to confirm)
- **Date**: 2026-12-03
- **Deciders**: Lucas, Louis
- **Implemented by**: #120, #111

This record says what we test, what we do not and why, how tests are written, and how we
measure them. It is the reference for the scope lists in `pyproject.toml` ([tool.coverage.run] omit) and
`pipelines/setup.cfg` ([mutmut] do_not_mutate).

## Context

Tests were added where someone needed them, and the only measure was a line coverage
percentage over `pipelines/src`. That number hid three things:

- **Executed is not checked.** A test can run a line without asserting what it does. One of
  our fetch tests ran the "do not rewrite an unchanged file" line, so it counted as covered,
  yet a mutant that rewrote the file survived.
- **Lines hide branches.** On 2026-12-03, lines were at 55% but branches at 41%: an `if`
  whose `else` never runs counts as covered.
- **The scripts were not measured at all.** `vm.py`, which runs production every 30
  minutes, was at 0% without showing in the number.

At the same time, part of the code is not worth testing: terminal display, read-only
diagnostic tools, one-off migrations. Counting it dilutes the number, and testing it means
tests that assert mocks.

## Decision

### 1. We test by risk, not to a percentage

The question for a file is "what does a bug here cost?", not "is it covered?".

**In scope**, tested and measured:

| package | files | what a bug costs |
|---|---|---|
| common | `storage.py`, `cli.py`, `paths.py`, `gzip_helpers.py`, `pipeline_monitor.py` | R2 is the only backup: a sync bug can delete or overwrite irreplaceable data. `vm.py` trusts the exit codes. Notifications are how we learn a run failed. |
| reference | everything but the tools below | wrong numbers on the site (derive, tokens), a lost dump version (fetch, history), `literals.json` corrupted |
| player | everything (to confirm by Louis) | lost battles (the API only returns recent ones), wrong artifacts |
| scripts | `vm.py`, `sync_from_r2.py` | production orchestration, data recovery |

**Out of scope**, not counted and not mutated:

| file | why |
|---|---|
| `common/mem_profiling.py` | profiling helper for development |
| `reference/core/log.py` | terminal display only |
| `reference/tools/trace.py`, `tools/coverage.py`, `tools/check_texts.py` | read-only diagnostics run by hand |
| `scripts/battlelog_v1_to_v2_raw.py`, `scripts/snapshot_v1_to_v2_raw.py` | one-off migrations, done (#102) |
| `scripts/verify_determinism.py` | a check tool itself |

Out of scope means "not worth a test today", not "forbidden to test". Adding a new file
means deciding its scope: out of scope needs a row here and an entry in both lists
(`pyproject.toml` and `pipelines/setup.cfg`).

**Known gaps** (in scope, untested on 2026-12-03): `vm.py` (failure policy, degraded mode),
`pipeline_monitor.py` (notification content), most of `player` (#120, #92).

### 2. How tests are written

- **Expectations first.** Write what the code must do from its contract (decision records,
  `docs/`, docstrings, the function's purpose) before reading its body, then test those
  expectations. Tests written from the code check that the code does what it does; tests
  written from the expectation are the ones that catch where the code and the docs disagree.
- **No network, no real services.** R2 through an in-memory fake (`pipelines/tests/fake_s3.py`),
  HTTP through `httpx.MockTransport`, ntfy through a fake monitor.
- **No real player data.** The repository is public: player tests use synthetic data.
- **Reference data is pinned.** Tests needing the dump use one version of R2's history
  (`pipelines/tests/reference/pinned.py`, see `docs/reference/architecture.md`).
- **Irreplaceable files are never written by a test** (`pipelines/inputs/`, the history):
  tests write temp copies, and a guard checks the real file is unchanged where a tool could
  touch it.
- Tests mirror the packages: `pipelines/tests/<package>/`, scripts at `pipelines/tests/`.

### 3. How we measure

**Coverage, lines and branches, in-scope files only.** `pytest --cov` reads its scope from
`[tool.coverage.run]`.

- Locally, `uv run pytest --cov --cov-report=html` writes `htmlcov/index.html`: every file,
  line by line, with the partial branches marked. It is the view to use while writing tests.
- On every PR, CI posts one table: lines, branches and total per package. Total counts lines
  and branches together; it is the number `fail_under` checks.

**Mutation testing, by hand, while writing tests.** mutmut changes the code one small
mutation at a time and checks that a test fails. It answers what coverage cannot: would the
tests notice a bug? After writing the tests of a module, run it on that module and go through
the survivors: each one is a missing test or an equivalent mutant (a change with no
observable effect).

```bash
pipelines/scripts/mutate.sh reference/fetch.py
```

The script takes a module or package path, empties `.mutants/`, runs mutmut on it and opens
`mutmut browse`: pick the file on the left, its survivors are on the right. The other files
show as "not checked". Run one module at a time: a full run lists thousands of survivors
that no one triages.

**No blocking threshold yet.** It is set in #120, once player has tests, from a CI run: on
the total, per package or overall (decided then). The mutation score never blocks and is not
tracked over time: equivalent mutants make a number noise, and the survivors are only useful
to the person who just wrote the tests.

### 4. mutmut on this layout

Four things make mutmut work here, all set up already:

- **Run from `pipelines/`.** mutmut only recognizes a source folder named `src/` (it names
  each mutant after its import path), so its config is `pipelines/setup.cfg`, not
  `pyproject.toml`, and it runs from that folder.
- **Its working copy is `.mutants/` at the root.** It must sit one folder below the root:
  `common/paths.py` finds the root from its own path, and the tests read the pinned dump in
  `data/`. mutmut does not remove files deleted from the source: after deleting or renaming a
  test or a module, delete `.mutants/`.
- **Output is not mutated.** Lines that only print or log (`print(`, `log.*(`,
  `monitor.log_*(`) are skipped, and so are case changes of strings (`"utf-8"` to
  `"UTF-8"`): their survivors only said that no test reads the terminal. Notifications stay
  mutated, their content is a contract. A string a test checks exactly is still caught by
  the `"XX…XX"` mutation. The message of `raise Unresolved(...)` is skipped for the same
  reason: the walker catches it and returns None, nothing reads it.
- **The golden fixture.** For each mutant, mutmut reruns only the tests that called the
  mutated code. The golden tests share one derive build per module, credited to the first
  test only, so the other goldens never ran against a mutant: 381 mutants looked like
  survivors although a golden test catches them. Under mutmut the build is per test
  (`artifacts_scope` in `test_golden.py`).

A full run: 7 082 mutants, ~2.5 minutes on 16 cores.

## Measured on 2026-12-04

Coverage from CI on #133, mutation from a full local run on 2026-12-03.

| package | lines | branches | total | mutation score | mutants without a test |
|---|---:|---:|---:|---:|---:|
| common | 75% | 67% | 74% | 76% | 136 |
| reference | 88% | 79% | 86% | 83% | 333 |
| player | 27% | 14% | 24% | 76% | 2 755 |
| scripts | 22% | 12% | 19% | not mutated | |

## Alternatives considered

**Aim for 100% coverage.** Rejected: coverage measures execution, not checking, and once it
is a target tests get written to move the number. The last points are display and tools,
tested through mocks that break on every refactor.

**Line coverage only.** Rejected: it reported 55% where branches were at 41%.

**Count every file.** Rejected: diagnostic tools and migrations dilute the number, and the
number stops meaning "how well the code that matters is tested".

**Mutation testing as a PR gate.** Rejected: minutes per run, and equivalent mutants make a
hard threshold noise.

**Mutation testing on a schedule in CI.** Rejected: a weekly score in a job summary is read by
no one, and triaging hundreds of survivors from it is not a task anyone does. The survivors
matter while the tests of a module are being written.

**pytest-gremlins** (a pytest plugin, no `src/` constraint). Not chosen: a year old with one
main maintainer, fewer kinds of mutations, and its speed gain does not matter at 2.5 minutes
a run. mutmut's only issue here was the layout, solved by running from `pipelines/`.

**A custom report script** (per package coverage and mutation tables). Removed: the HTML
report is the better local view, the PR table is a few lines of shell, and the mutation
numbers are not tracked.

## Consequences

- Every new file gets a scope decision, recorded here when it is out of scope.
- The PR coverage comment is per package: each owner reads their own numbers.
- The numbers are lower than before (branches, scripts counted) and closer to the truth.
- mutmut's workarounds live in `pipelines/setup.cfg` and `test_golden.py`; removing either
  silently makes the mutation results wrong.
