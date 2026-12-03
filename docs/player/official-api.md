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

`{tag, name, nameColor, icon, trophies, highestTrophies, expLevel, 3vs3Victories,
soloVictories, duoVictories, club: {tag, name}, brawlers: [...], ...}`, plus the ranked
fields (`rankedElo`, `rankedRank`, `highestSeasonRankedElo`, `highestAllTimeRankedElo`, ...)
and newer ones the pipeline does not read yet (`fame`, `totalPrestigeLevel`, ...).

A brawler:

- `id, name, power, trophies, highestTrophies, rank, prestigeLevel, skin,
  currentWinStreak, maxWinStreak`
- `gadgets: [{id, name}]`, at most 2
- `starPowers: [{id, name}]`, at most 2
- `hyperCharges: [{id, name}]`, at most 1
- `buffies: {gadget, starPower, hyperCharge}`, booleans
- `gears: [{id, name, level}]`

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

A player in a battle: `{tag, name, brawler: {id, name, power, trophies}, stats: {...}}`.
`stats` (kills, deaths, damage dealt and taken, healing, a mode stat) is recent and not
read by the pipeline yet.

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
  (1,157 times in the raw snapshots): read them with a default.
- `power` and `trophies` can be `-1` for another player's brawler (rare: 6 times in the
  same 30 days).

**Battlelog 404.** A player with no battle since the last reset (a game update, for
example) gets a 404 on their battlelog, not an empty list. It is not an error.

**Maintenance.** During maintenance, every endpoint answers an error with
`reason: "inMaintenance"`.

**Ids.** Brawlers are `16000xxx`, gadgets, star powers and hypercharges `23000xxx`, gears
`62000xxx`. They match the ids of the reference data: `docs/reference/data/brawlapi.md`.
