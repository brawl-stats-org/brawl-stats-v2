import copy

from player.snapshots.history import (
    account_values,
    add_change,
    add_snapshot,
    new_history,
    player_file,
)

SHELLY, COLT = 16000000, 16000001
DAY = 86400


def brawler(id=SHELLY, trophies=500, **extra):
    return {
        "id": id,
        "name": "SHELLY",
        "power": 9,
        "trophies": trophies,
        "highestTrophies": 600,
        "rank": 20,
        "prestigeLevel": 0,
        "gadgets": [],
        "starPowers": [],
        "hyperCharges": [],
        "gears": [],
        **extra,
    }


def player(*brawlers, **extra):
    return {"tag": "#A", "name": "a", "brawlers": list(brawlers), **extra}


def history_of(*players):
    history = new_history("#A")
    for i, p in enumerate(players):
        add_snapshot(history, 1000 + i * DAY, p)
    return player_file(history)


def test_add_change_stores_only_changes():
    points: list = []
    for index, value in enumerate([5, 5, 6, 6, 5]):
        add_change(points, index, value)

    assert points == [0, 5, 2, 6, 4, 5]


def test_add_change_tells_a_value_from_an_index():
    points: list = []
    add_change(points, 0, 1)
    add_change(points, 1, 0)  # the last stored value is 1, not the index 0

    assert points == [0, 1, 1, 0]


def test_times_are_the_player_snapshots():
    history = history_of(player(brawler()), player(brawler()))

    assert history["tag"] == "#A"
    assert history["times"] == [1000, 1000 + DAY]


def test_a_value_that_does_not_change_is_stored_once():
    history = history_of(*[player(brawler(trophies=500))] * 3)

    assert history["brawlers"][str(SHELLY)]["trophies"] == [0, 500]
    assert history["brawlers"][str(SHELLY)]["power"] == [0, 9]


def test_a_change_is_stored_at_its_index():
    history = history_of(player(brawler()), player(brawler()), player(brawler(trophies=510)))

    assert history["brawlers"][str(SHELLY)]["trophies"] == [0, 500, 2, 510]


def test_a_brawler_unlocked_later():
    history = history_of(player(brawler()), player(brawler(), brawler(COLT)))

    assert history["brawlers"][str(SHELLY)]["unlocked"] == 0
    assert history["brawlers"][str(COLT)]["unlocked"] == 1
    assert history["brawlers"][str(COLT)]["trophies"] == [1, 500]


def test_items_acquired_are_indexes():
    gadget = {"id": 23000255, "name": "FAST FORWARD"}
    later = brawler(gadgets=[gadget], starPowers=[{"id": 23000076, "name": "SHELL SHOCK"}])
    history = history_of(player(brawler()), player(later), player(later))

    shelly = history["brawlers"][str(SHELLY)]
    assert shelly["gadgets"] == {"23000255": 1}
    assert shelly["star_powers"] == {"23000076": 1}
    assert "hypercharges" not in shelly


def test_gear_levels_are_change_points():
    def gear(level):
        return brawler(gears=[{"id": 62000002, "name": "DAMAGE", "level": level}])

    history = history_of(player(gear(1)), player(gear(1)), player(gear(2)))

    assert history["brawlers"][str(SHELLY)]["gears"] == {"62000002": [0, 1, 2, 2]}


def test_buffies_are_acquired_when_true():
    def buffies(gadget, star_power):
        return brawler(buffies={"gadget": gadget, "starPower": star_power, "hyperCharge": False})

    history = history_of(player(buffies(False, False)), player(buffies(True, False)))

    assert history["brawlers"][str(SHELLY)]["buffies"] == {"gadget": 1}


def test_skins_seen_are_acquired():
    skin = {"id": 29000722, "name": "NEW FIELD"}
    history = history_of(player(brawler()), player(brawler(skin=skin)), player(brawler()))

    assert history["brawlers"][str(SHELLY)]["skins"] == {"29000722": 1}


def test_brawler_without_item_lists():
    glowbert = brawler()
    for key in ("gadgets", "starPowers", "hyperCharges", "gears"):
        del glowbert[key]

    shelly = history_of(player(glowbert))["brawlers"][str(SHELLY)]
    assert set(shelly) == {
        "unlocked",
        "trophies",
        "highest_trophies",
        "power",
        "rank",
        "prestige_level",
    }


def test_fields_v1_did_not_collect_start_when_they_appear():
    v1 = brawler()
    v2 = brawler(currentWinStreak=3)
    history = history_of(player(v1), player(v2))

    assert history["brawlers"][str(SHELLY)]["current_win_streak"] == [1, 3]


def test_account_values():
    raw = player(
        nameColor="0xffffce89",
        icon={"id": 28000230},
        club={"tag": "#C", "name": "club"},
        isQualifiedFromChampionshipChallenge=False,
        bestRoboRumbleTime=5,
        bestTimeAsBigBrawler=0,
        trophies=1000,
    )

    assert account_values(raw) == {
        "name": "a",
        "name_color": "0xffffce89",
        "icon": 28000230,
        "club": {"tag": "#C", "name": "club"},
        "is_qualified_from_championship_challenge": False,
        "best_robo_rumble_time": 5,
        "best_time_as_big_brawler": 0,
    }


def test_leaving_a_club_is_a_change_to_null():
    club = {"tag": "#C", "name": "club"}
    history = history_of(player(club=club), player(club=club), player(club={}))

    assert history["account"]["club"] == [0, club, 2, None]
    assert history["account"]["name"] == [0, "a"]


def test_v1_snapshot_without_club_adds_no_club():
    history = history_of(player(), player(club={}))

    assert history["account"]["club"] == [1, None]


def test_player_file_sorts_ids():
    items = [{"id": 23000300, "name": "B"}, {"id": 23000100, "name": "A"}]
    history = history_of(player(brawler(COLT), brawler(SHELLY, gadgets=items)))

    assert list(history["brawlers"]) == [str(SHELLY), str(COLT)]
    assert list(history["brawlers"][str(SHELLY)]["gadgets"]) == ["23000100", "23000300"]


def test_snapshot_is_not_changed():
    raw = player(brawler(gears=[{"id": 62000002, "name": "DAMAGE", "level": 1}]))
    before = copy.deepcopy(raw)
    history_of(raw)

    assert raw == before
