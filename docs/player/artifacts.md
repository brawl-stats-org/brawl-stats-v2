# Artifacts

`player derive` reads every raw file and writes `data/artifacts/`, which R2 serves under
`artifacts/`. Nothing in it is edited by hand or kept between runs: each run rebuilds every
file from `data/raw/`. Why the files look like this: decision record 0003.

| file | holds | built by |
|---|---|---|
| `accounts.json.gz` | every tracked player's account, one row per snapshot | `player/snapshots/accounts.py` |
| `players/{TAG}.json.gz` | one player's account details and brawlers, over time | `player/snapshots/history.py` |
| `battles/{YYYY-MM}.json.gz` | every battle of a month, every player in it | `player/battles/` |
| `names.json.gz` | every id the API has shown, with its names | `player/names.py` |

Everything is stored by **id** (brawlers, items, gears, skins, maps, modes), the ids of the
reference data. Names come from the reference data, or from `names.json.gz` for an id it
does not have yet. Files are gzipped compact JSON ("Encoding" below), times are Unix seconds
(UTC), and keys are snake_case (`highest_trophies`, `damage_dealt`).

To read one by hand: `uv run pipelines/scripts/read_json_gz.py data/artifacts/names.json.gz`
(`--pretty` to indent, `-o file.json` to write it out).

## Encoding

Every artifact is a `.json.gz`, the same way on disk and on R2: its JSON, compact (no
indentation, non-ASCII kept as is), then gzipped. A month of battles is 1.55 MB of JSON and
491 KB gzipped.

