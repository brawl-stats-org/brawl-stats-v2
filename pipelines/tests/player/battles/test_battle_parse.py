import pytest

from datetime import date

from player.battles.parse import NO_WINNER, day_of, month_of, parse_battle, parse_time

TIME = "20261203T101500.000Z"
UNIX = 1796292900  # 2026-12-03 10:15:00 UTC


def brawler(id=16000000, name="SHELLY", power=11, trophies=1000, **extra):
    return {"id": id, "name": name, "power": power, "trophies": trophies, **extra}


def player(tag, **extra):
    return {"tag": tag, "name": tag.lower(), "brawler": brawler(), **extra}


def duelist(tag, changes):
    return {
        "tag": tag,
        "name": tag.lower(),
        "brawlers": [brawler(id=16000000 + i, trophyChange=c) for i, c in enumerate(changes)],
    }


def item(battle, event=None):
    event = event or {"id": 15000001, "mode": "brawlBall", "modeId": 5, "map": "Sunny Soccer"}
    return {"battleTime": TIME, "event": event, "battle": battle}


def team_battle(result="victory", teams=None, **extra):
    teams = teams or [[player("#A"), player("#B")], [player("#C"), player("#D")]]
    return item(
        {
            "mode": "brawlBall",
            "type": "ranked",
            "result": result,
            "duration": 91,
            "trophyChange": 8,
            "starPlayer": {"tag": "#B", "name": "b", "brawler": brawler()},
            "teams": teams,
            **extra,
        }
    )


def test_parse_time():
    assert parse_time(TIME) == UNIX


def test_day_of():
    assert day_of("20261031T235959.000Z") == date(2026, 10, 31)


def test_month_of():
    assert month_of(TIME) == "2026-12"
    assert month_of("20261031T235959.000Z") == "2026-10"


def test_team_battle_fields():
    copy = parse_battle(team_battle(), "#A")

    assert copy["time"] == UNIX
    assert copy["key"] == (UNIX, frozenset({"#A", "#B", "#C", "#D"}))
    assert copy["mode"] == 5
    assert copy["mode_name"] == "brawlBall"
    assert copy["mode_family"] == "brawlBall"
    assert copy["map"] == 15000001
    assert copy["map_name"] == "Sunny Soccer"
    assert copy["type"] == "ranked"
    assert copy["duration"] == 91
    assert copy["level"] is None
    assert copy["star"] == "#B"
    assert copy["owner"] == "#A"
    assert copy["trophy_changes"] == [8]
    assert [[p["tag"] for p in team] for team in copy["teams"]] == [["#A", "#B"], ["#C", "#D"]]


@pytest.mark.parametrize(
    "owner, result, winner",
    [
        ("#A", "victory", 0),
        ("#A", "defeat", 1),
        ("#C", "victory", 1),
        ("#C", "defeat", 0),
    ],
)
def test_winner_follows_the_owner_team(owner, result, winner):
    assert parse_battle(team_battle(result), owner)["winner"] == winner


def test_draw_has_no_winner():
    assert parse_battle(team_battle("draw"), "#C")["winner"] is None


def test_unknown_result_raises():
    with pytest.raises(ValueError, match="unknown battle result"):
        parse_battle(team_battle("abandoned"), "#A")


def test_owner_not_in_the_battle_raises():
    with pytest.raises(ValueError, match="#Z is not in their own battle"):
        parse_battle(team_battle(), "#Z")


def test_the_same_battle_from_both_teams_gives_the_same_winner_and_key():
    from_a = parse_battle(team_battle("victory"), "#A")
    from_c = parse_battle(team_battle("defeat"), "#C")

    assert from_a["winner"] == from_c["winner"] == 0
    assert from_a["key"] == from_c["key"]


def test_no_star_player_and_no_trophy_change():
    battle = team_battle(starPlayer=None, type="friendly")
    del battle["battle"]["trophyChange"]

    copy = parse_battle(battle, "#A")
    assert copy["star"] is None
    assert copy["trophy_changes"] == []


