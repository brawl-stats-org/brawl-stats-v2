"""One raw battle, as seen in one tracked player's battlelog, into a copy.

The same battle is in the battlelog of every tracked player who played it. Each of these
copies is parsed on its own here, then `merge` makes one battle of them. A copy keeps the
raw player dicts as they are: picking what to keep from them is `merge`'s and `tables`'s job.

Battle shapes and quirks: `docs/player/official-api.md`.
"""

from datetime import date, datetime

# `winner` when the players' only team lost (a PvE battle lost against bots).
NO_WINNER = -1


def parse_time(battle_time: str) -> int:
    """`"20260324T234127.000Z"` to Unix seconds."""
    return int(datetime.strptime(battle_time, "%Y%m%dT%H%M%S.%f%z").timestamp())


def day_of(battle_time: str) -> date:
    """`"20260324T234127.000Z"` to its UTC day."""
    return date(int(battle_time[:4]), int(battle_time[4:6]), int(battle_time[6:8]))


def month_of(battle_time: str) -> str:
    """`"20260324T234127.000Z"` to `"2026-03"`, the month file the battle goes in (UTC)."""
    return f"{battle_time[:4]}-{battle_time[4:6]}"


def teams_of(battle: dict) -> list[list[dict]]:
    """The players of a battle, grouped by team, in the API's order.

    Team modes and duo/trio showdown have `teams`. The others have a flat `players` list:
    solo showdown and duels give each player their own team, PvE puts every player on
    one team against bots.
    """
    if "teams" in battle:
        return battle["teams"]
    players = battle.get("players", [])
    if "rank" in battle or battle["mode"] == "duels":
        return [[player] for player in players]
    return [players]


def owner_team(teams: list[list[dict]], owner: str) -> int:
    """Index of the team the owner played in. Raises if the owner is not in the battle."""
    for index, team in enumerate(teams):
        if any(player["tag"] == owner for player in team):
            return index
    raise ValueError(f"{owner} is not in their own battle")


def winner_of(battle: dict, teams: list[list[dict]], owner: str) -> int | None:
    """The index of the winning team, `None` for a draw, `NO_WINNER` for a lost PvE battle.

    `result` is from the owner's side, so the winner depends on the owner's team. Showdown
    has no `result`: its teams are listed in rank order, so the winner is the first one.
    """
    if "rank" in battle:
        return 0
    result = battle.get("result")
    if result == "draw":
        return None
    if result not in ("victory", "defeat"):
        raise ValueError(f"unknown battle result: {result!r}")
    if len(teams) == 1:
        return 0 if result == "victory" else NO_WINNER
    own = owner_team(teams, owner)
    if result == "victory":
        return own
    return 1 - own


def owner_trophy_changes(battle: dict, teams: list[list[dict]], owner: str) -> list[int]:
    """The owner's trophy changes, one per brawler they played: one value, or three in
    duels. Empty when the battle gives none (friendly, PvE).

    In duels the API also gives the opponent's changes: they are left out, like every
    change that is not the owner's (decision record 0003, section 4).
    """
    if battle["mode"] == "duels":
        player = teams[owner_team(teams, owner)][0]
        return [brawler["trophyChange"] for brawler in player["brawlers"]]
    change = battle.get("trophyChange")
    return [] if change is None else [change]


def parse_battle(item: dict, owner: str) -> dict:
    """One raw battlelog item, from `owner`'s battlelog, into a copy of the battle.

    `key` identifies the battle across copies: its time and the tags of everyone in it
    (two battles can start in the same second). Names (`mode_name`, `map_name`,
    `level_name`) are only kept for the names table; `None` when the API gives none.
    """
    event, battle = item["event"], item["battle"]
    teams = teams_of(battle)
    time = parse_time(item["battleTime"])
    mode_name = event.get("mode")
    level = battle.get("level") or {}
    star = battle.get("starPlayer") or {}
    return {
        "key": (time, frozenset(player["tag"] for team in teams for player in team)),
        "time": time,
        "mode": event["modeId"],
        "mode_name": None if mode_name == "unknown" else mode_name,
        "mode_family": battle["mode"],
        "map": event["id"],
        "map_name": event.get("map"),
        "type": battle.get("type"),
        "duration": battle.get("duration"),
        "level": level.get("id"),
        "level_name": level.get("name"),
        "star": star.get("tag"),
        "winner": winner_of(battle, teams, owner),
        "teams": teams,
        "owner": owner,
        "trophy_changes": owner_trophy_changes(battle, teams, owner),
    }
