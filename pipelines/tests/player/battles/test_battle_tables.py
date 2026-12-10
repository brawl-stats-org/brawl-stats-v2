from player.battles.names import register_names
from player.battles.tables import Lookup, by_month, month_of, month_tables
from player.names import NameRegistry

NOV = 1793534400  # 2026-11-01 12:00:00 UTC
SHELLY, COLT, BULL = 16000000, 16000001, 16000002
STATS = {"kills": 1, "deaths": 2, "damageDealt": 3, "damageTaken": 4, "healing": 5}


def participant(tag, brawler_id=SHELLY, stats=None, ban=None, brawlers=None, name=None):
    """A participant as `merge_copies` returns it."""
    return {
        "tag": tag,
        "name": name or tag.lower(),
        "brawler": None
        if brawlers
        else {"id": brawler_id, "name": "SHELLY", "power": 11, "trophies": 1000},
        "brawlers": brawlers,
        "stats": stats,
        "ban": ban,
    }


def battle(teams, time=NOV, trophy_changes=None, **extra):
    """A battle as `merge_copies` returns it."""
    return {
        "key": None,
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
        "star": None,
        "winner": 0,
        "teams": teams,
        "trophy_changes": trophy_changes or {},
        **extra,
    }


def test_lookup_indexes_by_first_appearance():
    lookup = Lookup()
    assert [lookup.index(v) for v in ["b", "a", "b", "c"]] == [0, 1, 0, 2]
    assert lookup.values == ["b", "a", "c"]


def test_month_of_is_utc():
    assert month_of(NOV) == "2026-11"
    assert month_of(NOV - 12 * 3600 - 1) == "2026-10"  # 2026-10-31 23:59:59 UTC


def test_by_month_sorts_months_and_keeps_battle_order():
    october, first, second = battle([], time=NOV - 86400), battle([]), battle([], time=NOV + 1)
    months = by_month([first, october, second])

    assert list(months) == ["2026-10", "2026-11"]
    assert months["2026-11"] == [first, second]


def test_team_battle_rows():
    tables = month_tables(
        [
            battle(
                [[participant("#A"), participant("#B", COLT)], [participant("#C", BULL)]],
                star="#B",
                trophy_changes={"#A": [8]},
            )
        ],
        tracked={"#A", "#Z"},
    )

    assert tables["lists"] == {
        "player": ["#A"],
        "brawler": [SHELLY, COLT, BULL],
        "map": [15000001],
        "type": ["ranked"],
    }
    assert tables["battles"] == {
        "n": 1,
        "time": [NOV],
        "mode": [5],
        "map": [0],
        "type": [0],
        "duration": [91],
        "level": [None],
        "winner": [0],
        "star": [1],
    }
    assert tables["participants"] == {
        "n": 3,
        "battle": [0, 0, 0],
        "team": [0, 0, 1],
        "brawler": [0, 1, 2],
        "power": [11, 11, 11],
        "trophies": [1000, 1000, 1000],
        "player": [0, -1, -1],
        "name": [None, "#b", "#c"],
    }
    assert tables["trophy_changes"] == {"n": 1, "participant": [0], "trophy_change": [8]}
    assert tables["stats"]["n"] == tables["bans"]["n"] == tables["duels"]["n"] == 0


def test_star_is_a_participant_row_across_battles():
    tables = month_tables(
        [
            battle([[participant("#A")], [participant("#B")]]),
            battle([[participant("#A")], [participant("#C")]], time=NOV + 1, star="#C"),
        ],
        tracked=set(),
    )

    assert tables["battles"]["star"] == [None, 3]


def test_stats_rows_only_where_there_are_stats():
    with_goals = STATS | {"modeStat": {"type": "goals", "value": 2}}
    tables = month_tables(
        [
            battle(
                [
                    [participant("#A", stats=with_goals)],
                    [participant("#B"), participant("#C", stats=STATS)],
                ]
            )
        ],
        tracked=set(),
    )

    assert tables["stats"] == {
        "n": 2,
        "participant": [0, 2],
        "kills": [1, 1],
        "deaths": [2, 2],
        "damage_dealt": [3, 3],
        "damage_taken": [4, 4],
        "healing": [5, 5],
        "mode_stat": [2, None],
    }


