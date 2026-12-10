"""Checks that raw player files are in the format `player derive` reads.

Required: the keys derive reads, and only those every file has had since collection started.
Extra keys are fine, so a new API field never fails the check, and older files that miss
fields the API added later stay valid. A key that is present is always type-checked.
"""

import gzip
import json
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

Kind = type | tuple[type, ...]
Fields = dict[str, Kind]
Check = Callable[[object], list[str]]

BATTLE_TIME_FORMAT = "%Y%m%dT%H%M%S.%f%z"

EVENT: Fields = {"id": int}
EVENT_OPTIONAL: Fields = {"map": (str, type(None)), "mode": str, "modeId": int}
BATTLE: Fields = {"mode": str}
BATTLE_OPTIONAL: Fields = {
    "type": str,
    "result": str,
    "rank": int,
    "trophyChange": int,
    "duration": int,
    "starPlayer": (dict, type(None)),
}
BATTLE_PLAYER: Fields = {"tag": str, "name": str}
BATTLE_BRAWLER: Fields = {"id": int, "name": str, "power": int, "trophies": int}
BATTLE_BRAWLER_OPTIONAL: Fields = {"trophyChange": int}

SNAPSHOT: Fields = {"timestamp": str, "players": list}
PLAYER: Fields = {
    "tag": str,
    "name": str,
    "trophies": int,
    "highestTrophies": int,
    "expLevel": int,
    "soloVictories": int,
    "duoVictories": int,
    "3vs3Victories": int,
    "brawlers": list,
}
# Snapshots collected by v1 (2026-03-14 to 2026-05-08) had no brawler id: restored from
# the names in #148, so every file has one.
BRAWLER: Fields = {
    "id": int,
    "name": str,
    "power": int,
    "trophies": int,
    "highestTrophies": int,
    "rank": int,
    "prestigeLevel": int,
}
# Item lists can be missing: GLOWBERT, and no other brawler, has none in the files of
# 2026-03-14 to 2026-04-22, likely a slip on the API's side around its rename to GLOWY.
BRAWLER_OPTIONAL: Fields = {
    "buffies": dict,
    "gadgets": list,
    "starPowers": list,
    "hyperCharges": list,
    "gears": list,
}
ITEM: Fields = {"id": int, "name": str}
GEAR: Fields = {"id": int, "name": str, "level": int}


def _is(value: object, kind: Kind) -> bool:
    # bool is a subclass of int in Python, but true/false is never a valid count or id
    if isinstance(value, bool):
        return kind is bool or (isinstance(kind, tuple) and bool in kind)
    return isinstance(value, kind)


def _kind_name(kind: Kind) -> str:
    kinds = kind if isinstance(kind, tuple) else (kind,)
    return " or ".join("null" if k is type(None) else k.__name__ for k in kinds)


def _fields(
    obj: object, where: str, problems: list[str], required: Fields, optional: Fields | None = None
) -> bool:
    """Checks the keys of one object. Returns False if `obj` is not an object at all."""
    if not isinstance(obj, dict):
        problems.append(f"{where}: expected an object, got {type(obj).__name__}")
        return False
    for key, kind in (required | (optional or {})).items():
        if key not in obj:
            if key in required:
                problems.append(f'{where}: missing "{key}"')
        elif not _is(obj[key], kind):
            got = type(obj[key]).__name__
            problems.append(f'{where}: "{key}" is {got}, expected {_kind_name(kind)}')
    return True


def _list(obj: dict, key: str) -> list:
    """The list at `key`, or nothing when it is missing or not a list (already reported)."""
    value = obj.get(key)
    return value if isinstance(value, list) else []


def _check_battle_player(player: object, where: str, problems: list[str]) -> None:
    if not _fields(player, where, problems, BATTLE_PLAYER):
        return
    assert isinstance(player, dict)
    if "brawler" in player:
        _fields(player["brawler"], f"{where} brawler", problems, BATTLE_BRAWLER)
    elif "brawlers" in player:
        for i, brawler in enumerate(_list(player, "brawlers")):
            _fields(
                brawler, f"{where} brawlers[{i}]", problems, BATTLE_BRAWLER, BATTLE_BRAWLER_OPTIONAL
            )
    else:
        problems.append(f'{where}: missing "brawler" and "brawlers"')


