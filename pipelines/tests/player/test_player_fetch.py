"""The collection logic of `player fetch`, without the API or files."""

from datetime import datetime, timezone

from player.fetch import merge_items, recent_items, snapshot_file

CUTOFF = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)


def battle(time: str, **extra) -> dict:
    return {"battleTime": time, **extra}


def test_recent_items_keeps_battles_from_the_cutoff_on():
    items = [
        battle("20261210T115959.000Z"),
        battle("20261210T120000.000Z"),
        battle("20261211T080000.000Z"),
    ]

    assert recent_items(items, CUTOFF) == items[1:]


def test_recent_items_keeps_a_battle_whose_time_cannot_be_read():
    unreadable = [battle("not a time"), {"battle": {}}, battle(None)]  # type: ignore[arg-type]

    assert recent_items(unreadable, CUTOFF) == unreadable


def test_recent_items_of_nothing():
    assert recent_items([], CUTOFF) == []


def test_merge_items_adds_new_battles_after_the_old_ones():
    old = [battle("T1"), battle("T2")]
    new = [battle("T3")]

    assert merge_items(old, new) == [battle("T1"), battle("T2"), battle("T3")]


def test_merge_items_replaces_a_battle_fetched_again_in_place():
    old = [battle("T1", stats=None), battle("T2")]
    new = [battle("T1", stats={"kills": 3})]

    assert merge_items(old, new) == [battle("T1", stats={"kills": 3}), battle("T2")]


def test_merge_items_with_nothing_new_keeps_the_old_ones():
    old = [battle("T1")]

    assert merge_items(old, []) == old
    assert merge_items([], old) == old


def test_snapshot_file():
    now = datetime(2026, 12, 10, 21, 0, 1, 250000, tzinfo=timezone.utc)
    players = [{"tag": "#A"}]

    assert snapshot_file(now, players) == {
        "timestamp": "2026-12-10T21:00:01.250000Z",
        "players": players,
    }
