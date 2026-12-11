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

Each run fetches the clubs first and builds the set of tags, sorted. A club that fails is
fetched again at the end of the run, and the members it then lists are collected too. If it
still fails, its members are missing from that run only, the other players are collected,
and the failure is reported ("When things fail").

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

1. Fetches the battlelog of each tracked player, then once more for those that failed.
2. Loads today's file, `data/raw/battlelogs/{day}.json.gz`. If it is missing locally and
   `--remote-fallback` is set, it reads today's copy from R2 (the VM was rebuilt, or the
   disk lost it). Otherwise it starts empty, with a warning.
3. Keeps only the battles of the **last 48 hours** (`paths.BATTLELOG_WINDOW`). Without this,
   an inactive player's same 25 old battles would be copied into every day's file. `derive`
   relies on it to know which files hold a month's battles (`artifacts.md`).
4. Merges them into the player's battles of the day, deduplicated by `battleTime`: the
   same battle comes back in several runs, the newest copy wins. A player not fetched in
   this run keeps the battles the file already had.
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

Each run writes `data/raw/snapshots/{day}.json.gz` with the profiles that answered, sorted
by tag, replacing the file if it exists:

```json
{"timestamp": "2026-11-27T21:00:12.345678Z", "players": [{"tag": "...", "brawlers": [...]}, ...]}
```

`timestamp` is the time of the collection, shared by every player of the file.

## When things fail

The API has no past: what a run does not collect can be lost for good. A snapshot always
is, a battle once the player has played 25 more. So a run **keeps everything it got**: it
never drops what it collected because something else failed, and it reports what it missed.

The API client (`api.py`) tries each call up to three times on a network error or the
statuses `429`, `500`, `502`, `503` and `504`, waiting 2 s then 4 s. Other errors are not
retried. A call times out after 5 s to connect and 30 s to answer, so a hung connection
cannot block the run. On top of that, every player and club that failed is fetched once
more at the end of the run, some seconds later.

| what fails | what happens |
|---|---|
| some players, or a club | fetched again at the end of the run. If they still fail, what was collected is written, and a warning notification "Collection incomplete" lists them, as `#TAG (name)` (the name from the club list or the last snapshot). Exit code `0`: the data is uploaded and derived |
| every player of a mode | that mode writes nothing (today's battlelog file stays as it was), the other mode is written, exit code `1` |
| the API is in maintenance | what was collected before it is written, warning, exit code `0` |
| R2 is unreachable (VM) | `vm.py` runs without `--remote-fallback` and without uploads |

A snapshot that fails at 21:00 is not fetched again that day: every player of a snapshot
file shares one `timestamp`, so a profile fetched later would need its own.

Maintenance is detected from the `inMaintenance` reason in the API's error. It affects
every endpoint, so the run stops at the first one.

## Credentials

`api.py` reads `.env` at the repository root on its first call:

- `BRAWL_STARS_PROXY_URL`: when set, every call goes through the proxy on the VM, which adds
  the token (`docs/ORACLE_CLOUD_VM.md`). This is what the VM uses.
- `BRAWL_STARS_API_TOKEN`: otherwise, the token is sent directly. A token only works from
  the IP addresses declared with it.
