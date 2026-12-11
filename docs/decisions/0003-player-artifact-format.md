# 0003: Player artifact format

- **Status**: Accepted
- **Date**: 2026-12-04
- **Deciders**: Louis, Lucas
- **Implemented by**: #128, #129, #130 (epic #125)

This record says what the player artifacts contain, how they are encoded, how they are
split into files, and why. The artifacts are rebuilt from the raw data on this basis
(epic #125). What the raw data holds, field by field, is in `docs/player/official-api.md`:
this record only says what is kept and how.

## Context

The artifacts are the files the site reads, built by `player derive` from the raw
battlelogs and snapshots (`docs/player/artifacts.md`). They were designed before most of
today's raw data existed, and they show it (measured on 2026-12-03):

- **Most of the raw data is left out.** Battles keep only the tracked player's own
  brawler: no teammates, no opponents, so no matchup or teammate statistics. The
  end-of-game stats and the solo ranked bans (both since 2026-11-11) are not kept. Neither
  are skins, win streaks, fame, gear levels or which gadget a brawler owns:
  `has_gadget1` only says "at least one gadget".
- **Snapshot detail is mostly repeated values.** 46.5 MB for 17 players (1.47 MB
  gzipped), one value per brawler per snapshot, while a brawler value changes in fewer
  than 1 snapshot in 100.
- **Names are used as keys.** GLOWBERT was renamed GLOWY on 2026-04-22, and the artifacts
  show two brawlers with half a history each.
- **The files are indented JSON**, twice their compact size, and R2 stores them without
  `Content-Type` or `Content-Encoding`, so they would be served uncompressed.
- **Bugs**: draws are recorded as a win and a loss (#109), and the ranked columns of
  `snapshots_core` are always empty (a key the API never sends).

Nothing reads the artifacts yet: the site is not built. The format can change completely,
with no versioning and no transition period.

## Decision

### 1. Snapshots are states, battles are events

The two raw sources are different kinds of data, and are shaped differently:

- A **snapshot** is a picture of an account, taken about once a day. The question for each
  value is how it changes over time.
- A **battle** happens once and never changes. The question for each value is who it
  belongs to: the battle, every participant, or only the player whose battlelog it is.

### 2. Two storage shapes for states: series and change points

- A **series** stores one value per snapshot.
- **Change points** store a value only when it differs from the previous one, as
  `[time, value]` pairs. Nothing is lost: the full history can be rebuilt. An acquisition
  (a gadget, a skin seen) is a single change point, so it is stored as its date alone.

There is no single change-rate threshold between the two. Gzip compresses repeated values
very well, so a series of small numbers is often smaller **to download** than change
points even when the value rarely changes. Change points are always smaller **to parse**,
which is what costs time and memory on a phone. Measured on all raw snapshots:

| data | series | gzipped | change points | gzipped |
|---|---|---|---|---|
| 12 account fields, all players | 365 KB | **27 KB** | 77 KB | 36 KB |
| account `club` alone (0.5% change) | 176 KB | 1.1 KB | 1.7 KB | **0.4 KB** |
| 7 brawler fields, all players | 5.9 MB | 156 KB | **0.42 MB** | **109 KB** |

The rule:

- **Account fields are series.** They change in up to half of the snapshots, they are
  small in total, and a series is drawn as a chart directly.
- **Brawler fields are change points.** They are 95% of the volume and almost never
  change.
- **Large values that rarely change** (club, icon, records) are change points.
- Anything that fits neither case is measured both ways, raw and gzipped, and the numbers
  are added here.

### 3. Snapshot artifacts

```
accounts.json           every tracked player, one row per snapshot (series)
players/{TAG}.json      one player: account details and brawlers (change points)
```

**`accounts.json`** is columnar, like `snapshots_core.json` today: one row per player per
snapshot, with the fields that change often. It holds every player, because comparing
players (the club overview, #56) needs all of them at once.

- `trophies`, `highestTrophies`, `3vs3Victories`, `soloVictories`, `duoVictories`
- `expLevel`, `expPoints`, `fame`, `totalPrestigeLevel`
- `rankedElo`, `rankedRank`, `highestSeasonRankedElo`, `highestSeasonRankedRank`,
  `highestAllTimeRankedElo`, `highestAllTimeRankedRank`, `rankedSeasonId`
- the number of brawlers unlocked, so that a page comparing players does not have to load
  every player file

**`players/{TAG}.json`** holds everything about one player that a player page needs, on one
time axis: the player's snapshot times, which change points refer to by index.

```json
{
  "tag": "#2L0U0PGRL",
  "times": [1773531472, 1773617361, ...],
  "account": {
    "name": [0, "JOEL | køkønut"],
    "icon": [0, 28000230],
    "club": [0, {"tag": "#80QPP8V8P", "name": "Baltrou"}]
  },
  "brawlers": {
    "16000000": {
      "unlocked": 0,
      "trophies": [0, 634, 12, 640, 13, 652],
      "power": [0, 9, 140, 10],
      "gadgets": {"23000255": 0, "23000288": 57},
      "gears": {"62000002": [3, 1, 80, 2]},
      "skins": {"29000722": 4}
    }
  }
}
```

Change points are flat `[index, value, index, value, ...]` lists, which saves the brackets
of a list of pairs on every change.

- **Account values that rarely change**, as change points: `name`, `icon`, `nameColor`,
  `club`, `isQualifiedFromChampionshipChallenge`, `bestRoboRumbleTime`,
  `bestTimeAsBigBrawler`.
- **Brawler values**, as change points: `trophies`, `highestTrophies`, `power`, `rank`,
  `prestigeLevel`, `currentWinStreak`, `maxWinStreak`, and each gear's `level`.
- **Acquisitions**, as the index of the first snapshot that has them: the brawler itself
  (`unlocked`), each gadget, star power and hypercharge by id, each buffie, and each skin
  seen on the brawler. They are never lost, so one date says it all.

Kept although of little use, because it costs almost nothing: `currentWinStreak` (a
snapshot sees it once a day). Kept because it is the only progression left on a maxed
account: `fame`.

Dropped: the text fields that repeat a number (`rankedRankName`, `fameTierName`,
`highestSeasonRankedRankName`, `highestAllTimeRankedRankName`), the names of items,
skins and brawlers, which come from the names table (section 5), and
`bestBossFightSpeedrunTimes` (in 122 snapshots only, of no use to the site; dropped with
#129).

The files use snake_case keys (`highest_trophies`, `current_win_streak`), like the battle
tables (`damage_dealt`): `docs/player/artifacts.md` lists them.

Size, all players: the brawler data goes from 46.5 MB (1.47 MB gzipped) to about 0.5 MB
(about 0.1 MB gzipped).

### 4. Battle artifacts: one small database per month

```
battles/{YYYY-MM}.json   every battle of a month, in a few tables
```

A battle is stored once, however many tracked players were in it, as rows in a few
columnar tables that point to each other by row index:

| table | one row per | columns |
|---|---|---|
| `battles` | battle | time, mode (id), map (event id), type, duration, winner, star player, boss level |
| `participants` | player in a battle, every team | battle, team, brawler, power, trophies before, player, name |
| `stats` | participant with end-of-game stats | participant, kills, deaths, damage dealt, damage taken, healing, mode stat |
| `trophy_changes` | tracked participant | participant, trophy change |
| `bans` | ban (solo ranked) | participant, brawler |
| `duels` | brawler in a duel | participant, position, brawler, power, trophies before, trophy change |

- **Optional data has its own table**, with rows only where the data exists. In one wide
  table, stats, bans and trophy changes would be mostly `null` at 4 bytes each: in a
  prototype, the ban column alone was 160 KB of nulls for one month.
- **Derived values are not stored.** A player's result is whether their team is the
  `winner` (`null` for a draw, which fixes #109). In showdown, teams are listed in rank
  order, so the rank is the team's position plus one.
- **Trophy changes are owner-only.** The API gives each battle's trophy change to the
  player whose battlelog it is. Every tracked player's battlelog is collected, so every
  tracked participant has one when the battle gives one (not friendly or PvE battles), and
  no one else does.
- **Players**: tracked players are an index into the file's list of tracked tags. Other
  players have no tag, only their name: names make a battle readable, tags of strangers
  are of no use (149,074 different tags so far, and opponents almost never come back).
- **Brawlers** are an index into the file's list of brawler ids, not the 8-digit id
  repeated on every row.
- Battles have no build or skin: the API does not give them.

Size, measured on a prototype of November 2026 (3,778 battles, 31,204 participants, three
weeks of stats): 1.53 MB, **483 KB gzipped**. Players' names are 191 KB of the gzipped size:
they could be dropped later if the files get too big. Stats will make a full month a bit
bigger.

One file per calendar month for now. Shorter files (a week, two weeks) will be measured
once the site loads them; this record will be updated if they change.

### 5. Ids everywhere, and one table of names

Every artifact stores game things by **id**: brawlers, gadgets, star powers, hypercharges,
gears, skins, icons, maps (`event.id`) and modes (`modeId`). The ids are the reference
data's ids, so the site can link everything to it (stats, descriptions, images, prices).

```
names.json   every id the API has shown, with its official name(s) and when first seen
```

- The site takes names from the reference data first, and falls back to this table. A new
  brawler can be in the API before release, and always before it is in the reference
  data: with this table, it has a name from the first day.
- A rename keeps the same id and adds a name: GLOWBERT and GLOWY are one brawler.
- Raw snapshots before 2026-05-09 had no brawler ids. They were restored in the raw files
  from the names (#148), so `derive` reads ids everywhere.

### 6. Encoding

- Compact JSON, no indentation.
- Columnar tables: `{"n": rows, "column": [values], ...}`; repeated strings and long ids
  go through a list in the file, and the column holds the index.
- Times are Unix timestamps in seconds, UTC.
- Files are gzipped, on disk and on R2 alike (`.json.gz`), and stored with `Content-Type:
  application/json` and `Content-Encoding: gzip` (#130), so browsers decompress them on
  their own. The compression gives the same bytes on every machine (`zlib-ng`, pinned), so
  an unchanged file is never uploaded again: `docs/player/artifacts.md`, "Encoding".
- The same raw data gives byte-identical files (`verify_determinism.py`).

### 7. What each page loads

To be filled with Lucas: one line per page of the site, with the files it loads. A first
guess:

| page | loads |
|---|---|
| player | `players/{TAG}.json`, the current month of `battles/` |
| club overview (#56) | `accounts.json` |
| battles (#59) | `battles/{month}.json`, earlier months on demand |
| achievements (#58) | `players/{TAG}.json` (acquisition dates) |
| statistics (#57) | several months of `battles/`: the page that decides whether monthly files are short enough |

## Alternatives considered

**One value per snapshot everywhere (today's format).** Rejected: 46.5 MB for brawlers,
almost all of it repeated values.

**Change points everywhere.** Rejected for account fields: measured larger once gzipped
(36 KB against 27 KB), and a series is simpler to draw.

**One row per tracked player per battle, with teammates and opponents as extra columns.**
Rejected: team sizes vary (1 to 5 per team, up to 10 teams in showdown), and every optional
value would be a column full of `null`.

**Keep every player's tag.** Rejected: +70% on a month's size, for players who almost never
come back.

**No names for untracked players.** Rejected: a battle without names is incomplete, and
fetching them from the site would take hundreds of API calls.

**Keep fewer points in long histories (downsampling).** Not now: it loses data, while
change points do not. Kept in mind if files grow too big.

## Consequences

- Nothing in today's `data/artifacts/` stays: every file is replaced (#128, #129).
- The site needs a small step to read change points (expand them, or draw them as a step
  chart) and to join battle tables by index.
- Season-scoped values (`highestSeasonRanked*`) drop at each season reset: a chart has to
  show that as a reset, not a loss.
- `docs/player/artifacts.md` and `performance.md` are rewritten with the code.

## Revisit when

- A page needs more than a few hundred KB of battles: shorter battle files.
- Battle files grow too big: drop players' names first, then consider downsampling.
- The API adds a field: it is added to `official-api.md`, and here if it is kept.