def test_battle_with_a_single_team():
    copy = parse_battle(team_battle(teams=[[player("#A")]]), "#A")

    assert copy["winner"] == 0


def test_null_map_and_unknown_mode():
    event = {"id": 0, "mode": "unknown", "modeId": 45, "map": None}
    copy = parse_battle(item(team_battle()["battle"], event), "#A")

    assert copy["map"] == 0
    assert copy["map_name"] is None
    assert copy["mode"] == 45
    assert copy["mode_name"] is None


def test_event_mode_and_mode_family_differ():
    event = {"id": 15000002, "mode": "brawlArena", "modeId": 48, "map": "Arena"}
    battle = team_battle()["battle"] | {"mode": "siege"}

    copy = parse_battle(item(battle, event), "#A")
    assert copy["mode"] == 48
    assert copy["mode_name"] == "brawlArena"
    assert copy["mode_family"] == "siege"


def solo_showdown():
    return item(
        {
            "mode": "soloShowdown",
            "type": "ranked",
            "rank": 2,
            "trophyChange": 6,
            "players": [player("#X"), player("#A"), player("#Y")],
        },
        {"id": 15000003, "mode": "soloShowdown", "modeId": 6, "map": "Skull Creek"},
    )


def test_solo_showdown_puts_each_player_in_a_team_ranked_first_wins():
    copy = parse_battle(solo_showdown(), "#A")

    assert [[p["tag"] for p in team] for team in copy["teams"]] == [["#X"], ["#A"], ["#Y"]]
    assert copy["winner"] == 0
    assert copy["duration"] is None
    assert copy["trophy_changes"] == [6]


def test_duo_showdown_keeps_its_teams():
    battle = {
        "mode": "duoShowdown",
        "type": "ranked",
        "rank": 1,
        "trophyChange": 9,
        "teams": [[player("#A"), player("#B")], [player("#X"), player("#Y")]],
    }
    copy = parse_battle(item(battle), "#A")

    assert len(copy["teams"]) == 2
    assert copy["winner"] == 0


def duels(result="victory"):
    return item(
        {
            "mode": "duels",
            "type": "ranked",
            "result": result,
            "duration": 120,
            "players": [duelist("#X", [-2, 0, 0]), duelist("#A", [5, 4, 4])],
        },
        {"id": 15000004, "mode": "duels", "modeId": 24, "map": "Duel Map"},
    )


def test_duels_two_teams_of_one():
    copy = parse_battle(duels("victory"), "#A")

    assert [[p["tag"] for p in team] for team in copy["teams"]] == [["#X"], ["#A"]]
    assert copy["winner"] == 1
    assert parse_battle(duels("defeat"), "#A")["winner"] == 0


def test_duels_keeps_only_the_owner_trophy_changes():
    assert parse_battle(duels(), "#A")["trophy_changes"] == [5, 4, 4]


def pve(result):
    return item(
        {
            "mode": "lastStand",
            "type": None,
            "result": result,
            "level": {"id": 3, "name": "Insane I"},
            "players": [player("#A"), player("#B"), player("#C")],
        },
        {"id": 15000005, "mode": "megaBoss", "modeId": 61, "map": "Boss Map"},
    )


def test_pve_players_are_one_team():
    copy = parse_battle(pve("victory"), "#B")

    assert [[p["tag"] for p in team] for team in copy["teams"]] == [["#A", "#B", "#C"]]
    assert copy["winner"] == 0
    assert copy["type"] is None
    assert copy["level"] == 3
    assert copy["level_name"] == "Insane I"
    assert copy["mode_family"] == "lastStand"
    assert copy["trophy_changes"] == []


def test_lost_pve_has_no_winner_team():
    assert parse_battle(pve("defeat"), "#B")["winner"] == NO_WINNER
