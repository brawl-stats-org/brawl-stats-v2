"""The battles of a month into the columnar tables of `battles/{YYYY-MM}.json`.

Decision record 0003, sections 4 and 6. A month file is a small database: each table is
`{"n": rows, column: [values], ...}`, and tables point to each other by row index
(`participants.battle` is a row of `battles`, `stats.participant` a row of
`participants`, ...). Values that repeat a lot go through the file's `lists`
(`lists.brawler[participants.brawler[i]]` is a brawler id).

Conventions: `null` is "does not apply" (no duration in showdown, no star player), `-1`
is "unknown or not on this row" (`player` of an untracked player, `brawler` of a duels
participant, whose three brawlers are in `duels`). `battles.winner` is a team index,
`null` for a draw, `NO_WINNER` (-1) for a PvE battle lost against bots.
"""

from datetime import UTC, datetime

UNKNOWN = -1

STATS = {
    "kills": "kills",
    "deaths": "deaths",
    "damage_dealt": "damageDealt",
    "damage_taken": "damageTaken",
    "healing": "healing",
}


class Lookup:
    """A list of distinct values, each given the index of its first appearance."""

    def __init__(self, values: list | None = None):
        self.values: list = []
        self.indexes: dict = {}
        for value in values or []:
            self.index(value)

    def index(self, value) -> int:
        if value not in self.indexes:
            self.indexes[value] = len(self.values)
            self.values.append(value)
        return self.indexes[value]


def table(*columns: str) -> dict:
    return {"n": 0} | {column: [] for column in columns}


def append(rows: dict, **values) -> int:
    """Appends one row to a table, returns its index."""
    for column, value in values.items():
        rows[column].append(value)
    rows["n"] += 1
    return rows["n"] - 1


def month_of(time: int) -> str:
    """`"YYYY-MM"` of a Unix time, in UTC."""
    return datetime.fromtimestamp(time, UTC).strftime("%Y-%m")


def by_month(battles: list[dict]) -> dict[str, list[dict]]:
    """The battles grouped by month of play, months in order, battles in their order."""
    months: dict[str, list[dict]] = {}
    for battle in battles:
        months.setdefault(month_of(battle["time"]), []).append(battle)
    return dict(sorted(months.items()))


def month_tables(battles: list[dict], tracked: set[str]) -> dict:
    """The tables of one month file, from that month's merged battles.

    `lists.player` holds the tracked players of the month, sorted: a participant's
    `player` is an index into it, `UNKNOWN` for anyone else. Untracked players are kept
    by name only, tracked players by tag only.
    """
    month_players = sorted(
        {p["tag"] for b in battles for team in b["teams"] for p in team} & tracked
    )
    players = {tag: index for index, tag in enumerate(month_players)}
    brawlers, maps, types = Lookup(), Lookup(), Lookup()

    rows = {
        "battles": table("time", "mode", "map", "type", "duration", "level", "winner", "star"),
        "participants": table("battle", "team", "brawler", "power", "trophies", "player", "name"),
        "stats": table("participant", *STATS, "mode_stat"),
        "trophy_changes": table("participant", "trophy_change"),
        "bans": table("participant", "brawler"),
        "duels": table("participant", "position", "brawler", "power", "trophies", "trophy_change"),
    }

    for battle in battles:
        index = append(
            rows["battles"],
            time=battle["time"],
            mode=battle["mode"],
            map=maps.index(battle["map"]),
            type=None if battle["type"] is None else types.index(battle["type"]),
            duration=battle["duration"],
            level=battle["level"],
            winner=battle["winner"],
            star=None,
        )
        for team_index, team in enumerate(battle["teams"]):
            for player in team:
                add_participant(rows, battle, index, team_index, player, players, brawlers)

    return {
        "lists": {
            "player": month_players,
            "brawler": brawlers.values,
            "map": maps.values,
            "type": types.values,
        },
        **rows,
    }


def add_participant(
    rows: dict,
    battle: dict,
    battle_index: int,
    team_index: int,
    player: dict,
    players: dict[str, int],
    brawlers: Lookup,
) -> None:
    """One merged participant into `participants` and the optional tables."""
    tag = player["tag"]
    tracked = tag in players
    brawler = player["brawler"] or {}
    participant = append(
        rows["participants"],
        battle=battle_index,
        team=team_index,
        brawler=brawlers.index(brawler["id"]) if brawler else UNKNOWN,
        power=brawler.get("power", UNKNOWN),
        trophies=brawler.get("trophies", UNKNOWN),
        player=players[tag] if tracked else UNKNOWN,
        name=None if tracked else player["name"],
    )
    if battle["star"] == tag:
        rows["battles"]["star"][battle_index] = participant

    if player["stats"] is not None:
        stats = player["stats"]
        append(
            rows["stats"],
            participant=participant,
            **{column: stats[key] for column, key in STATS.items()},
            mode_stat=(stats.get("modeStat") or {}).get("value"),
        )

    if player["ban"] is not None:
        append(rows["bans"], participant=participant, brawler=brawlers.index(player["ban"]["id"]))

    changes = battle["trophy_changes"].get(tag) if tracked else None
    if player["brawlers"] is None:
        if changes:
            append(rows["trophy_changes"], participant=participant, trophy_change=changes[0])
        return
    for position, duels_brawler in enumerate(player["brawlers"]):
        append(
            rows["duels"],
            participant=participant,
            position=position,
            brawler=brawlers.index(duels_brawler["id"]),
            power=duels_brawler["power"],
            trophies=duels_brawler["trophies"],
            trophy_change=changes[position] if changes else None,
        )
