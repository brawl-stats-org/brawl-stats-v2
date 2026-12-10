from player.columnar import lengths_match
from player.snapshots.accounts import SERIES, accounts_file, add_snapshot, new_accounts


def player(tag, trophies=1000, brawlers=2, **extra):
    return {
        "tag": tag,
        "trophies": trophies,
        "highestTrophies": 1200,
        "3vs3Victories": 30,
        "soloVictories": 10,
        "duoVictories": 20,
        "expLevel": 100,
        "brawlers": [{"id": 16000000 + i} for i in range(brawlers)],
        **extra,
    }


def test_one_row_per_player_per_snapshot():
    accounts = new_accounts()
    add_snapshot(accounts, 100, player("#B", trophies=900))
    add_snapshot(accounts, 100, player("#A", trophies=1000, brawlers=3))
    add_snapshot(accounts, 200, player("#B", trophies=950))

    data = accounts_file(accounts)
    assert data["lists"] == {"player": ["#B", "#A"]}
    rows = data["accounts"]
    assert rows["n"] == 3
    assert rows["time"] == [100, 100, 200]
    assert rows["player"] == [0, 1, 0]
    assert rows["trophies"] == [900, 1000, 950]
    assert rows["victories_3v3"] == [30, 30, 30]
    assert rows["brawlers"] == [2, 3, 2]
    assert lengths_match(data)


def test_values_the_snapshot_lacks_are_null():
    accounts = new_accounts()
    add_snapshot(accounts, 100, player("#A"))
    add_snapshot(accounts, 200, player("#A", fame=3, rankedElo=750, expPoints=70520))

    rows = accounts_file(accounts)["accounts"]
    assert rows["fame"] == [None, 3]
    assert rows["ranked_elo"] == [None, 750]
    assert rows["exp_points"] == [None, 70520]


def test_every_series_is_a_column():
    rows = accounts_file(new_accounts())["accounts"]

    assert list(rows) == ["n", "time", "player", *SERIES.values(), "brawlers"]
    assert rows["n"] == 0