**Served as JSON.** R2 stores each artifact with `Content-Type: application/json` and
`Content-Encoding: gzip` (`storage.GZIPPED_JSON`). A browser downloads the compressed bytes
and decompresses them on its own: `fetch(url).then(r => r.json())` works, the URL ending in
`.json.gz` or not. A client that does not accept gzip gets the JSON decompressed by
Cloudflare (checked on the bucket's public URL, 2026-12-11). A site served from another
domain will need a CORS policy on the bucket (R2 bucket settings) to fetch them.

**The same bytes on every machine.** The upload only sends a file whose content changed,
comparing its MD5 with the remote one, so an unchanged artifact must compress to the same
bytes on every run and every machine. Two things would break that, and both are handled in
`common.gzip_helpers.compress_deterministic`:

- the gzip header holds a modification time: it is set to 0;
- Python's own `gzip` uses the zlib its build was linked with, and builds differ: Fedora's
  zlib-ng and Ubuntu's zlib 1.3.2 give different bytes for the same file, both valid. So
  artifacts are compressed with the `zlib-ng` package, whose compressor is inside its wheel
  and pinned in `uv.lock`.

Checked to give identical bytes on Fedora and on the VM (Ubuntu), both **x86_64**, on
2026-12-11; a test fixes the expected bytes of a sample (`test_gzip_helpers.py`), so CI
checks it on every pull request. **Not checked on another architecture** (ARM, Apple
Silicon): the compressor has code paths per CPU. Before relying on it there, compress one
file on both and compare the bytes. If they differ, nothing breaks, but the comparison of
that machine's artifacts with R2's says "changed" for every file. Bumping `zlib-ng` in
`uv.lock` can also change the bytes: every artifact is then uploaded once more.

## Who is in them

The **tracked players are the players of the raw snapshots**: every tag that appears in any
snapshot file. `derive` builds from what is in `data/raw/`, never from `tracked.json`, so the
same raw data always gives the same artifacts. A player added to the tracked list counts
from their first snapshot (the next 21:00 run), for every battle already collected with them
in it too.

## Snapshots: states over time

A snapshot is a picture of a player's account, taken about once a day. How each value is
stored depends on how often it changes (decision record 0003, section 2).

### accounts.json.gz

One row per tracked player per snapshot, every value as a **series** (its value at that
snapshot). These values change in up to half of the snapshots, the whole file is small, and
a series is drawn as a chart directly. It holds every player, so a page comparing players
loads one file.

```json
{
  "lists": {"player": ["#2L0U0PGRL", "#LLJGJQVY", ...]},
  "accounts": {"n": 3051, "time": [1773531472, ...], "player": [0, 1, ...], "trophies": [...], ...}
}
```

Columns: `time`, `player` (index into `lists.player`), `trophies`, `highest_trophies`,
`victories_3v3`, `victories_solo`, `victories_duo`, `exp_level`, `exp_points`, `fame`,
`total_prestige_level`, `ranked_elo`, `ranked_rank`, `highest_season_ranked_elo`,
`highest_season_ranked_rank`, `highest_all_time_ranked_elo`, `highest_all_time_ranked_rank`,
`ranked_season_id`, and `brawlers`, the number of brawlers unlocked.

A value the snapshot does not have is `null`: the ranked values, `exp_points` and
`total_prestige_level` before 2026-05-09 (v1 did not collect them), `fame` before
2026-09-05. Season values (`highest_season_*`) drop at each season reset: a chart shows that
as a reset, not as a loss.

### players/{TAG}.json.gz

One file per tracked player, named after the tag without `#`: everything a player page needs
about the account and its brawlers. It has one time axis, `times`, the times of the player's
snapshots, and everything else refers to a snapshot by its index in it:

```json
{
  "tag": "#2L0U0PGRL",
  "times": [1773531472, 1773617361, ...],
  "account": {"name": [0, "JOEL"], "icon": [56, 28000230], "club": [56, {"tag": "#80QPP8V8P", "name": "Baltrou"}]},
  "brawlers": {
    "16000000": {
      "unlocked": 0,
      "trophies": [0, 1103, 178, 1095, 185, 1085],
      "power": [0, 11],
      "gadgets": {"23000255": 0, "23000288": 57},
      "gears": {"62000002": [3, 1, 80, 2]},
      "buffies": {"gadget": 140},
      "skins": {"29000722": 56}
    }
  }
}
```

- **Change points** are a flat `[index, value, index, value, ...]` list: a value is stored
  only when it differs from the one before. `trophies: [0, 1103, 178, 1095]` is 1103 from
  snapshot 0, 1095 from snapshot 178. The date of snapshot 178 is `times[178]`: snapshots
  are not evenly spaced.
- **Acquisitions** are the index of the first snapshot that has something, since nothing is
  ever lost: `unlocked`, each gadget, star power and hypercharge (`gadgets`, `star_powers`,
  `hypercharges`), each buffie (`gadget`, `star_power`, `hypercharge`), each skin seen on the
  brawler.
- **Account values** that rarely change, as change points: `name`, `name_color`, `icon`,
  `club` (`null` when the player leaves it), `is_qualified_from_championship_challenge`,
  `best_robo_rumble_time`, `best_time_as_big_brawler`.
- **Brawler values**, as change points: `trophies`, `highest_trophies`, `power`, `rank`,
  `prestige_level`, `current_win_streak`, `max_win_streak`, and each gear's level (`gears`,
  by gear id).

A value v1 did not collect (before 2026-05-09, snapshot 56 for the first players) is simply
absent until the first snapshot that has it: `current_win_streak: [56, 3]` says nothing
about the streak before snapshot 56, it does not say 0.

## Battles: one small database per month

A month file holds every battle played that month (UTC), whoever played it, as a few
tables that point to each other by row number. A battle is stored once, however many
tracked players were in it.

Each table is a set of columns of the same length `n`: row `i` is the `i`-th value of every
column. A link to another table is a row number in it, and a value that repeats a lot (a
brawler id, a map id, a tracked tag) is an index into the file's `lists`. A tiny month with
one battle, three players and one ban:

