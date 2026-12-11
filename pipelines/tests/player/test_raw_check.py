import copy
import gzip
import json

from player.raw_check import check_battlelogs, check_dir, check_snapshots

BRAWLER = {"id": 16000000, "name": "SHELLY", "power": 11, "trophies": 1000}
TEAM_BATTLE = {
    "battleTime": "20261203T101500.000Z",
    "event": {"id": 15000001, "mode": "brawlBall", "modeId": 5, "map": "Sunny Soccer"},
    "battle": {
        "mode": "brawlBall",
        "type": "ranked",
        "result": "victory",
        "duration": 91,
        "trophyChange": 8,
        "starPlayer": None,
        "teams": [
            [{"tag": "#AAA", "name": "a", "brawler": dict(BRAWLER)}],
            [{"tag": "#BBB", "name": "b", "brawler": dict(BRAWLER)}],
        ],
    },
}
DUELS_BATTLE = {
    "battleTime": "20261203T102000.000Z",
    "event": {"id": 15000002, "map": None},
    "battle": {
        "mode": "duels",
        "players": [
            {"tag": "#AAA", "name": "a", "brawlers": [BRAWLER | {"trophyChange": -3}]},
            {"tag": "#BBB", "name": "b", "brawlers": [dict(BRAWLER)]},
        ],
    },
}
BATTLELOGS = {"#AAA": {"items": [TEAM_BATTLE, DUELS_BATTLE]}}

SNAPSHOT_BRAWLER = {
    "id": 16000000,
    "name": "SHELLY",
    "power": 11,
    "trophies": 1000,
    "highestTrophies": 1100,
    "rank": 5,
    "prestigeLevel": 1,
    "gadgets": [{"id": 23000255, "name": "FAST FORWARD"}],
    "starPowers": [],
    "hyperCharges": [],
    "gears": [{"id": 62000002, "name": "DAMAGE", "level": 3}],
}
SNAPSHOTS = {
    "timestamp": "2026-12-03T21:00:00.000000Z",
    "players": [
        {
            "tag": "#AAA",
            "name": "a",
            "trophies": 1000,
            "highestTrophies": 1100,
            "expLevel": 100,
            "soloVictories": 1,
            "duoVictories": 2,
            "3vs3Victories": 3,
            "brawlers": [SNAPSHOT_BRAWLER],
        }
    ],
}
# v1's own format: snake_case keys and items as bare ids
V1_SNAPSHOTS = {
    "timestamp": "2026-05-10T01:15:10.466088+02:00",
    "players": [
        {
            "tag": "#AAA",
            "name": "a",
            "trophies": 1000,
            "highest_trophies": 1100,
            "exp_level": 100,
            "solo_victories": 1,
            "duo_victories": 2,
            "victories_3v3": 3,
            "brawlers": [
                {
                    "name": "SHELLY",
                    "power": 11,
                    "trophies": 1000,
                    "highest_trophies": 1100,
                    "rank": 5,
                    "prestige_level": 1,
                    "gadget_ids": [23000255],
                }
            ],
        }
    ],
}


def test_valid_battlelogs_pass():
    assert check_battlelogs(BATTLELOGS) == []


def test_valid_snapshots_pass():
    assert check_snapshots(SNAPSHOTS) == []


def test_extra_and_missing_optional_keys_pass():
    snapshots = copy.deepcopy(SNAPSHOTS)
    brawler = snapshots["players"][0]["brawlers"][0]
    brawler["skin"] = {"id": 29000722, "name": "NEW FIELD"}
    del brawler["gadgets"]
    assert check_snapshots(snapshots) == []


def test_v1_snapshot_is_rejected():
    problems = check_snapshots(V1_SNAPSHOTS)
    assert 'players[0] #AAA: missing "highestTrophies"' in problems
    assert 'players[0] #AAA brawlers[0] SHELLY: missing "prestigeLevel"' in problems


def test_snapshot_brawler_without_id_is_reported():
    snapshots = copy.deepcopy(SNAPSHOTS)
    del snapshots["players"][0]["brawlers"][0]["id"]
    assert check_snapshots(snapshots) == ['players[0] #AAA brawlers[0] SHELLY: missing "id"']


