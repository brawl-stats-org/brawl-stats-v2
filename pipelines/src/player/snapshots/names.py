"""What a snapshot adds to the names table (`player.names`)."""

from ..names import NameRegistry

ITEMS = {
    "gadgets": "gadget",
    "starPowers": "star_power",
    "hyperCharges": "hypercharge",
    "gears": "gear",
}


def register_names(player: dict, time: int, registry: NameRegistry) -> None:
    """Every brawler, item, gear and skin of a player's snapshot, seen at `time`. Icons have
    no name in the API, so they are not in the table."""
    for brawler in player["brawlers"]:
        registry.add("brawler", brawler["id"], brawler["name"], time)
        for raw, kind in ITEMS.items():
            for item in brawler.get(raw) or []:
                registry.add(kind, item["id"], item["name"], time)
        skin = brawler.get("skin")
        if skin:
            registry.add("skin", skin["id"], skin["name"], time)