```json
{
  "lists": {"player": ["#AAA"], "brawler": [16000000, 16000001], "map": [15000001], "type": ["ranked"]},
  "battles": {"n": 1, "time": [1796292900], "mode": [5], "map": [0], "type": [0], "winner": [0], "star": [1], ...},
  "participants": {"n": 3, "battle": [0, 0, 0], "team": [0, 0, 1], "brawler": [0, 1, 0],
                   "player": [0, -1, -1], "name": [null, "bob", "eve"], ...},
  "stats": {"n": 2, "participant": [0, 2], "kills": [3, 1], ...},
  "bans": {"n": 1, "participant": [2], "brawler": [1]}
}
```

Participant 1 is bob, in battle 0, team 0, with brawler `lists.brawler[1]`, and he was the
star player (`battles.star` is 1). Participant 0 is the tracked player `#AAA`. Eve, in the
other team, banned brawler 16000001.

### Tables

| table | one row per | columns |
|---|---|---|
| `battles` | battle | `time`, `mode`, `map`, `type`, `duration`, `level`, `winner`, `star` |
| `participants` | player in a battle, every team | `battle`, `team`, `brawler`, `power`, `trophies`, `player`, `name` |
| `stats` | participant with end-of-game stats | `participant`, `kills`, `deaths`, `damage_dealt`, `damage_taken`, `healing`, `mode_stat` |
| `trophy_changes` | tracked participant with a trophy change | `participant`, `trophy_change` |
| `bans` | ban (solo ranked) | `participant`, `brawler` |
| `duels` | brawler of a duels participant | `participant`, `position`, `brawler`, `power`, `trophies`, `trophy_change` |

- `battles.mode` is the event's `modeId`, `level` the boss fight difficulty id. `map` and
  `type` go through `lists`. A battle with no map has map id `0`.
- `participants.trophies` is the brawler's trophies before the battle. `player` is an index
  into `lists.player` for a tracked player, `-1` for anyone else. Tracked players are kept
  by tag only (their name is in the snapshots), others by name only: strangers' tags are of
  no use and would make the file 70% bigger.
- `stats.mode_stat` is the value of the mode's stat (goals, gems held, ...). Which stat it
  is depends on the mode only, and is in `names.json.gz` (`mode_stat`).
- Optional data (stats, trophy changes, bans, duels) has its own table, with rows only where
  the data exists, instead of mostly-`null` columns.

### Conventions

`null` means "does not apply": no `duration` in showdown, no `star` in duels, no `type` in
PvE, no `mode_stat` in knockout. `-1` means "unknown, or not on this row": the `player` of
an untracked player, the `power` and `trophies` the API sometimes hides, and the `brawler`,
`power` and `trophies` of a duels participant, whose three brawlers are in `duels`.

### Results

Results are not stored per player: a player won if their team is `battles.winner`.

- **Team modes and duels**: `winner` is the winning team's index, `null` for a draw.
- **Showdown**: teams are listed in rank order, so `winner` is `0` and a team's rank is its
  index plus one.
- **PvE** (boss fights): every player is in one team against bots. `winner` is `0` for a
  victory, `-1` for a defeat.