def test_missing_key_is_reported_with_its_place():
    battlelogs = copy.deepcopy(BATTLELOGS)
    del battlelogs["#AAA"]["items"][0]["battle"]["teams"][1][0]["brawler"]["power"]
    assert check_battlelogs(battlelogs) == ['#AAA items[0] teams[1][0] brawler: missing "power"']


def test_wrong_types_are_reported():
    battlelogs = copy.deepcopy(BATTLELOGS)
    battle = battlelogs["#AAA"]["items"][0]
    battle["battleTime"] = "2026-12-03 10:15"
    battle["battle"]["duration"] = True
    assert check_battlelogs(battlelogs) == [
        "#AAA items[0]: \"battleTime\" '2026-12-03 10:15' is not a battle time",
        '#AAA items[0] battle: "duration" is bool, expected int',
    ]


def test_battle_without_players_is_reported():
    battlelogs = copy.deepcopy(BATTLELOGS)
    del battlelogs["#AAA"]["items"][1]["battle"]["players"]
    assert check_battlelogs(battlelogs) == ['#AAA items[1] battle: missing "teams" and "players"']


def test_check_dir_reports_only_bad_files(tmp_path):
    def write(name, data):
        with gzip.open(tmp_path / name, "wt", encoding="utf-8") as f:
            json.dump(data, f)

    write("2026-12-02.json.gz", SNAPSHOTS)
    write("2026-12-03.json.gz", V1_SNAPSHOTS)
    (tmp_path / "2026-12-04.json.gz").write_bytes(b"not gzip")
    (tmp_path / "notes.txt").write_text("")

    bad = check_dir(tmp_path, check_snapshots)

    assert sorted(path.name for path in bad) == [
        "2026-12-03.json.gz",
        "2026-12-04.json.gz",
        "notes.txt",
    ]
    assert bad[tmp_path / "2026-12-04.json.gz"][0].startswith("cannot read:")


def test_check_dir_names_a_file_that_is_not_a_daily_one(tmp_path):
    (tmp_path / "1-notes.txt").write_text("")  # sorts before the daily file
    with gzip.open(tmp_path / "2026-12-03.json.gz", "wt", encoding="utf-8") as f:
        json.dump(V1_SNAPSHOTS, f)

    bad = check_dir(tmp_path, check_snapshots)

    assert bad[tmp_path / "1-notes.txt"] == ["not a daily raw file (YYYY-MM-DD.json.gz)"]
    assert tmp_path / "2026-12-03.json.gz" in bad  # checked after the bad name


def test_items_and_gears_are_checked_with_their_place():
    snapshots = copy.deepcopy(SNAPSHOTS)
    brawler = snapshots["players"][0]["brawlers"][0]
    brawler["gadgets"] = [{"id": 23000255}]
    brawler["starPowers"] = [{"id": "x", "name": "S"}]
    brawler["hyperCharges"] = ["not an object"]
    brawler["gears"] = [{"id": 62000002, "name": "DAMAGE"}]

    assert check_snapshots(snapshots) == [
        'players[0] #AAA brawlers[0] SHELLY gadgets[0]: missing "name"',
        'players[0] #AAA brawlers[0] SHELLY starPowers[0]: "id" is str, expected int',
        "players[0] #AAA brawlers[0] SHELLY hyperCharges[0]: expected an object, got str",
        'players[0] #AAA brawlers[0] SHELLY gears[0]: missing "level"',
    ]


def test_optional_brawler_keys_are_type_checked_when_present():
    snapshots = copy.deepcopy(SNAPSHOTS)
    snapshots["players"][0]["brawlers"][0]["buffies"] = []

    assert check_snapshots(snapshots) == [
        'players[0] #AAA brawlers[0] SHELLY: "buffies" is list, expected dict'
    ]


def test_snapshot_objects_that_are_not_objects():
    snapshots = copy.deepcopy(SNAPSHOTS)
    snapshots["players"].append("not a player")
    snapshots["players"][0]["brawlers"].append(7)

    assert check_snapshots(snapshots) == [
        "players[0] #AAA brawlers[1]: expected an object, got int",
        "players[1]: expected an object, got str",
    ]
    assert check_snapshots(["a list"]) == ["file: expected an object, got list"]


