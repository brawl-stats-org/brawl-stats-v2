# Artifacts (new format)

The player artifacts are being rebuilt on decision record 0003 (epic #125). Until the swap,
`player derive` writes both formats into `data/artifacts/`: the old files described in
`artifacts.md`, and the new ones described here. #128 added the battles and the names
table; #129 adds the snapshot files, removes the old format and replaces `artifacts.md`
with this file.

| file | holds | built by |
|---|---|---|
| `battles/{YYYY-MM}.json` | every battle of a month, every player in it | `player/battles/` |
| `names.json` | every id the API has shown, with its names | `player/names.py` |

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
  is depends on the mode only, and is in `names.json` (`mode_stat`).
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

## names.json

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
| `brawler` | brawler id (played, duels, banned) | its name |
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
- **Validated.** Every column of every table is checked to have `n` values before a month is
  written.
- **Never half-built.** With no raw battlelogs, the stage is skipped with a warning and the
  old files stay. `names.json` is not written when nothing was found.

## Memory

`derive` builds **one month at a time**: each month reads only the raw files that can hold
its battles, is merged, written and dropped before the next. Memory is bounded by the
biggest month, not by the whole history: about 100 MB for the battles stage on 2026-12-10,
against 519 MB when every battle was held at once.

Which files hold a month is known from their names. `fetch` keeps only the battles of the
last 48 hours (`paths.BATTLELOG_WINDOW`), so the file of a day holds battles from that day
and the two before it at most, and a month is in its own files and the first two of the
next month. Fetch and derive share the constant, and `derive` stops with an error if a raw
file holds an older battle: a month built without some of its copies would be wrong without
anyone noticing. Numbers: `performance.md` (updated with the swap, #129).
