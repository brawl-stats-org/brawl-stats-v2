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

Artifacts are gzipped JSON, stored and served compressed (`artifacts.md`, "Encoding"):
the stored column is what a browser downloads, the JSON column what it reads.

| artifact | files | stored (gzipped) | JSON |
|---|---|---|---|
| `accounts.json.gz` | 1 | 43 KB | 0.27 MB |
| `players/{TAG}.json.gz` | 17 | 132 KB (8 KB each on average) | 0.66 MB |
| `battles/{YYYY-MM}.json.gz` | 10 | 2.9 MB | 9.6 MB |
| one month, 2026-11 | 1 | 491 KB | 1.55 MB |
| `names.json.gz` | 1 | 23 KB | 0.11 MB |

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

`player upload --artifacts` sends only the files whose content changed (their MD5 differs
from the remote ETag, `common.storage.mirror_dir`): `derive` is deterministic, so an
unchanged file is byte-identical. A 30-minute run sends the current month of battles and
`names.json` when a new id shows up, plus the listing it compares against: 2 to 3 writes.
The 21:00 run also sends every player file and `accounts.json`, the new snapshot being in
them. About 3,500 writes a month for 17 players, where re-uploading everything every run
cost about 90,000 (#108).

Each tracked player adds about 30 writes a month (one file, once a day), so the free tier is
far from what the number of players can reach.
