# Collection

`player fetch` is the only step that talks to the official API, and the only one that
cannot be redone: the API has no past, so a battle missed today is lost for good. Its job
is to store what the API returns, as it returns it, and to keep going when it can.

## Who is tracked

`pipelines/inputs/player/tracked.json` lists clubs and players by tag:

```json
{"clubs": ["#80QPP8V8P"], "players": ["#2LGCLLPU2", "#Q0CQLYCVL"]}
```

- **Clubs**: every member is tracked. The member list is fetched at each run, so someone
  joining the club is tracked from the next run, and someone leaving stops being tracked.
- **Players**: tracked on their own, whatever their club.

There are no names in the file, only tags: names come from the API.

Each run fetches the clubs first and builds the set of tags. If every club fails and only
the individual players are left, the run fails rather than silently collect for a few
players.

### Tags

Tags are normalized when the file is read (`tracked.normalize_tag`): trimmed, uppercase,
and the **letter O** replaced by the **digit 0**. Tags only use `0289CGJLPQRUVY` (checked on
146,455 distinct tags from the raw battlelogs), so an O is always a typo.

The typo is silent without this: the API accepts a tag typed with an O and echoes it back
in the profile, but battles list the real tag, so the player never matched their own
battles. Two tracked players had this until 2026-11-27.

## Battlelogs

**Every 30 minutes.** The API returns a player's last 25 battles, whatever their age. An
active player can play more than 25 battles between two runs; 30 minutes keeps that rare.

Each run:

1. Loads today's file, `data/raw/battlelogs/{day}.json.gz`. If it is missing locally and
   `--remote-fallback` is set, it reads today's copy from R2 (the VM was rebuilt, or the
   disk lost it). Otherwise it starts empty, with a warning.
2. Fetches the battlelog of each tracked player.
3. Keeps only the battles of the **last 48 hours** (`paths.BATTLELOG_WINDOW`). Without this,
   an inactive player's same 25 old battles would be copied into every day's file. `derive`
   relies on it to know which files hold a month's battles (`artifacts-new.md`).
4. Merges them into the player's battles of the day, deduplicated by `battleTime`: the
   same battle comes back in several runs, the newest copy wins.
5. Writes the file.

The file is named after the UTC day of the **collection**, not of the battle. A battle
played at 23:50 and collected at 00:00 lands in the next day's file, and a battle can be
in two daily files: `derive` deduplicates across files.

Format, the API response per player:

```json
{"#2L0U0PGRL": {"items": [{"battleTime": "...", "event": {...}, "battle": {...}}, ...]}, ...}
```

A battlelog that answers 404 is stored as empty: the API does this for players with no
battle since the last reset (after a game update, for example), and it is not an error.

## Snapshots

**Once a day, at 21:00 UTC.** A snapshot is the full profile of every tracked player:
trophies, victories, ranked, and every brawler with its power, gadgets, star powers,
hypercharge, buffies and gears. Profiles change slowly; once a day is enough to draw
progression over time.

Each run writes `data/raw/snapshots/{day}.json.gz`, replacing the file if it exists:

```json
{"timestamp": "2026-11-27T21:00:12.345678Z", "players": [{"tag": "...", "brawlers": [...]}, ...]}
```

`timestamp` is the time of the collection, shared by every player of the file.

## When things fail

The API client (`api.py`) tries each call up to three times on a network error or the
statuses `429`, `500`, `502`, `503` and `504`, waiting 2 s then 4 s. Other errors are not
retried.

| what fails | what happens |
|---|---|
| one player | logged, the run goes on without them |
| more than half the players | the run fails, nothing is written |
| every club (individual players left) | the run fails |
| the API is in maintenance | warning, nothing is written, exit code `0` |
| R2 is unreachable (VM) | `vm.py` runs without `--remote-fallback` and without uploads |

Maintenance is detected from the `inMaintenance` reason in the API's error. It affects
every endpoint, so the run stops at the first one.

## Credentials

`api.py` reads `.env` at the repository root on its first call:

- `BRAWL_STARS_PROXY_URL`: when set, every call goes through the proxy on the VM, which adds
  the token (`docs/ORACLE_CLOUD_VM.md`). This is what the VM uses.
- `BRAWL_STARS_API_TOKEN`: otherwise, the token is sent directly. A token only works from
  the IP addresses declared with it.
