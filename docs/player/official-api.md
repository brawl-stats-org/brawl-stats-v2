# The official Brawl Stars API

What the pipeline uses of `https://api.brawlstars.com/v1`, and the quirks found in its
responses. Where this page and the API's own docs disagree, this page describes what the
API actually returns.

Authentication is a bearer token, valid only from the IP addresses declared with it. The
VM calls the API through a proxy that adds the token (`collection.md`).

## Endpoints

| endpoint | used for |
|---|---|
| `GET /clubs/{tag}` | expanding a tracked club into its members |
| `GET /players/{tag}` | snapshots |
| `GET /players/{tag}/battlelog` | battlelogs |
| `GET /brawlers` | in the client, not used by the pipeline |

Tags go in the URL encoded: `#` becomes `%23`.

### GET /clubs/{tag}

`{tag, name, members: [{tag, name, trophies, ...}]}`

### GET /players/{tag}

One player's profile, with every brawler they own. The tables below list every field, the
first raw snapshot that has it, and how often it changes: the share of snapshots where the
value differs from the player's previous snapshot. Measured on 2026-12-04 over all raw
snapshots (2,949 player snapshots, 1,681 brawler histories).

Before 2026-05-09, snapshots were collected by v1, which kept fewer fields: "since
2026-05-09" means "since v2 collects", not "since the API has it".

| field | since | changes |
|---|---|---|
| `tag` | 2026-03-14 | never |
| `name` | 2026-03-14 | 1 time in total |
| `trophies`, `highestTrophies` | 2026-03-14 | 50 to 53% |
| `3vs3Victories` | 2026-03-14 | 55% |
| `soloVictories`, `duoVictories` | 2026-03-14 | 8% |
| `expLevel` | 2026-03-14 | 8% |
| `expPoints` | 2026-05-09 | 56% |
| `fame` (a number), `fameTierName` | 2026-09-05 | 34%, 2% |
| `rankedElo`, `rankedRank`, `rankedRankName` | 2026-05-09 | 8 to 14% |
| `highestSeasonRankedElo`, `highestSeasonRankedRank`, `highestSeasonRankedRankName` | 2026-05-09 | 8 to 13% |
| `highestAllTimeRankedElo`, `highestAllTimeRankedRank`, `highestAllTimeRankedRankName` | 2026-05-09 | under 0.5% |
| `rankedSeasonId` | 2026-05-09 | 5% |
| `totalPrestigeLevel` | 2026-05-09 | 7% |
| `icon: {id}`, `nameColor`, `club: {tag, name}` | 2026-05-09 | under 0.5% |
| `bestRoboRumbleTime`, `bestTimeAsBigBrawler`, `isQualifiedFromChampionshipChallenge` | 2026-05-09 | never so far |
| `bestBossFightSpeedrunTimes: [{difficulty, difficultyName, bestTimeInSeconds, event}]` | 2026-05-22 | present in 122 snapshots only |
| `brawlers: [...]` | 2026-03-14 | |

The `*RankName` fields repeat the matching rank number as text, and `fameTierName` the
`fame` tier.

A brawler:

