# Architecture

## Layers

```
data/raw/battlelogs/        [1] raw API responses, one gzipped file per UTC day. Written by
data/raw/snapshots/             `player fetch` only, never edited. Git-ignored, backed up to R2.
data/artifacts/             [2] what the front receives. Built by `player derive` only.
                            Git-ignored, served from R2 (`artifacts/`).
pipelines/inputs/player/    hand-written inputs: tracked.json. Versioned.
```

`data/artifacts/` can always be rebuilt from `data/raw/` with `player derive`, and the
result is byte-identical for the same input. The raw layer is the source of truth: when an
artifact is wrong, it is rebuilt, never patched (`docs/decisions/0000-project-foundations.md`).

## Data flow

```
tracked.json ──> fetch ──> data/raw/ ──> derive ──> data/artifacts/
                   │           │                         │
             Brawl Stars API   └──────── upload ─────────┘──> R2
```

1. `fetch` expands the tracked clubs into player tags, calls the API for each player and
   writes today's raw file (`collection.md`).
2. `derive` reads every raw file and rebuilds every artifact (`artifacts.md`).
3. `upload` sends today's raw files and the whole artifacts directory to R2.

Each step is a separate command and a separate process: on the VM, `vm.py` chains them
(`commands.md`), so a crash or a memory peak in one step cannot take the others down.

## Package map

```
pipelines/src/player/
  cli.py            `player fetch | derive | upload`. Parses flags, calls run(), nothing else.
  fetch.py          collection: tracked tags, battlelogs, snapshots. run() -> stats
  derive.py         artifact generation, one gen_* function per artifact. run() -> stats
  upload.py         today's raw files and the artifacts to remote storage. run() -> stats
  api.py            API client: retries, maintenance, 404s. Reads its config on first call.
  tracked.py        tracked.json and tag normalization
  paths.py          the package's paths, built from the common roots

  brawl_account.py                  BrawlAccount, Brawler: one player profile
  brawl_account_columnar.py         BrawlAccountColumnar: snapshots_core.json
  brawl_snapshot_detail.py          PlayerSnapshotDetail: snapshot_detail/{TAG}.json
  brawl_battlelog.py                BattleLog, BattleLogEntry: parsed battles
  brawl_battlelog_columnar.py       BattleLogColumnar: battlelog_core.json
  brawl_battlelog_duels_detail.py   BattleLogDuelsDetail: battlelog_duels_detail.json
```

It uses `common` for what every pipeline shares: the data roots (`common.paths`), remote
storage (`common.storage`), logging and notifications (`common.pipeline_monitor`), gzip
JSON (`common.gzip_helpers`), the memory profiler (`common.mem_profiling`) and the command
contract (`common.cli.run_pipeline`).

## Rules

These come from `docs/decisions/0001-pipeline-code-layout.md`; this is how they apply here.

- **The package never imports the reference package** (`reference`), and the reverse holds
  too. Joining player data to reference data belongs to a future third package.
- **The logic lives in the package, the CLI stays thin.** `cli.py` only turns flags into a
  `run()` call. Scripts call `fetch.run()`, `derive.run()` and `upload.run()` directly
  (`verify_determinism.py` calls `derive.run()`).
- **`run()` raises on failure and returns stats.** `common.cli.run_pipeline` turns that into
  a log line, a notification and the exit code.
- **Importing has no side effects.** Nothing reads `.env`, opens a connection or checks
  credentials at import: `api._config()` and the storage client are created on first use.
  `import player` works on a machine with no secrets.
- **Storage stays behind `common.storage`.** This package sees keys and local paths, never
  R2 or boto3. A remote key is the local path relative to `data/` (`common.paths.remote_key`).

## Checks

Unit tests cover only the raw format check so far (`pipelines/tests/player/`). Changes are
checked against real data:

- `uv run pipelines/scripts/check_raw.py`: checks that every raw file is in the format
  `derive` reads. Prints nothing and exits with `0` when all is fine, otherwise one line per
  bad file and exit code `1` (`--all` lists every problem). Rules: `player/raw_check.py`.
- `uv run pipelines/scripts/verify_determinism.py`: runs `derive` twice in separate
  processes, with different `PYTHONHASHSEED` and `TZ`, and compares the outputs byte for byte.
- For a refactor: copy `data/artifacts/` aside, run `player derive`, `diff -r` the two.
  A refactor must give identical files; an intended output change is its own commit, with
  before/after numbers.

## Adding things

| what | where |
|---|---|
| a tracked club or player | `pipelines/inputs/player/tracked.json` (`collection.md`) |
| an artifact | a model with `to_json()` (and `validate()` if columnar), a `gen_*` function in `derive.py`, a profiler stage in `derive.run()` (`artifacts.md`) |
| a field from the API | the model that parses it (`brawl_account.py`, `brawl_battlelog.py`); raw data already has it, so old days get it too |
| an API endpoint | `api.py` |
| a command or flag | `cli.py`, logic in the matching module |
| a path | `paths.py` |

A new artifact needs no new collection: it is built from the raw data already stored,
back to the first day.