def _check_battle(item: object, where: str, problems: list[str]) -> None:
    if not _fields(item, where, problems, {"battleTime": str, "event": dict, "battle": dict}):
        return
    assert isinstance(item, dict)
    battle_time = item.get("battleTime")
    if isinstance(battle_time, str):
        try:
            datetime.strptime(battle_time, BATTLE_TIME_FORMAT)
        except ValueError:
            problems.append(f'{where}: "battleTime" {battle_time!r} is not a battle time')
    if isinstance(item.get("event"), dict):
        _fields(item["event"], f"{where} event", problems, EVENT, EVENT_OPTIONAL)

    battle = item.get("battle")
    if not isinstance(battle, dict):
        return
    _fields(battle, f"{where} battle", problems, BATTLE, BATTLE_OPTIONAL)
    if "teams" in battle:
        for t, team in enumerate(_list(battle, "teams")):
            if not isinstance(team, list):
                problems.append(f"{where} teams[{t}]: expected a list, got {type(team).__name__}")
                continue
            for p, player in enumerate(team):
                _check_battle_player(player, f"{where} teams[{t}][{p}]", problems)
    elif "players" in battle:
        for p, player in enumerate(_list(battle, "players")):
            _check_battle_player(player, f"{where} players[{p}]", problems)
    else:
        problems.append(f'{where} battle: missing "teams" and "players"')


def check_battlelogs(data: object) -> list[str]:
    """Problems in one raw battlelog file: `{tag: {"items": [battle, ...]}}`."""
    if not isinstance(data, dict):
        return [f"expected an object of player tags, got {type(data).__name__}"]
    problems: list[str] = []
    for tag, log in data.items():
        if not tag.startswith("#"):
            problems.append(f"{tag!r}: not a player tag")
        if _fields(log, tag, problems, {"items": list}):
            for i, item in enumerate(_list(log, "items")):
                _check_battle(item, f"{tag} items[{i}]", problems)
    return problems


def check_snapshots(data: object) -> list[str]:
    """Problems in one raw snapshot file: `{"timestamp": ..., "players": [player, ...]}`."""
    problems: list[str] = []
    if not _fields(data, "file", problems, SNAPSHOT):
        return problems
    assert isinstance(data, dict)
    timestamp = data.get("timestamp")
    if isinstance(timestamp, str):
        try:
            datetime.fromisoformat(timestamp)
        except ValueError:
            problems.append(f'file: "timestamp" {timestamp!r} is not an ISO date')

    for i, player in enumerate(_list(data, "players")):
        tag = player.get("tag") if isinstance(player, dict) else None
        where = f"players[{i}] {tag}" if isinstance(tag, str) else f"players[{i}]"
        if not _fields(player, where, problems, PLAYER):
            continue
        assert isinstance(player, dict)
        for j, brawler in enumerate(_list(player, "brawlers")):
            name = brawler.get("name") if isinstance(brawler, dict) else None
            at = (
                f"{where} brawlers[{j}] {name}"
                if isinstance(name, str)
                else f"{where} brawlers[{j}]"
            )
            if not _fields(brawler, at, problems, BRAWLER, BRAWLER_OPTIONAL):
                continue
            assert isinstance(brawler, dict)
            for key in ("gadgets", "starPowers", "hyperCharges"):
                for k, item in enumerate(_list(brawler, key)):
                    _fields(item, f"{at} {key}[{k}]", problems, ITEM)
            for k, gear in enumerate(_list(brawler, "gears")):
                _fields(gear, f"{at} gears[{k}]", problems, GEAR)
    return problems


def check_file(path: Path, check: Check) -> list[str]:
    """Reads one gzipped JSON file and runs `check` on it."""
    try:
        with gzip.open(path, "rt", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, EOFError, ValueError) as e:
        return [f"cannot read: {e}"]
    return check(data)


def check_dir(directory: Path, check: Check) -> dict[Path, list[str]]:
    """Problems per bad file of one raw directory. Files must be named `YYYY-MM-DD.json.gz`."""
    bad: dict[Path, list[str]] = {}
    for path in sorted(directory.iterdir()):
        try:
            datetime.strptime(path.name, "%Y-%m-%d.json.gz")
        except ValueError:
            bad[path] = ["not a daily raw file (YYYY-MM-DD.json.gz)"]
            continue
        problems = check_file(path, check)
        if problems:
            bad[path] = problems
    return bad
