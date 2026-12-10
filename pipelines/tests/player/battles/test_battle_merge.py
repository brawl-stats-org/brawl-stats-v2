import pytest

from player.battles.merge import merge_battles, merge_copies
from player.battles.parse import NO_WINNER


def player(tag, name=None, stats=None, ban=None, **extra):
    raw = {"tag": tag, "name": name or tag.lower(), "brawler": {"id": 16000000, "power": 11}}
    if stats is not None:
        raw["stats"] = stats
    if ban is not None:
        raw["bannedBrawler"] = ban
    return raw | extra


def copy(owner, teams, winner: int | None = 0, trophy_changes=(), time=100, **extra):
    """A parsed copy, as `parse_battle` returns it."""
    return {
        "key": (time, frozenset(p["tag"] for team in teams for p in team)),
        "time": time,
        "mode": 5,
        "mode_name": "brawlBall",
        "mode_family": "brawlBall",
        "map": 15000001,
        "map_name": "Sunny Soccer",
        "type": "ranked",
        "duration": 91,
        "level": None,
        "level_name": None,
        "star": "#A",
        "winner": winner,
        "teams": teams,
        "owner": owner,
        "trophy_changes": list(trophy_changes),
        **extra,
    }


def tags(battle):
    return [[p["tag"] for p in team] for team in battle["teams"]]


STATS = {"kills": 1, "deaths": 2, "damageDealt": 3, "damageTaken": 4, "healing": 5}


def test_single_copy():
    battle = merge_copies([copy("#A", [[player("#A")], [player("#B")]], trophy_changes=[8])])

    assert tags(battle) == [["#A"], ["#B"]]
    assert battle["winner"] == 0
    assert battle["trophy_changes"] == {"#A": [8]}
    assert battle["map"] == 15000001
    assert "owner" not in battle


def test_two_tracked_players_keep_their_own_trophy_changes():
    teams = [[player("#A"), player("#B")], [player("#C")]]
    battle = merge_copies(
        [copy("#A", teams, trophy_changes=[8]), copy("#B", teams, trophy_changes=[6])]
    )

    assert battle["trophy_changes"] == {"#A": [8], "#B": [6]}


def test_same_owner_on_two_days_keeps_the_earliest_change():
    teams = [[player("#A")], [player("#B")]]
    battle = merge_copies(
        [copy("#A", teams, trophy_changes=[8]), copy("#A", teams, trophy_changes=[9])]
    )

    assert battle["trophy_changes"] == {"#A": [8]}


def test_no_trophy_change_gives_no_entry():
    battle = merge_copies([copy("#A", [[player("#A")], [player("#B")]])])

    assert battle["trophy_changes"] == {}


def test_stats_and_ban_come_from_the_copy_that_has_them():
    before = [[player("#A")], [player("#B")]]
    after = [[player("#A", stats=STATS, ban={"id": 16000001})], [player("#B", stats=STATS)]]
    battle = merge_copies([copy("#A", before), copy("#A", after)])

    assert battle["teams"][0][0]["stats"] == STATS
    assert battle["teams"][0][0]["ban"] == {"id": 16000001}
    assert battle["teams"][1][0]["stats"] == STATS
    assert battle["teams"][1][0]["ban"] is None


def test_no_stats_anywhere_is_none():
    battle = merge_copies([copy("#A", [[player("#A")], [player("#B")]])])

    assert battle["teams"][0][0]["stats"] is None


def test_name_of_the_earliest_copy_is_kept():
    early = [[player("#A")], [player("#B", name="old")]]
    late = [[player("#A")], [player("#B", name="new")]]

    assert merge_copies([copy("#A", early), copy("#A", late)])["teams"][1][0]["name"] == "old"


def test_draw_stays_a_draw():
    teams = [[player("#A")], [player("#B")]]
    battle = merge_copies([copy("#A", teams, winner=None), copy("#B", teams, winner=None)])

    assert battle["winner"] is None


def test_team_battle_copies_disagreeing_on_the_winner_raise():
    teams = [[player("#A")], [player("#B")]]
    with pytest.raises(ValueError, match="disagree on the winner"):
        merge_copies([copy("#A", teams, winner=0), copy("#B", teams, winner=1)])


def test_pve_copies_disagreeing_on_the_winner_are_a_victory():
    teams = [[player("#A"), player("#B")]]
    battle = merge_copies([copy("#A", teams, winner=NO_WINNER), copy("#B", teams, winner=0)])

    assert battle["winner"] == 0


def test_duels_brawlers_lose_their_trophy_change():
    duelist = {
        "tag": "#B",
        "name": "b",
        "brawlers": [{"id": 16000000, "power": 11, "trophies": 500, "trophyChange": -2}],
    }
    battle = merge_copies([copy("#A", [[player("#A")], [duelist]], trophy_changes=[5, 4, 4])])

    assert battle["teams"][1][0]["brawlers"] == [{"id": 16000000, "power": 11, "trophies": 500}]
    assert battle["teams"][1][0]["brawler"] is None
    assert battle["teams"][0][0]["brawlers"] is None
    assert battle["trophy_changes"] == {"#A": [5, 4, 4]}


def test_merge_battles_groups_by_key_and_sorts_by_time_then_tags():
    late = [[player("#A")], [player("#B")]]
    same_second_other_players = [[player("#A")], [player("#C")]]
    battles = merge_battles(
        [
            copy("#A", late, time=200, trophy_changes=[1]),
            copy("#A", same_second_other_players, time=100),
            copy("#A", [[player("#A")], [player("#B")]], time=100),
            copy("#B", late, time=200, trophy_changes=[2]),
        ]
    )

    assert [(b["time"], tags(b)) for b in battles] == [
        (100, [["#A"], ["#B"]]),
        (100, [["#A"], ["#C"]]),
        (200, [["#A"], ["#B"]]),
    ]
    assert battles[2]["trophy_changes"] == {"#A": [1], "#B": [2]}