def test_a_snapshot_timestamp_must_be_a_date():
    snapshots = copy.deepcopy(SNAPSHOTS)
    snapshots["timestamp"] = "yesterday"

    assert check_snapshots(snapshots) == ["file: \"timestamp\" 'yesterday' is not an ISO date"]


def test_a_brawler_without_a_name_is_placed_by_index():
    snapshots = copy.deepcopy(SNAPSHOTS)
    del snapshots["players"][0]["brawlers"][0]["name"]
    assert check_snapshots(snapshots) == ['players[0] #AAA brawlers[0]: missing "name"']

    del snapshots["players"][0]["tag"]
    assert check_snapshots(snapshots) == [
        'players[0]: missing "tag"',
        'players[0] brawlers[0]: missing "name"',
    ]


def test_duels_brawlers_and_players_are_checked():
    battlelogs = copy.deepcopy(BATTLELOGS)
    duels = battlelogs["#AAA"]["items"][1]["battle"]
    del duels["players"][0]["brawlers"][0]["power"]
    duels["players"][1]["brawlers"][0]["trophyChange"] = "+3"
    duels["players"].append({"tag": "#CCC", "name": "c"})

    assert check_battlelogs(battlelogs) == [
        '#AAA items[1] players[0] brawlers[0]: missing "power"',
        '#AAA items[1] players[1] brawlers[0]: "trophyChange" is str, expected int',
        '#AAA items[1] players[2]: missing "brawler" and "brawlers"',
    ]


def test_battlelog_shapes_that_are_wrong():
    battlelogs: dict = copy.deepcopy(BATTLELOGS)
    team_battle = battlelogs["#AAA"]["items"][0]
    team_battle["battle"]["teams"][1] = "not a team"
    team_battle["event"]["modeId"] = "5"
    battlelogs["#AAA"]["items"].append("not a battle")
    battlelogs["NOHASH"] = {"items": []}
    battlelogs["#BBB"] = {"no": "items"}

    assert check_battlelogs(battlelogs) == [
        '#AAA items[0] event: "modeId" is str, expected int',
        "#AAA items[0] teams[1]: expected a list, got str",
        "#AAA items[2]: expected an object, got str",
        "'NOHASH': not a player tag",
        '#BBB: missing "items"',
    ]
    assert check_battlelogs([]) == ["expected an object of player tags, got list"]


def test_bool_is_not_an_int():
    battlelogs = copy.deepcopy(BATTLELOGS)
    battlelogs["#AAA"]["items"][0]["battle"]["teams"][0][0]["brawler"]["power"] = True

    assert check_battlelogs(battlelogs) == [
        '#AAA items[0] teams[0][0] brawler: "power" is bool, expected int'
    ]


def test_a_nullable_field_names_both_kinds():
    battlelogs = copy.deepcopy(BATTLELOGS)
    battlelogs["#AAA"]["items"][0]["event"]["map"] = 7

    assert check_battlelogs(battlelogs) == [
        '#AAA items[0] event: "map" is int, expected str or null'
    ]


def test_every_bad_element_is_reported_not_only_the_first():
    battlelogs: dict = copy.deepcopy(BATTLELOGS)
    teams = battlelogs["#AAA"]["items"][0]["battle"]["teams"]
    teams[0] = "not a team"
    teams[1][0] = "not a player"
    snapshots: dict = copy.deepcopy(SNAPSHOTS)
    snapshots["players"].insert(0, "not a player")
    brawlers = snapshots["players"][1]["brawlers"]
    brawlers.insert(0, "not a brawler")
    brawlers[1]["gears"] = [{"id": 62000002, "name": "DAMAGE"}]

    assert check_battlelogs(battlelogs) == [
        "#AAA items[0] teams[0]: expected a list, got str",
        "#AAA items[0] teams[1][0]: expected an object, got str",
    ]
    assert check_snapshots(snapshots) == [
        "players[0]: expected an object, got str",
        "players[1] #AAA brawlers[0]: expected an object, got str",
        'players[1] #AAA brawlers[1] SHELLY gears[0]: missing "level"',
    ]
