"""What a battle adds to the names table (`player.names`)."""

from ..names import NameRegistry


def register_names(battle: dict, registry: NameRegistry) -> None:
    """Every id of a merged battle with its name, seen at the battle's time.

    Besides names, two per-mode facts the battle values need are recorded by mode id,
    since Supercell reuses mode ids: `mode_family`, the rules family (`brawlArena` is a
    `siege`), and `mode_stat`, what `stats.mode_stat` counts (`goals`, `gemsHeld`, ...).
    """
    time, mode = battle["time"], battle["mode"]
    registry.add("mode", mode, battle["mode_name"], time)
    registry.add("mode_family", mode, battle["mode_family"], time)
    registry.add("map", battle["map"], battle["map_name"], time)
    if battle["level"] is not None:
        registry.add("level", battle["level"], battle["level_name"], time)
    for team in battle["teams"]:
        for player in team:
            for brawler in [player["brawler"], *(player["brawlers"] or []), player["ban"]]:
                if brawler is not None:
                    registry.add("brawler", brawler["id"], brawler.get("name"), time)
            mode_stat = (player["stats"] or {}).get("modeStat")
            if mode_stat is not None:
                registry.add("mode_stat", mode, mode_stat["type"], time)
