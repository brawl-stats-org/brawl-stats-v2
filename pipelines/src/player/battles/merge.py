"""Every copy of the same battle into one battle.

A battle is in the battlelog of every tracked player who played it, and often in two daily
raw files (a battlelog holds the last 25 battles, fetched every day). The copies agree on
the battle, except on what is the owner's alone (`result`, trophy changes) and on a few
values the API changed between fetches:

- `stats` and `bannedBrawler` became public on 2026-11-11: copies of the same battle
  fetched before that have none, later ones have them. Values never differ.
- A player's name is their name when the battlelog was fetched: a player renamed between
  two fetches has two names. The earliest copy's name is kept, the closest to the battle.

So copies must come **earliest first**: by raw file date, then by owner tag.
"""

from collections.abc import Iterable


def group_copies(copies: Iterable[dict]) -> dict[tuple, list[dict]]:
    """The copies grouped by battle `key`, each group in the order the copies came in."""
    groups: dict[tuple, list[dict]] = {}
    for copy in copies:
        groups.setdefault(copy["key"], []).append(copy)
    return groups


def merged_winner(copies: list[dict]) -> int | None:
    """The `winner` the copies agree on. Raises if they disagree, except in PvE.

    megaBoss20P (2026-09, 20 players against a boss) gave each player their own result:
    victory only for those who survived until the boss was killed. Two of its battles have
    copies that disagree; they are recorded as a victory (decided by @louisbgl, #128).
    """
    winners = {copy["winner"] for copy in copies}
    if len(winners) == 1:
        return copies[0]["winner"]
    if len(copies[0]["teams"]) == 1:
        return 0
    raise ValueError(f"copies of the battle at {copies[0]['time']} disagree on the winner")


def first_present(copies: list[dict], tag: str, field: str):
    """`field` of player `tag` in the first copy that has it, else `None`."""
    for copy in copies:
        for team in copy["teams"]:
            for player in team:
                if player["tag"] == tag and player.get(field) is not None:
                    return player[field]
    return None


def merged_participant(player: dict, copies: list[dict]) -> dict:
    """One player of the battle, from the earliest copy, with `stats` and `ban` taken from
    the first copy that has them. Duels brawlers lose their `trophyChange`: an owner's
    changes are in the battle's `trophy_changes`, an opponent's are not kept."""
    brawlers = player.get("brawlers")
    return {
        "tag": player["tag"],
        "name": player["name"],
        "brawler": player.get("brawler"),
        "brawlers": None
        if brawlers is None
        else [
            {key: value for key, value in brawler.items() if key != "trophyChange"}
            for brawler in brawlers
        ],
        "stats": first_present(copies, player["tag"], "stats"),
        "ban": first_present(copies, player["tag"], "bannedBrawler"),
    }


def merge_copies(copies: list[dict]) -> dict:
    """The copies of one battle, earliest first, into one battle.

    Battle values come from the earliest copy (the copies agree on them). `trophy_changes`
    maps each owner to their changes, from their earliest copy that has any.
    """
    first = copies[0]
    trophy_changes: dict[str, list[int]] = {}
    for copy in copies:
        if copy["trophy_changes"]:
            trophy_changes.setdefault(copy["owner"], copy["trophy_changes"])
    battle = {
        key: value
        for key, value in first.items()
        if key not in ("teams", "owner", "trophy_changes", "winner")
    }
    battle["winner"] = merged_winner(copies)
    battle["teams"] = [
        [merged_participant(player, copies) for player in team] for team in first["teams"]
    ]
    battle["trophy_changes"] = trophy_changes
    return battle


def merge_battles(copies: Iterable[dict]) -> list[dict]:
    """Every copy, earliest first, into battles sorted by time then players' tags."""
    groups = group_copies(copies)
    return [merge_copies(groups[key]) for key in sorted(groups, key=lambda k: (k[0], sorted(k[1])))]
