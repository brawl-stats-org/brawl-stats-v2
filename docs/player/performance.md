# Performance

Measured on 2026-12-10 on the data of that day: 17 players, 267 battlelog files
(2026-03-17 to 2026-12-10) and 271 snapshot files (from 2026-03-14).

## Raw data

| | size | growth |
|---|---|---|
| `raw/battlelogs/` | 11 MB | |
| `raw/snapshots/` | 19 MB | |
| total | 30 MB | about 0.1 MB a day for 17 players |

Raw files are gzipped JSON. They are small enough to keep forever
(`docs/decisions/0000-project-foundations.md`).

## Artifacts

Artifacts are compact JSON. Until #130, R2 stores them uncompressed; what a browser
downloads once they are served gzipped is the gzip column.

| artifact | files | stored | gzipped |
|---|---|---|---|
| `accounts.json` | 1 | 0.27 MB | 43 KB |
| `players/{TAG}.json` | 17 | 0.66 MB (39 KB each on average) | 132 KB |
| `battles/{YYYY-MM}.json` | 10 | 9.6 MB | 2.9 MB |
| one month, 2026-11 | 1 | 1.55 MB | 491 KB |
| `names.json` | 1 | 0.11 MB | 23 KB |

A month of battles grows with the number of players and with the end-of-game stats (since
2026-11-11): 2026-11 is the first full month with them. Players' names are about 40% of a
month's gzipped size: they are the first thing to drop if the files get too big (decision
record 0003).

The previous format was 49 MB for the same data, 45 MB of it per-snapshot brawler values
(`snapshot_detail/`, now `players/` at 0.66 MB).

## Generation time and memory

`player derive`, measured with the stage profiler (`common.mem_profiling.StageProfiler`,
kernel peak RSS), on a laptop:

| stage | time | peak RSS | growth |
|---|---|---|---|
| snapshots | 2.31 s | 45.7 MB | +16.0 MB |
| battles | 3.84 s | 153.6 MB | +107.9 MB |
| names | 0.00 s | 138.9 MB | +0 |
| **total** | **6.2 s** | **153.6 MB** | |

The VM has 1 GB of RAM; the target is to stay under 300 MB. Python keeps freed memory, so
the peak of a stage includes what earlier stages left: the growth column is the cost of
each stage. The battles stage is bounded by the biggest month, not by the whole history
(`artifacts.md`): its cost grows with players and stats per month, not with time.

History: before #34, `derive` took 24.5 s and peaked at 165 MB on a smaller dataset (#80).
Reading one raw file at a time (#86, #87, #89) brought it to 6.5 s and 104 MB. The rework
of #125 (#128, #129) builds richer files (every player of every battle, stats, ids) in
about the same time: 14.6 s and 179 MB with both formats built side by side, 6.2 s and
154 MB once the old format was removed.

## Remote storage

R2 bills writes (class A operations: PUT, COPY, LIST) beyond 1 million a month.

Each 30-minute run copies every artifact file to a backup, then uploads it again, whether
it changed or not (`common.storage.replace_with_backup`): with 29 files, about 60 writes a
run, 90,000 a month.

Each tracked player adds one `players/` file, so 2 writes per run, about 2,900 a month, and
each month of battles adds one file. The free tier holds about 300 players at this rate.
Uploading only the artifacts that changed would cut most of it (#108).