| field | since | changes |
|---|---|---|
| `id` | 2026-03-14 (restored before 2026-05-09, #148) | never |
| `name` | 2026-03-14 | on a rename (see the quirks) |
| `trophies`, `highestTrophies` | 2026-03-14 | 2.3%, 1.7% |
| `power`, `rank`, `prestigeLevel` | 2026-03-14 | 0.1 to 0.3% |
| `gadgets: [{id, name}]`, at most 2 | 2026-03-14 | 0.1% |
| `starPowers: [{id, name}]`, at most 2 | 2026-03-14 | 0.1% |
| `hyperCharges: [{id, name}]`, at most 1 | 2026-03-14 | 0.1% |
| `gears: [{id, name, level}]` | 2026-03-14 | 0.2% |
| `buffies: {gadget, starPower, hyperCharge}`, booleans | 2026-05-09 | 0.1% |
| `skin: {id, name}` | 2026-05-09 | 0.4% |
| `currentWinStreak`, `maxWinStreak` | 2026-05-09 | 1.5%, 0.3% |

Most brawler values change in fewer than 1 snapshot in 100: a brawler's history is long
runs of the same value.

### GET /players/{tag}/battlelog

`{items: [...], paging: {...}}`, the last 25 battles.

```json
{
  "battleTime": "20260324T234127.000Z",
  "event": {"id": 15001331, "map": "Pump It Up", "mode": "brawlBall", "modeId": 5},
  "battle": {"mode": "brawlBall", "type": "ranked", ...}
}
```

`battleTime` is UTC, in compact ISO 8601 (no separators). The rest of `battle` depends on
the mode.

## Battle shapes

**Team modes** (3v3 and 5v5: `brawlBall`, `gemGrab`, `bounty`, `knockout`, `hotZone`,
`heist`, `wipeout`, ...)

- `result`: `"victory"`, `"defeat"` or `"draw"`, from the owner's side
- `duration`
- `teams: [[player, ...], [player, ...]]`
- `starPlayer: {tag, name, brawler}`, can be `null`
- `trophyChange`: the owner's

**Showdown** (`soloShowdown`, `duoShowdown`, `trioShowdown`)

- `rank`: the owner's placement. No `result`, `duration` or `starPlayer`.
- `players: [...]` in solo, `teams: [[...], ...]` in duo and trio, **ordered by rank**:
  the first entry is rank 1.
- `trophyChange`: the owner's

**Duels**: 1 against 1, three brawlers each.

- `players: [{tag, name, brawlers: [b, b, b]}]`, two players
- `result`, `duration`
- each brawler has its own `trophyChange`; no battle-level `trophyChange`, no `starPlayer`

**PvE** (`lastStand`, ...)

- `players: [...]`, `result`, `type: null`, no `trophyChange`
- `event.mode` can be `"unknown"` while `battle.mode` holds the real mode

**Boss fights** have `battle.level: {id, name}`, the difficulty.

A player in a battle: `{tag, name, brawler: {id, name, power, trophies}}`, with `trophies`
the brawler's trophies before the battle. A battle says nothing about builds or skins:
those are only in snapshots.

Two fields appeared on 2026-11-11:

- `stats: {kills, deaths, damageDealt, damageTaken, healing, modeStat: {type, value}}`, on
  **every player of the battle, both teams**, in 3v3 and 5v5 team modes (about 98% of
  those battles). None in showdown, boss fights or gun game. `modeStat.type` follows the
  mode: `goals` (brawl ball, hockey), `safeDamage` (heist), `hotZoneTime`, `bountyStars`,
  `gemsHeld`; knockout, siege and wipeout have none.
- `bannedBrawler: {id, name}` on each player, in solo ranked (`type: "soloRanked"`) only:
  the brawler that player banned.

## Quirks

**Trophy changes belong to the owner only.** In every mode, `trophyChange` is the change
of the player whose battlelog was fetched. Teammates' changes differ (they depend on each
brawler's trophies) and only appear in their own battlelog. The parser gives the value to
the owner and leaves the others empty until their own copy of the battle is merged.

**The same battle has one copy per participant.** Each copy is from its owner's point of
view: `result`, `rank` and `trophyChange` change, the participants do not. Identify a battle
by `battleTime` and its participants: two different battles can start in the same second.

**Tags with the letter O.** The API accepts `#ROGY...` for `#R0GY...` and echoes the typed
tag back in the profile, but battles list the real one. Real tags never contain an O
(`collection.md`).

**Missing values.**

- `event.map` can be `null` (4 battles out of 9,149 in the last 30 days of raw data).
- `battle.type` can be `null` (PvE).
- `gadgets`, `starPowers`, `hyperCharges` and `gears` can be missing from a brawler
  (only GLOWBERT, 280 times between 2026-03-14 and 2026-04-22, all four lists at once):
  read them with a default.
- `power` and `trophies` can be `-1` for another player's brawler (rare: 6 times in the
  same 30 days).

**Battlelog 404.** A player with no battle since the last reset (a game update, for
example) gets a 404 on their battlelog, not an empty list. It is not an error.

**Maintenance.** During maintenance, every endpoint answers an error with
`reason: "inMaintenance"`.

**Ids.** Brawlers are `16000xxx`, gadgets, star powers and hypercharges `23000xxx`, gears
`62000xxx`. They match the ids of the reference data: `docs/reference/data/brawlapi.md`.

**Names change, ids do not.** GLOWBERT became GLOWY on 2026-04-22, with the same id
(`16000101`). Anything keyed by name splits that brawler's history in two. Raw snapshots
before 2026-05-09 were collected without brawler ids (v1 did not keep them): they were
restored from the names on 2026-12-10 (#148), so every raw snapshot now has them.
