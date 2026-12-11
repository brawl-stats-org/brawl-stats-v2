"""The collection logic of `player fetch`, without the API or files."""

from datetime import datetime, timezone

from player.fetch import (
    club_members,
    describe,
    failure_report,
    merge_battlelogs,
    merge_items,
    recent_items,
    snapshot_file,
)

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


# --- More pure logic ---


def test_merge_battlelogs_merges_fetched_players_and_keeps_the_others():
    existing = {"#A": {"items": [battle("20261210T130000.000Z")]}, "#B": {"items": [battle("X")]}}
    fetched = {
        "#A": {"items": [battle("20261210T140000.000Z"), battle("20261209T000000.000Z")]},
        "#C": {"items": [battle("20261210T150000.000Z")]},
    }

    assert merge_battlelogs(existing, fetched, CUTOFF) == {
        "#A": {"items": [battle("20261210T130000.000Z"), battle("20261210T140000.000Z")]},
        "#B": {"items": [battle("X")]},
        "#C": {"items": [battle("20261210T150000.000Z")]},
    }
    assert existing["#A"]["items"] == [battle("20261210T130000.000Z")]  # not changed in place


def test_club_members():
    club = {"members": [{"tag": "#A", "name": "a"}, {"name": "no tag"}, {"tag": "#B"}]}

    assert club_members(club) == {"#A": "a", "#B": ""}
    assert club_members({}) == {}


def test_describe_adds_a_name_when_known():
    assert describe(["#A", "#B"], {"#A": "Joël", "#B": ""}) == "#A (Joël), #B"


def test_failure_report():
    report = failure_report(
        {"battlelogs": ["#A"], "snapshots": []},
        {"battlelogs": 3, "snapshots": 3},
        ["#C"],
        {"#A": "a"},
    )

    assert report == (
        "Battlelogs: 1/3 players failed: #A (a)\nClubs failed (members not collected): #C"
    )


def test_no_failure_no_report():
    assert failure_report({"battlelogs": []}, {"battlelogs": 3}, [], {}) is None
