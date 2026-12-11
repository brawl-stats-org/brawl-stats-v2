# Commands

The commands for working on the repository: setup, the checks CI runs, tests and coverage,
mutation testing, and the scripts that check or fetch data. Every command runs from the
repository root, through `uv`.

What each pipeline command does (`player fetch`, `reference derive`, ...) is in
[player/commands.md](player/commands.md) and [reference/commands.md](reference/commands.md).
What runs on the VM, and when: [VM_DEPLOYMENT.md](VM_DEPLOYMENT.md).

## Setup

```bash
uv sync                  # the virtual environment, from uv.lock
cp .env.template .env    # then fill in the values
```

`.env` is only needed for what talks to the outside: the API (`player fetch`, through the
proxy), R2 (uploads, `sync_from_r2.py`, the reference tests' pinned dump) and ntfy
(notifications). The checks and most tests run without it.

## The checks CI runs

Every pull request runs these four; a PR is only merged green. Run them before pushing:

```bash
uv run ruff check .                # lint
uv run ruff format --check .       # formatting (uv run ruff format . fixes it)
uv run basedpyright --warnings     # type check
uv run pytest                      # tests
```

## Tests

```bash
uv run pytest                                          # everything
uv run pytest pipelines/tests/player                   # one folder
uv run pytest pipelines/tests/player/test_names.py     # one file
uv run pytest -k merge                                 # tests whose name matches
uv run pytest -x -q                                    # stop at the first failure, short output
```

Tests use no network and no real player data: R2 is an in-memory fake
(`pipelines/tests/fake_s3.py`), player tests use small inline samples. The reference tests
that need the BrawlAPI dump run on a pinned version: they download it from R2 the first
time (so they need `.env`) and skip without it, which is why CI's numbers without R2
secrets are lower than a local run. How tests are written and what is in scope:
[decisions/0004-testing-policy.md](decisions/0004-testing-policy.md).

### Golden tests

Both pipelines have a golden test: their derive run on a fixed input, compared with expected
output committed in the repository. When one fails because the output changed on purpose,
regenerate the expected files and **read their diff** before committing it with the change:

```bash
uv run python pipelines/tests/player/regenerate_player_golden.py   # player derive
uv run python pipelines/tests/reference/regenerate_golden.py       # reference derive
git diff pipelines/tests/*/golden/
```

Never regenerate just to turn a test green: a golden regenerated without reading its diff
freezes whatever the code does, bugs included. The player golden's input is real raw days,
anonymized; changing it (`anonymize_player_golden.py`) is rare and needs the real raw data.
Details: [player/golden-tests.md](player/golden-tests.md), and "Tests" in
[reference/architecture.md](reference/architecture.md).

## Coverage

```bash
uv run pytest --cov --cov-report=html          # then open htmlcov/index.html
uv run pytest --cov --cov-report=term-missing  # in the terminal, with the missed lines
```

The HTML report is the one to read while writing tests: every file, line by line, with the
partial branches marked. Coverage counts lines and branches, on the files in scope only
(`[tool.coverage.run]` in `pyproject.toml`). CI posts the same numbers per package on every
pull request.

## Mutation testing

```bash
pipelines/scripts/mutate.sh player/battles/merge.py   # one module
pipelines/scripts/mutate.sh player/battles            # one package
```

It changes the code one small mutation at a time and checks that a test fails, then opens
`mutmut browse`: pick the file on the left, its survivors are on the right. Each survivor is
a missing test or an equivalent mutant (a change with no visible effect). Run it on the
module you just tested, one at a time: a full run lists thousands of survivors no one
triages. Details and the setup quirks: [decisions/0004-testing-policy.md](decisions/0004-testing-policy.md).

Without `browse` (to script it, or in a terminal it cannot open in), from `pipelines/` after
a run:

```bash
uv run mutmut results                                    # the survivors, one per line
uv run mutmut show player.battles.merge.x_merge_copies__mutmut_13   # one mutant's diff
```

A line that must never be mutated takes a `# pragma: no mutate` comment; patterns and
mutation types skipped for the whole project are in `pipelines/setup.cfg`.

## Data

```bash
uv run pipelines/scripts/sync_from_r2.py             # compare data/ with R2 (dry run)
uv run pipelines/scripts/sync_from_r2.py --execute   # download what differs
uv run pipelines/scripts/check_raw.py                       # every raw player file in the format derive reads
uv run pipelines/scripts/verify_determinism.py              # player derive twice, byte-identical outputs
uv run pipelines/scripts/read_json_gz.py data/artifacts/names.json.gz --pretty   # read a .json.gz
```

`data/` is git-ignored and R2 is its backup: sync before working on real data. `check_raw.py`
prints nothing and exits with 0 when every file is fine. `verify_determinism.py` runs
`player derive` in two processes with different hash seeds and time zones and compares the
outputs: run it after a change to `derive`. Artifacts and raw files are gzipped JSON:
`read_json_gz.py` prints one (`--pretty` to indent), or writes it with `-o file.json`, never
over an existing file unless given `--force`.

## What is in pipelines/scripts/

Not everything there is meant to be run again. Three scripts are **one-off migrations**,
already run on every copy of the data and kept for the record: running one again does
nothing useful at best.

| script | kind | what for |
|---|---|---|
| `vm.py` | **in use**, VM cron | runs the pipelines every 30 minutes (`VM_DEPLOYMENT.md`) |
| `vm_deploy.sh` | **in use**, VM cron | pulls the `deploy` branch onto the VM |
| `sync_from_r2.py` | **in use**, by hand | compares `data/` with R2, downloads what differs |
| `check_raw.py` | **in use**, by hand | checks the format of every raw player file |
| `verify_determinism.py` | **in use**, by hand | checks that `player derive` is deterministic |
| `mutate.sh` | **in use**, by hand | mutation testing of one module |
| `read_json_gz.py` | **in use**, by hand | prints a `.json.gz` file (artifact or raw) as JSON |
| `battlelog_v1_to_v2_raw.py` | one-off, done (#102) | converted v1 raw battlelogs to the v2 format |
| `snapshot_v1_to_v2_raw.py` | one-off, done (#102) | converted v1 raw snapshots to the v2 format |
| `restore_snapshot_brawler_ids.py` | one-off, done (#148) | restored the brawler ids of the v1 snapshots |

A new one-off goes there too, with its issue number in its docstring and a row here.

## Running the pipelines locally

```bash
uv run player derive            # rebuild data/artifacts/ from data/raw/
uv run reference derive         # rebuild data/reference/ from the dump
uv run player upload --artifacts   # dry run: what an upload would send
```

Uploads are dry runs unless given `--execute`. Collecting (`player fetch`) needs the API
proxy and normally runs on the VM only.
