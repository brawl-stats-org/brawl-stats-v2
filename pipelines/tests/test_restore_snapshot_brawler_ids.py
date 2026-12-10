import pytest
from restore_snapshot_brawler_ids import (
    add_name_ids,
    battle_brawlers,
    only_ids_added,
    snapshot_brawlers,
    with_ids,
)

SHELLY = {"id": 16000000, "name": "SHELLY"}


def v1_brawler(name, **extra):
    return {"name": name, "power": 11, "trophies": 1000, **extra}


def snapshot(*brawlers, tag="#A"):
    return {
        "timestamp": "2026-04-01T21:00:00+00:00",
        "players": [{"tag": tag, "brawlers": list(brawlers)}],
    }


def test_name_ids_from_snapshots_and_every_kind_of_battle_brawler():
    battlelogs = {
        "#A": {
            "items": [
                {"battle": {"teams": [[{"brawler": {"id": 16000101, "name": "GLOWBERT"}}]]}},
                {"battle": {"players": [{"brawlers": [{"id": 16000001, "name": "COLT"}]}]}},
                {
                    "battle": {
                        "teams": [
                            [{"brawler": SHELLY, "bannedBrawler": {"id": 16000002, "name": "BULL"}}]
                        ]
                    }
                },
            ]
        }
    }
    ids: dict[str, int] = {}
    add_name_ids(ids, snapshot_brawlers(snapshot(SHELLY | {"power": 11}, v1_brawler("JESSIE"))))
    add_name_ids(ids, battle_brawlers(battlelogs))

    assert ids == {"SHELLY": 16000000, "GLOWBERT": 16000101, "COLT": 16000001, "BULL": 16000002}


def test_a_name_with_two_ids_raises():
    with pytest.raises(ValueError, match="SHELLY is both 16000000 and 16000999"):
        add_name_ids({"SHELLY": 16000000}, [{"id": 16000999, "name": "SHELLY"}])


def test_with_ids_adds_the_id_first_and_keeps_the_rest():
    original = snapshot(v1_brawler("SHELLY", gadgets=[]), SHELLY | {"power": 9})
    restored, added = with_ids(original, {"SHELLY": 16000000})

    assert added == 1
    assert restored["players"][0]["brawlers"] == [
        {"id": 16000000, "name": "SHELLY", "power": 11, "trophies": 1000, "gadgets": []},
        SHELLY | {"power": 9},
    ]
    assert list(restored["players"][0]["brawlers"][0])[0] == "id"
    assert "id" not in original["players"][0]["brawlers"][0]


def test_with_ids_on_an_unknown_name_raises():
    with pytest.raises(ValueError, match="#A: no id known for NEWBIE"):
        with_ids(snapshot(v1_brawler("NEWBIE")), {"SHELLY": 16000000})


def test_nothing_to_add():
    assert with_ids(snapshot(SHELLY), {})[1] == 0


def test_only_ids_added():
    original = snapshot(v1_brawler("SHELLY"))
    restored, _ = with_ids(original, {"SHELLY": 16000000})

    assert only_ids_added(original, restored)


def test_other_changes_are_caught():
    original = snapshot(v1_brawler("SHELLY"))
    restored, _ = with_ids(original, {"SHELLY": 16000000})
    restored["players"][0]["brawlers"][0]["power"] = 10

    assert not only_ids_added(original, restored)


def test_an_id_changed_on_a_brawler_that_had_one_is_caught():
    original = snapshot(SHELLY)
    restored = snapshot(SHELLY | {"id": 16000001})

    assert not only_ids_added(original, restored)


def test_a_missing_player_is_caught():
    original = snapshot(v1_brawler("SHELLY"))
    restored = {"timestamp": original["timestamp"], "players": []}

    assert not only_ids_added(original, restored)
