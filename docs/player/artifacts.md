# Artifacts

`player derive` reads every raw file and writes `data/artifacts/`, which R2 serves under
`artifacts/`. Nothing in it is edited by hand or kept between runs: each run rebuilds every
file from `data/raw/`.

| file | one row is | for |
|---|---|---|
| `battlelog_core.json` | one tracked player in one battle | every battle question across players |
| `battlelog_duels_detail.json` | one brawler of one tracked player in one duels battle | duels, per brawler |
| `snapshots_core.json` | one tracked player in one daily snapshot | account progression |
| `snapshot_detail/{TAG}.json` | one brawler of that player in one daily snapshot | one player's brawler history |

The core files hold every player, so the front can compare them. The detail files are
split per player: each is several MB, and a page only needs one.

## Who is in them

The **tracked players are the players of the raw snapshots**, every tag that appears in
any snapshot file. `derive` builds from what is in `data/raw/`, never from `tracked.json`,
so the same raw data always gives the same artifacts.

A battle is shared by up to 10 players, most of them untracked. Only tracked players get
rows. A player added to the tracked list gets battle rows once their first snapshot exists
(the next 21:00 run), and then for every battle already collected with them in it.

## Encoding

All files are JSON, written by the models' `to_json()`.

**Columnar.** The core files are a set of columns of equal length `n`, not a list of
objects. Row `i` is the `i`-th value of every column:

```json
{
  "n": 43291,
  "player_dict": ["#2L0U0PGRL", "#LLJGJQVY", ...],
  "brawler_dict": ["SHELLY", "COLT", ...],
  "battle_time": [1773531472, ...],
  "player": [0, 0, 1, ...],
  "brawler": [23, 45, 23, ...],
  ...
}
```

**Dictionary encoding.** Repeated strings (tags, modes, maps, battle types, brawlers) are
stored once in a `*_dict` list; the column holds the index. `player[i] = 1` means
`player_dict[1]`.

**Times** are Unix timestamps in seconds, UTC.

**Booleans of ownership** in the snapshot detail are `true` or `null`, never `false`: most
brawlers do not own most items, and `null` is what a missing value reads as.

**Names, not ids.** Brawlers, modes and maps are stored by name, as the API gives them.
Reference data is keyed by id, so the two cannot be joined yet. The ids are still in the
raw files: see "Joining Player Data to Reference Data" in `docs/ARCHITECTURE.md`.

## battlelog_core.json

Dictionaries: `mode_dict`, `map_dict`, `battle_type_dict`, `brawler_dict`, `player_dict`.

| column | value |
|---|---|
| `battle_time` | start of the battle |
| `player` | index in `player_dict` |
| `mode`, `map`, `battle_type`, `brawler` | index in their dictionary. A missing map is `"unknown"` |
| `result` | `1` win, `0` loss (see below) |
| `trophy_change` | the player's trophy change, or `null` |
| `is_star_player` | `1` if the player was star player, else `0` |

`result` depends on the mode:

- **Team modes and duels**: `1` for the winning side, `0` for the other.
- **Showdown**: `1` for rank 1 (the winning team in duo and trio), `0` for any other rank.
  The exact rank is not stored.
- **Draws** are a known bug: they are recorded as a win for one team and a loss for the
  other. The model has a `2` for draws, but the parser never produces it (#109).

A **duels** row holds the three brawlers as one string, `"duels|BRAWLER1|BRAWLER2|BRAWLER3"`,
and the sum of their trophy changes. The split is in `battlelog_duels_detail.json`.

**Trophy changes.** The API gives the trophy change of the battlelog's owner only.
Teammates and opponents have their own, which only their own battlelog shows. Since every
tracked player's battlelog is collected, each tracked player's row gets their own change
when the copies of the battle are merged.

**Duplicates.** The same battle appears in several battlelogs (one per tracked player in
it) and can appear in two daily files. Battles are merged by `battle_time` and
participants within a file, and rows by `(battle_time, player)` across files. Both merges
must agree, so that the output does not depend on how battles are split across files.

## battlelog_duels_detail.json

Duels only, one row per brawler, three per player per battle. Join back to the core with
`(battle_time, player)`.

Columns: `battle_time`, `player`, `brawler` (index in `brawler_dict`, single names),
`brawler_position` (`0` to `2`), `trophy_change` (that brawler's), `power`, `trophies`
(before the battle).

## snapshots_core.json

One row per player per snapshot. Columns: `timestamp`, `player`, `trophies`,
`highest_trophies`, `win_solo`, `win_duo`, `win_3v3`, `prestiges`, `brawler_count`, and the
ranked columns `ranked_current_{rank,elo}`, `ranked_highest_season_{rank,elo}`,
`ranked_highest_OAT_{rank,elo}` (`null` when the API does not give them).

## snapshot_detail/{TAG}.json

One file per tracked player, named after the tag without `#`. One columnar block per
brawler the player has owned:

```json
{
  "player_tag": "#2L0U0PGRL",
  "brawlers": {
    "SHELLY": {"n": 259, "timestamp": [...], "trophies": [...], "power": [...], ...},
    ...
  }
}
```

Columns: `timestamp`, `trophies`, `power`, `has_gadget1`, `has_gadget2`, `has_sp1`,
`has_sp2`, `has_hc`, `gear_count`, `buffie_gadget`, `buffie_sp`, `buffie_hc`. A brawler
unlocked recently has fewer rows than the others: its series starts at the first snapshot
that has it.

## Guarantees

- **Rebuildable.** `player derive` rebuilds every file from `data/raw/` alone. A corrupted
  or wrong artifact is fixed by rebuilding, and a new artifact covers every day already
  collected.
- **Deterministic.** The same raw data gives byte-identical files: raw files are read in
  date order, and nothing depends on hash order or the local time zone.
  `pipelines/scripts/verify_determinism.py` checks it.
- **Validated.** Each columnar model has `validate()`, which checks that every column has
  `n` values. A failure aborts `derive` before anything is uploaded.
- **Never half-built.** A stage with no raw input (no battlelog files, say) is skipped with
  a warning and leaves its previous file in place.

## Memory

The VM has 1 GB of RAM, and raw data only grows, so `derive` holds **one raw file in
memory at a time**:

- battlelog core: each file is parsed, turned into columns, merged into the result, then
  dropped. Parsed battles are the heavy part, about 1.5 times the raw size.
- snapshots core: rows are appended straight from the raw JSON, without building models.
- snapshot detail: each file is read once and feeds every player's builder.

Numbers: `performance.md`.

## Adding an artifact

1. A model in its own module: `from_*` to build it, `to_json()`, and `validate()` if it is
   columnar.
2. A `gen_*` function in `derive.py`, taking `out_dir`, reading raw files one at a time.
3. A `profiler.stage(...)` in `derive.run()`.
4. `player derive -v`, then `verify_determinism.py`.
5. Tell the front: the file appears in R2 after the next VM run following the merge.
