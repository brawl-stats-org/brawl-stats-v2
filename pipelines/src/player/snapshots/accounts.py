"""Every player's snapshots into `accounts.json` (decision record 0003, section 3).

One row per player per snapshot, each account value as a series (its value at every
snapshot), not as change points: these values change in up to half of the snapshots, the
file is small, and a series is drawn as a chart directly. It holds every player, so a page
comparing players loads one file.

A value the snapshot does not have is `null`: ranked values, `expPoints` and
`totalPrestigeLevel` before 2026-05-09 (v1 did not collect them), `fame` before 2026-09-05.
"""

from ..columnar import Lookup, append, table

SERIES = {
    "trophies": "trophies",
    "highestTrophies": "highest_trophies",
    "3vs3Victories": "victories_3v3",
    "soloVictories": "victories_solo",
    "duoVictories": "victories_duo",
    "expLevel": "exp_level",
    "expPoints": "exp_points",
    "fame": "fame",
    "totalPrestigeLevel": "total_prestige_level",
    "rankedElo": "ranked_elo",
    "rankedRank": "ranked_rank",
    "highestSeasonRankedElo": "highest_season_ranked_elo",
    "highestSeasonRankedRank": "highest_season_ranked_rank",
    "highestAllTimeRankedElo": "highest_all_time_ranked_elo",
    "highestAllTimeRankedRank": "highest_all_time_ranked_rank",
    "rankedSeasonId": "ranked_season_id",
}


def new_accounts() -> dict:
    return {
        "players": Lookup(),
        "rows": table("time", "player", *SERIES.values(), "brawlers"),
    }


def add_snapshot(accounts: dict, time: int, player: dict) -> None:
    """One row for one player's snapshot taken at `time`. `player` is an index into
    `lists.player` (players in order of first snapshot), `brawlers` the number unlocked."""
    append(
        accounts["rows"],
        time=time,
        player=accounts["players"].index(player["tag"]),
        **{key: player.get(raw) for raw, key in SERIES.items()},
        brawlers=len(player["brawlers"]),
    )


def accounts_file(accounts: dict) -> dict:
    """The content of `accounts.json`."""
    return {"lists": {"player": accounts["players"].values}, "accounts": accounts["rows"]}
