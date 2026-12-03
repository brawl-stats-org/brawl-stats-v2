"""reference data for the odds of rewards in loot containers

We can differentiate random rewards from specific brawler boxes,
used in early access events (like for pretty much every recently
released brawler, thunderfrogs being the latest)

Two draws: a rarity roll picks a container (Starr Drops, splitting stars, collab and
present drops only), then each draw of the container picks a reward by tickets.
"""

from brawlify.core.dump import Dump

REWARD_TABLES = ["random_rewards", "brawler_box_rewards"]

ROLL_COLUMNS = {
    "TicketsInWinGamesDraw": "winGames",
    "TicketsInCollabDraw": "collab",
    "TicketsInPresentDraw": "present",
}


def reward_entry(dump: Dump, row: dict, tickets: int) -> dict:
    entry = {
        "id": row["id"],
        "name":  row["Name"],
        "type": row["TypeName"],
        "tickets": tickets,
        "amount": { "min": row["AmountMin"], "max": row["AmountMax"] },
        "premium": row["InPremiumDraw"],
    }
    if row.get("TypeValue"):
        entry["rarity"] = row["TypeValue"]
    if row["FallbackTypeName"]:
        entry["fallback"] = {"type": row["FallbackTypeName"], "amount": row["FallbackAmount"]}
    if row["TypePriceMax"]:
        entry["priceBand"] = {"min": row["TypePriceMin"], "max": row["TypePriceMax"]}
    if row["NoEventFallbackTypeName"]:
        entry["noEventFallback"] = {
            "type": row["NoEventFallbackTypeName"],
            "amount": row["NoEventFallbackAmount"],
        }
    if row.get("SpecificBrawler"):
        entry["brawlerId"] = dump.table("characters")[row["SpecificBrawler"]]["id"]
    return entry


def rewards(dump: Dump, container: str) -> list[dict]:
    column = f"TicketsIn{container}"
    found = []
    for table in REWARD_TABLES:
        for row in dump.table(table).values():
            tickets = row.get(column, 0)
            if tickets > 0:
                found.append(reward_entry(dump, row, tickets))
    return found


def container_entry(dump: Dump, row: dict, container_rewards: list[dict]) -> dict:
    """One container: how many draws it makes and the rewards each draw picks from."""
    entry = {"id": row["id"], "name": row["Name"]}
    for key, column in [
        ("tid", "TID"),
        ("group", "GroupType"),
        ("collabId", "CollabId"),
        ("rarity", "Rarity"),
    ]:
        if row[column]:
            entry[key] = row[column]
    entry["draws"] = row["MultiDropCount"] or 1
    if row["PremiumDrawCountForMultiDrops"]:
        entry["premiumDraws"] = row["PremiumDrawCountForMultiDrops"]
    if row["DropCountRates"]:
        rates = dump.table("drop_rates")[row["DropCountRates"]]
        entry["drawCountTickets"] = [
            {"count": count, "tickets": tickets}
            for count, tickets in zip(rates["Keys"], rates["TicketsForKeys"], strict=True)
        ]
    splits = [row[f"SplitCount{count}Tickets"] for count in range(4)]
    if any(splits):
        entry["splitTickets"] = splits
    entry["totalTickets"] = sum(reward["tickets"] for reward in container_rewards)
    entry["rewards"] = container_rewards
    return entry


def rarity_rolls(dump: Dump) -> list[dict]:
    """The pools a container is drawn from, before its own rewards.

    One roll column holds several pools (Starr Drops and splitting stars share
    `TicketsInWinGamesDraw`), so a pool is a column plus `GroupType` plus `CollabId`.
    """
    pools: dict[tuple, dict] = {}
    for row in dump.table("random_reward_containers").values():
        for column, draw in ROLL_COLUMNS.items():
            if not row[column]:
                continue
            key = (draw, row["GroupType"], row["CollabId"])
            if key not in pools:
                pools[key] = {"draw": draw}
                if row["GroupType"]:
                    pools[key]["group"] = row["GroupType"]
                if row["CollabId"]:
                    pools[key]["collabId"] = row["CollabId"]
                pools[key]["containers"] = []
            pools[key]["containers"].append(
                {"id": row["id"], "name": row["Name"], "tickets": row[column]}
            )
    for pool in pools.values():
        pool["totalTickets"] = sum(container["tickets"] for container in pool["containers"])
    return list(pools.values())


def build(dump: Dump) -> dict[str, list]:
    containers = []
    for row in dump.table("random_reward_containers").values():
        container_rewards = rewards(dump, row["Name"])
        if container_rewards:
            containers.append(container_entry(dump, row, container_rewards))
    return {"reward_containers": containers, "reward_rolls": rarity_rolls(dump)}
