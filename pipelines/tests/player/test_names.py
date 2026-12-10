import json

from player.names import NameRegistry

SHELLY = 16000000
GLOWY = 16000101


def test_one_name():
    registry = NameRegistry()
    registry.add("brawler", SHELLY, "SHELLY", 100)

    assert registry.to_dict() == {"brawler": {"16000000": {"names": ["SHELLY"], "first_seen": 100}}}


def test_seen_again_keeps_the_first_time():
    registry = NameRegistry()
    registry.add("brawler", SHELLY, "SHELLY", 100)
    registry.add("brawler", SHELLY, "SHELLY", 200)

    assert registry.to_dict()["brawler"]["16000000"] == {"names": ["SHELLY"], "first_seen": 100}


def test_seen_earlier_moves_the_first_time_back():
    registry = NameRegistry()
    registry.add("brawler", SHELLY, "SHELLY", 200)
    registry.add("brawler", SHELLY, "SHELLY", 100)

    assert registry.to_dict()["brawler"]["16000000"]["first_seen"] == 100


def test_rename_lists_names_in_the_order_they_appeared():
    registry = NameRegistry()
    registry.add("brawler", GLOWY, "GLOWY", 300)
    registry.add("brawler", GLOWY, "GLOWBERT", 100)
    registry.add("brawler", GLOWY, "GLOWY", 200)

    assert registry.to_dict()["brawler"]["16000101"] == {
        "names": ["GLOWBERT", "GLOWY"],
        "first_seen": 100,
    }


def test_names_are_in_time_order_not_alphabetical():
    registry = NameRegistry()
    registry.add("brawler", GLOWY, "ZED", 100)
    registry.add("brawler", GLOWY, "ALPHA", 200)

    assert registry.to_dict()["brawler"]["16000101"]["names"] == ["ZED", "ALPHA"]


def test_names_first_seen_at_the_same_time_are_sorted_by_name():
    registry = NameRegistry()
    registry.add("map", 15000001, "Sunny Soccer", 100)
    registry.add("map", 15000001, "Backyard Bowl", 100)

    assert registry.to_dict()["map"]["15000001"]["names"] == ["Backyard Bowl", "Sunny Soccer"]


def test_none_name_is_ignored():
    registry = NameRegistry()
    registry.add("map", 15000001, None, 100)
    registry.add("brawler", SHELLY, "SHELLY", 200)
    registry.add("brawler", SHELLY, None, 50)

    assert registry.to_dict() == {"brawler": {"16000000": {"names": ["SHELLY"], "first_seen": 200}}}


def test_same_id_in_two_kinds_is_two_entries():
    registry = NameRegistry()
    registry.add("brawler", 5, "SHELLY", 100)
    registry.add("mode", 5, "brawlBall", 200)

    assert registry.to_dict() == {
        "brawler": {"5": {"names": ["SHELLY"], "first_seen": 100}},
        "mode": {"5": {"names": ["brawlBall"], "first_seen": 200}},
    }


def test_json_is_the_same_whatever_the_add_order():
    calls = [
        ("mode", 5, "brawlBall", 100),
        ("brawler", GLOWY, "GLOWBERT", 100),
        ("brawler", SHELLY, "SHELLY", 300),
        ("brawler", GLOWY, "GLOWY", 200),
    ]
    forward, backward = NameRegistry(), NameRegistry()
    for call in calls:
        forward.add(*call)
    for call in reversed(calls):
        backward.add(*call)

    assert forward.to_json() == backward.to_json()


def test_json_sorts_kinds_and_ids_as_numbers():
    registry = NameRegistry()
    registry.add("mode", 10, "gemGrab", 100)
    registry.add("mode", 9, "bounty", 100)
    registry.add("brawler", SHELLY, "SHELLY", 100)

    data = json.loads(registry.to_json())
    assert list(data) == ["brawler", "mode"]
    assert list(data["mode"]) == ["9", "10"]


def test_json_is_compact_and_keeps_non_ascii():
    registry = NameRegistry()
    registry.add("map", 15000001, "Café Clash", 100)

    text = registry.to_json()
    assert text == '{"map":{"15000001":{"names":["Café Clash"],"first_seen":100}}}'


def test_empty_registry():
    assert NameRegistry().to_json() == "{}"
