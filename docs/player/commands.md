# Commands

Everything goes through one CLI: `uv run player <command>`.

| command | does | reads | writes |
|---|---|---|---|
| `fetch --battlelogs` | collects the last battles of every tracked player, merged into today's file | API, today's raw file | `data/raw/battlelogs/{day}.json.gz` |
| `fetch --snapshots` | collects the profile of every tracked player | API | `data/raw/snapshots/{day}.json.gz` |
| `derive` | rebuilds every artifact from all raw files | `data/raw/` | `data/artifacts/` |
| `upload --battlelogs` | sends today's raw battlelog file | `data/raw/battlelogs/` | R2 `raw/battlelogs/` |
| `upload --snapshots` | sends today's raw snapshot file | `data/raw/snapshots/` | R2 `raw/snapshots/` |
| `upload --artifacts` | replaces the remote artifacts with the local ones | `data/artifacts/` | R2 `artifacts/` |

`{day}` is today's UTC date (`YYYY-MM-DD`). `--battlelogs` and `--snapshots` can be
combined in one `fetch`, and the three `upload` flags in one `upload`.

Other flags:

- `fetch --remote-fallback`: when today's battlelog file is missing locally, start from
  the copy in R2 instead of an empty file. Without it, `fetch` never touches R2.
- `upload --execute`: actually upload. Without it, `upload` is a dry run that prints what
  it would send.
- `-v`, `--verbose`: details of every step.
- `--notify-errors`, `--notify-success`: see below.

## The pipeline contract

The three commands follow the contract of `common.cli.run_pipeline`, like every pipeline
command in the repository:

- They log to `data/pipeline.log`.
- `--notify-errors` sends an ntfy notification on failure, `--notify-success` one on
  success, with the stats the command returns (topic from `NTFY_TOPIC` in `.env`).
- The exit code is `0` on success, `1` on failure. An orchestrator only reads the code.

API maintenance is not a failure: `fetch` sends a warning, logs it and exits with `0`.

## On the VM

The crontab (`docs/VM_DEPLOYMENT.md`) runs `pipelines/scripts/vm.py`:

```
*/30 * * * *   vm.py --battlelogs --upload-r2 --notify-errors    (skipped during hour 21)
0 21 * * *     vm.py --battlelogs --snapshots --reference --upload-r2 --notify-errors
```

So battlelogs are collected every 30 minutes, and snapshots once a day at 21:00 UTC, in
the same run as the reference data. The hour check skips both runs of hour 21, so there
is no run at 21:30 (#110).

`vm.py` starts each step as a separate process, in this order:

1. Checks that R2 is reachable. If not, the run goes on **local-only**: no remote
   fallback, no uploads, and a warning. Collection must never wait for R2, because a
   missed run can lose battles (the API only returns the last 25).
2. `player fetch --battlelogs --remote-fallback`, then `player upload --battlelogs --execute`.
3. `player fetch --snapshots`, then `player upload --snapshots --execute` (daily run only).
4. `player derive`, then `player upload --artifacts --execute`.
5. The reference steps (daily run only, `docs/reference/commands.md`).

A failed `fetch` or `derive` stops the run with exit code `1`. A failed upload only logs
an error: the data is safe locally. The next run sends today's battlelog file and the
artifacts again. A failed snapshot upload is not retried, since the next one sends the
next day's file. Run `player upload --snapshots --execute` by hand before midnight UTC:
the command only sends today's file.

So artifacts are rebuilt after every successful collection, every 30 minutes.

## Examples

```bash
uv run player fetch --battlelogs -v           # collect locally, no R2
uv run player derive -v                       # rebuild data/artifacts/
uv run player upload --artifacts              # dry run: what would be sent
uv run pipelines/scripts/sync_from_r2.py --execute   # get the data from R2 first
```

Uploading from a local machine is possible but never needed: the VM is the only writer.
