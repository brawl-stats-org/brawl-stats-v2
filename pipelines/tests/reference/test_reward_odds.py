"""reward_odds against the odds Supercell publishes and the dump's own totals."""

import pytest

from reference.derive.reward_odds import build


@pytest.fixture(scope="module")
def built(dump) -> dict:
    return build(dump)


@pytest.fixture(scope="module")
def containers(built) -> dict:
    return {container["name"]: container for container in built["reward_containers"]}


def test_starr_drop_rarity_matches_published_odds(built):
    (pool,) = [
        pool
        for pool in built["reward_rolls"]
        if pool["draw"] == "winGames" and "group" not in pool
    ]
    odds = {container["name"]: container["tickets"] for container in pool["containers"]}
    assert odds == {
        "RareStar": 50,
        "SuperRareStar": 28,
        "EpicStar": 15,
        "MythicStar": 5,
        "LegendaryStar": 2,
    }
    assert pool["totalTickets"] == 100


def test_rare_starr_drop_rewards(containers):
    rare = containers["RareStar"]
    assert rare["totalTickets"] == 215
    coins = next(reward for reward in rare["rewards"] if reward["name"] == "Coins S")
    assert coins["tickets"] == 90
    assert coins["amount"] == {"min": 50, "max": 50}


def test_totals_are_sums(built):
    for container in built["reward_containers"]:
        assert container["totalTickets"] == sum(r["tickets"] for r in container["rewards"])
    for pool in built["reward_rolls"]:
        assert pool["totalTickets"] == sum(c["tickets"] for c in pool["containers"])


def test_no_unset_value_is_emitted(built):
    for container in built["reward_containers"]:
        assert container["draws"] >= 1
        for reward in container["rewards"]:
            assert reward["tickets"] > 0
            assert all(value not in (None, 0) for value in reward.values() if value is not False)


def test_brawler_box_gives_its_own_brawler(dump, containers):
    (brawler,) = [r for r in containers["DancerBrawlerBox"]["rewards"] if "brawlerId" in r]
    assert brawler["brawlerId"] == dump.table("characters")["Dancer"]["id"]
    assert brawler["fallback"] == {"type": "Credits", "amount": 1000}


def test_multi_draw_containers(containers):
    assert containers["MegaBox"]["draws"] == 10
    assert sum(rate["tickets"] for rate in containers["NanoDrop"]["drawCountTickets"]) == 150
    assert containers["SeasonBoxLevel2"]["premiumDraws"] == 1
    assert containers["RareSplittingStar"]["splitTickets"] == [70, 20, 8, 2]


def test_container_without_tickets_is_skipped(containers):
    assert "ClubPiggyBank" not in containers
