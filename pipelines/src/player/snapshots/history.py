"""A player's snapshots into the history of `players/{TAG}.json` (decision record 0003, 3).

A history has one time axis, `times`, the times of the player's snapshots in order, and
everything else refers to it by index:

- **change points**, a flat `[index, value, index, value, ...]` list: a value is stored
  only when it differs from the one before. `trophies: [0, 634, 12, 640]` is 634 from
  snapshot 0, 640 from snapshot 12;
- **acquisitions**, the index of the first snapshot that has something: a brawler, a gadget,
  a buffie, a skin seen on the brawler. Nothing is ever lost, so one index says it all.

A value a snapshot does not have adds nothing: the fields v1 did not collect (before
2026-05-09) start at the first snapshot that has them.
"""

ACCOUNT_VALUES = {
    "name": "name",
    "nameColor": "name_color",
    "isQualifiedFromChampionshipChallenge": "is_qualified_from_championship_challenge",
    "bestRoboRumbleTime": "best_robo_rumble_time",
    "bestTimeAsBigBrawler": "best_time_as_big_brawler",
}
BRAWLER_VALUES = {
    "trophies": "trophies",
    "highestTrophies": "highest_trophies",
    "power": "power",
    "rank": "rank",
    "prestigeLevel": "prestige_level",
    "currentWinStreak": "current_win_streak",
    "maxWinStreak": "max_win_streak",
}
ITEMS = {"gadgets": "gadgets", "starPowers": "star_powers", "hyperCharges": "hypercharges"}
BUFFIES = {"gadget": "gadget", "starPower": "star_power", "hyperCharge": "hypercharge"}


def add_change(points: list, index: int, value) -> None:
    """Appends `index, value` to change points, unless `value` is the last value stored."""
    if not points or points[-1] != value:
        points += [index, value]


def account_values(player: dict) -> dict:
    """The rarely-changing account values the snapshot has, by artifact key. A player in no
    club has `club: None` (the API sends `{}`)."""
    values = {key: player[raw] for raw, key in ACCOUNT_VALUES.items() if raw in player}
    if "icon" in player:
        values["icon"] = player["icon"]["id"]
    if "club" in player:
        values["club"] = player["club"] or None
    return values


def new_history(tag: str) -> dict:
    return {"tag": tag, "times": [], "account": {}, "brawlers": {}}


def add_snapshot(history: dict, time: int, player: dict) -> None:
    """Adds one snapshot of the player, taken at `time` (Unix seconds, after the last one)."""
    index = len(history["times"])
    history["times"].append(time)
    for key, value in account_values(player).items():
        add_change(history["account"].setdefault(key, []), index, value)
    for brawler in player["brawlers"]:
        state = history["brawlers"].setdefault(brawler["id"], {"unlocked": index})
        add_brawler(state, index, brawler)


def add_brawler(state: dict, index: int, brawler: dict) -> None:
    """Adds one snapshot of a brawler to its history. Item lists can be missing (GLOWBERT,
    2026-03 to 2026-04): then they add nothing."""
    for raw, key in BRAWLER_VALUES.items():
        if raw in brawler:
            add_change(state.setdefault(key, []), index, brawler[raw])
    for raw, key in ITEMS.items():
        for item in brawler.get(raw) or []:
            state.setdefault(key, {}).setdefault(item["id"], index)
    for gear in brawler.get("gears") or []:
        add_change(state.setdefault("gears", {}).setdefault(gear["id"], []), index, gear["level"])
    for raw, owned in (brawler.get("buffies") or {}).items():
        if owned:
            state.setdefault("buffies", {}).setdefault(BUFFIES[raw], index)
    skin = brawler.get("skin")
    if skin:
        state.setdefault("skins", {}).setdefault(skin["id"], index)


def player_file(history: dict) -> dict:
    """The content of `players/{TAG}.json`: the history with brawlers, items, gears and
    skins sorted by id (JSON keys are strings)."""
    return {
        "tag": history["tag"],
        "times": history["times"],
        "account": history["account"],
        "brawlers": {
            str(id): sorted_ids(state) for id, state in sorted(history["brawlers"].items())
        },
    }


def sorted_ids(state: dict) -> dict:
    """A brawler's history with every id-keyed part sorted by id, ids as strings."""
    return {
        key: {str(id): value for id, value in sorted(value.items())}
        if key in ("gadgets", "star_powers", "hypercharges", "gears", "skins")
        else value
        for key, value in state.items()
    }