def test_bans_use_the_brawler_list():
    tables = month_tables(
        [
            battle(
                [
                    [participant("#A", ban={"id": BULL, "name": "BULL"})],
                    [participant("#B", ban={"id": SHELLY})],
                ]
            )
        ],
        tracked=set(),
    )

    assert tables["bans"] == {"n": 2, "participant": [0, 1], "brawler": [1, 0]}
    assert tables["lists"]["brawler"] == [SHELLY, BULL]


def duelist(tag):
    return participant(
        tag,
        brawlers=[
            {
                "id": SHELLY + i,
                "name": ["SHELLY", "COLT", "BULL"][i],
                "power": 11,
                "trophies": 500 + i,
            }
            for i in range(3)
        ],
    )


def test_duels_rows_and_owner_trophy_changes_only():
    tables = month_tables(
        [battle([[duelist("#A")], [duelist("#B")]], trophy_changes={"#A": [5, 4, 4]})],
        tracked={"#A"},
    )

    assert tables["participants"]["brawler"] == [-1, -1]
    assert tables["participants"]["power"] == [-1, -1]
    assert tables["participants"]["trophies"] == [-1, -1]
    assert tables["duels"] == {
        "n": 6,
        "participant": [0, 0, 0, 1, 1, 1],
        "position": [0, 1, 2, 0, 1, 2],
        "brawler": [0, 1, 2, 0, 1, 2],
        "power": [11] * 6,
        "trophies": [500, 501, 502] * 2,
        "trophy_change": [5, 4, 4, None, None, None],
    }
    assert tables["trophy_changes"]["n"] == 0


def test_trophy_change_of_an_untracked_owner_is_dropped():
    tables = month_tables(
        [battle([[participant("#A")], [participant("#B")]], trophy_changes={"#A": [8]})],
        tracked=set(),
    )

    assert tables["trophy_changes"]["n"] == 0


def test_null_values_stay_null():
    tables = month_tables(
        [battle([[participant("#A")]], type=None, duration=None, level=3, winner=None)],
        tracked=set(),
    )

    assert tables["battles"]["type"] == [None]
    assert tables["battles"]["duration"] == [None]
    assert tables["battles"]["level"] == [3]
    assert tables["battles"]["winner"] == [None]
    assert tables["lists"]["type"] == []


def test_register_names():
    registry = NameRegistry()
    ban = {"id": BULL, "name": "BULL"}
    goals = STATS | {"modeStat": {"type": "goals", "value": 1}}
    register_names(
        battle(
            [[participant("#A", stats=goals, ban=ban)], [duelist("#B")]],
            mode=45,
            mode_name="airHockey",
            mode_family="brawlBall",
            level=3,
            level_name="Insane I",
        ),
        registry,
    )

    names = registry.to_dict()
    assert names["mode"] == {"45": {"names": ["airHockey"], "first_seen": NOV}}
    assert names["mode_family"] == {"45": {"names": ["brawlBall"], "first_seen": NOV}}
    assert names["mode_stat"] == {"45": {"names": ["goals"], "first_seen": NOV}}
    assert names["map"] == {"15000001": {"names": ["Sunny Soccer"], "first_seen": NOV}}
    assert names["level"] == {"3": {"names": ["Insane I"], "first_seen": NOV}}
    assert sorted(names["brawler"]) == [str(SHELLY), str(SHELLY + 1), str(BULL)]
    assert names["brawler"][str(BULL)]["names"] == ["BULL"]


def test_register_names_skips_missing_names_and_levels():
    registry = NameRegistry()
    register_names(battle([[participant("#A")]], map=0, map_name=None, mode_name=None), registry)

    names = registry.to_dict()
    assert "map" not in names
    assert "mode" not in names
    assert "level" not in names
    assert "mode_stat" not in names