- **megaBoss20P** (2026-09, 20 players against a boss) gave each player their own result: a
  victory only for those who survived until the boss was killed. Two of its battles have
  tracked players who disagree; they are recorded as a victory (decided by @louisbgl, #128).

### Trophy changes

The API gives a battle's trophy change to the player whose battlelog it is, and no one else:
teammates' changes differ, since they depend on each brawler's trophies. Every tracked
player's battlelog is collected, so every tracked participant gets their own change, from
their own copy of the battle, and no one else gets one. Friendly and PvE battles have none.

In duels, every brawler of the owner has its own change, in `duels.trophy_change`. The API
also gives the opponent's changes: they are not kept, like every change that is not the
owner's.

### Copies of a battle

The same battle is in the battlelog of every tracked player who played it, and often in two
daily raw files. A battle is identified by its time and the tags of everyone in it (two
battles can start in the same second), and its copies are merged, earliest raw file first.
They agree on everything (checked on all raw data, 2026-12-10) except:

- **stats and bans**, public since 2026-11-11: copies of a battle fetched before that have
  none, later copies have them. They are taken from the copy that has them.
- **names**: a player renamed between two fetches has two names. The earliest copy's name is
  kept, the closest to the battle.
- **results**: only in megaBoss20P, see above. In any other mode, copies that disagree on
  the winner stop `derive` with an error: it means the winner logic or the API changed.

## names.json.gz

Every id the API has shown, with its names in the order they first appeared and when it was
first seen (Unix seconds). The site takes names from the reference data first and falls back
to this table, so a brawler new to the API has a name from its first day.

```json
{
  "brawler": {"16000101": {"names": ["GLOWBERT", "GLOWY"], "first_seen": 1774211897}},
  "mode": {"24": {"names": ["duels", "tagTeam"], "first_seen": 1774684621}},
  ...
}
```

| kind | id | name |
|---|---|---|
| `brawler` | brawler id (owned, played, banned) | its name |
| `gadget`, `star_power`, `hypercharge`, `gear` | item id | its name |
| `skin` | skin id | its name |
| `map` | `event.id` | the map's name |
| `mode` | `event.modeId` | the event's mode (`brawlArena`, `trioShowdown`, ...) |
| `mode_family` | `event.modeId` | the rules underneath (`siege`, `duoShowdown`, ...) |
| `mode_stat` | `event.modeId` | what `stats.mode_stat` counts (`goals`, `gemsHeld`, ...) |
| `level` | boss fight difficulty id | its name |

A rename adds a name to the same id (GLOWBERT became GLOWY). Supercell also reuses mode
ids: `modeId 24` was `duels`, then `tagTeam`. That is why the mode's family and stat are
recorded here per id, with dates, instead of being assumed fixed.

## Guarantees

- **Rebuildable.** Every file is rebuilt from `data/raw/` on each run.
- **Deterministic.** The same raw data gives byte-identical files: raw files are read in
  date order, owners in tag order, and lists are filled in order of first appearance.
- **Validated.** Every column of every table is checked to have `n` values before a file is
  written (`player/columnar.py`). A failure aborts `derive` before anything is uploaded.
- **Never half-built.** A stage with no raw input (no snapshot or no battlelog files) is
  skipped with a warning and its old files stay. `names.json.gz` is not written when nothing
  was found.

`pipelines/scripts/verify_determinism.py` checks the second point: two runs, different hash
seeds and time zones, byte-identical outputs.

## Stages and memory

`derive` runs three stages, in this order:

1. **snapshots**: reads each raw snapshot file once, builds every player's history and the
   accounts rows, and returns the tracked players.
2. **battles**: needs the tracked players (who gets a tag, who gets a trophy change).
3. **names**: writes `names.json.gz`, which both stages fed.

The VM has 1 GB of RAM and raw data only grows, so memory must not grow with the history.
Player histories are change points, small enough to keep for every player at once (about
15 MB). Battles are built **one month at a time**: each month reads only the raw files that
can hold its battles, is merged, written and dropped before the next. Memory is bounded by
the biggest month, not by the whole history: about 100 MB for the battles stage on
2026-12-10, against 519 MB when every battle was held at once.

Which files hold a month is known from their names. `fetch` keeps only the battles of the
last 48 hours (`paths.BATTLELOG_WINDOW`), so the file of a day holds battles from that day
and the two before it at most, and a month is in its own files and the first two of the
next month. Fetch and derive share the constant, and `derive` stops with an error if a raw
file holds an older battle: a month built without some of its copies would be wrong without
anyone noticing. Numbers: `performance.md`.

## Adding an artifact

1. Decide what it holds and how in decision record 0003 (or a new one).
2. Pure functions in their own module, raw dicts in, rows or change points out, with unit
   tests on small inline samples.
3. A `gen_*` function in `derive.py` that reads and writes around them, and a
   `profiler.stage(...)` in `derive.run()`.
4. `player derive -v`, then `verify_determinism.py`, and the numbers in `performance.md`.
5. Tell the front: the file appears in R2 after the next VM run following the merge.
