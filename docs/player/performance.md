# Performance

Measured on 2026-12-02 on the data of 2026-11-27: 17 players, 254 battlelog and 259
snapshot files (2026-03-14 to 2026-11-27).

## Raw data

| | size | growth |
|---|---|---|
| `raw/battlelogs/` | 9.1 MB | |
| `raw/snapshots/` | 18 MB | |
| total | 27 MB | about 0.1 MB a day for 17 players |

Raw files are gzipped JSON. They are small enough to keep forever
(`docs/decisions/0000-project-foundations.md`).

## Artifacts

Artifacts are stored as plain JSON. Cloudflare compresses JSON when it serves it, so what
a browser downloads is closer to the gzip column; how much depends on how the front
reaches R2 (to check with the front).

| artifact | stored | gzipped | rows |
|---|---|---|---|
| `battlelog_core.json` | 3.3 MB | 0.23 MB | 43,291 |
| `battlelog_duels_detail.json` | 34 KB | 3 KB | 525 |
| `snapshots_core.json` | 434 KB | 27 KB | |
| `snapshot_detail/` (17 files) | 45.3 MB | 1.4 MB | |
| one `snapshot_detail/{TAG}.json` | 2.7 MB on average | 84 KB | |

The files are written with a 2-space indent. Without it, `battlelog_core.json` goes from
3.3 MB to 1.3 MB; gzipped, the difference is small.

## Generation time and memory

`player derive`, measured with the stage profiler (`common.mem_profiling.StageProfiler`,
kernel peak RSS), on a laptop:

| stage | time | peak RSS | growth |
|---|---|---|---|
| tracked_tags | 1.06 s | 43.8 MB | +5.1 MB |
| battlelog_core | 4.68 s | 70.9 MB | +27.2 MB |
| battlelog_duels_detail | 0.00 s | 61.3 MB | +0 |
| snapshots_core | 0.97 s | 60.5 MB | +0 |
| snapshots_detail | 1.98 s | 91.2 MB | +30.9 MB |
| **total** | **8.7 s** | **91.2 MB** | |

The VM has 1 GB of RAM; the target is to stay under 300 MB. Python keeps freed memory, so
the peak of a stage includes what earlier stages left: the growth column is the cost of
each stage.

`tracked_tags` reads every snapshot file once more to list the tracked players
(`artifacts.md`), before the battlelog stage needs them.

History: before #34, `derive` took 24.5 s and peaked at 165 MB on a smaller dataset (#80).
Reading one raw file at a time (#86, #87, #89) brought it to 6.5 s and 104 MB.

## Remote storage

R2 bills writes (class A operations: PUT, COPY, LIST) beyond 1 million a month.

Each 30-minute run makes about 44 writes, almost all from the artifacts: every artifact
file is copied to a backup, then uploaded again, whether it changed or not
(`common.storage.replace_with_backup`). That is about 65,000 writes a month.

Each tracked player adds one `snapshot_detail` file, so 2 writes per run, about 2,900 a
month. The free tier holds about 340 players at this rate. Uploading only the artifacts
that changed would cut most of it (#108).
