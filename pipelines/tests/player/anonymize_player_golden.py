"""Builds the golden test's input (#29): slices of the real raw data, anonymized.

Run by hand when the slices change, from the repository root, with the real raw data in
`data/raw/` (`sync_from_r2.py`):

    uv run python pipelines/tests/player/anonymize_player_golden.py

It writes `golden/raw/{battlelogs,snapshots}/{day}.json.gz` for the `DAYS` below, keeping
only the battlelogs and profiles of the `PLAYERS`. Then regenerate the expected artifacts
(`regenerate_player_golden.py`).

What is replaced: every tag (battlelog owners, every participant, star players, clubs) and
every name (players, clubs). What stays: ids, trophies, stats, times, maps, modes, brawler
names. A fake value depends only on the position where its real value first appears, in
reading order (days, then snapshots, then battlelogs by owner, then battles), never on the
real value: the same slices always give the same fixtures, and knowing how they are built
says nothing of who is behind them. The script fails if any real tag or name is left.
"""

import gzip
import json
import random
import sys
from pathlib import Path

from common import paths as common_paths
from common.gzip_helpers import compress_deterministic

PLAYERS = {"#98QG0VCJ2", "#LLJGJQVY", "#YR8L09PRC", "#2L0U0PGRL", "#PPYVYGRGV"}
"""Four players who play together (copies of the same battle), and one tracked from
2026-09-06 on (a player who appears partway through)."""

DAYS = [
    "2026-04-21",  # GLOWBERT, v1 snapshots (brawler ids restored in #148)
    "2026-04-22",  # GLOWBERT renamed GLOWY
    "2026-04-23",  # draws, PvE
    "2026-08-01",  # duels, the only battle with a single team
    "2026-09-24",  # megaBoss20P, tracked players disagreeing on the result
    "2026-09-25",
    "2026-10-31",  # a month boundary inside the 48-hour window
    "2026-11-01",
    "2026-11-02",
    "2026-11-10",  # end-of-game stats becoming public: copies without them...
    "2026-11-11",  # ...next to copies with them
    "2026-12-02",  # stats and bans
    "2026-12-03",  # duels
]

GOLDEN_RAW = Path(__file__).parent / "golden" / "raw"
TAG_CHARACTERS = "0289PYLQGRJCUV"
SEED = 29


class Anonymizer:
    """Fake tags and names, given by order of first appearance."""

    def __init__(self):
        self.random = random.Random(SEED)
        self.tags: dict[str, str] = {}
        self.names: dict[str, str] = {}
        self.clubs: dict[str, str] = {}

    def tag(self, real: str) -> str:
        if real not in self.tags:
            while True:
                fake = "#" + "".join(self.random.choices(TAG_CHARACTERS, k=len(real) - 1))
                if fake not in self.tags.values() and fake not in self.tags:
                    break
            self.tags[real] = fake
        return self.tags[real]

    def name(self, real: str) -> str:
        return self.names.setdefault(real, f"Player {len(self.names) + 1}")

    def club_name(self, real: str) -> str:
        return self.clubs.setdefault(real, f"Club {len(self.clubs) + 1}")

    def player(self, player: dict) -> dict:
        """A player of a battle or a profile, with a fake tag and name."""
        player = dict(player)
        if "tag" in player:
            player["tag"] = self.tag(player["tag"])
        if "name" in player:
            player["name"] = self.name(player["name"])
        if player.get("club"):
            club = dict(player["club"])
            if "tag" in club:
                club["tag"] = self.tag(club["tag"])
            if "name" in club:
                club["name"] = self.club_name(club["name"])
            player["club"] = club
        return player

    def battle(self, item: dict) -> dict:
        item = json.loads(json.dumps(item))
        battle = item["battle"]
        if "teams" in battle:
            battle["teams"] = [[self.player(p) for p in team] for team in battle["teams"]]
        if "players" in battle:
            battle["players"] = [self.player(p) for p in battle["players"]]
        if battle.get("starPlayer"):
            battle["starPlayer"] = self.player(battle["starPlayer"])
        return item

    def battlelogs(self, data: dict) -> dict:
        kept = {tag: data[tag] for tag in sorted(data) if tag in PLAYERS}
        return {
            self.tag(owner): {"items": [self.battle(item) for item in log.get("items", [])]}
            for owner, log in kept.items()
        }

    def snapshots(self, data: dict) -> dict:
        players = [p for p in data["players"] if p["tag"] in PLAYERS]
        return {"timestamp": data["timestamp"], "players": [self.player(p) for p in players]}


def real_values(value, found: dict[str, set[str]]) -> None:
    """Every tag and name of a raw file, to check none is left after anonymizing."""
    if isinstance(value, dict):
        for key, item in value.items():
            if key == "tag" and isinstance(item, str):
                found["tags"].add(item)
            elif key == "name" and isinstance(item, str) and ("tag" in value):
                found["names"].add(item)
            elif key.startswith("#"):
                found["tags"].add(key)
            real_values(item, found)
    elif isinstance(value, list):
        for item in value:
            real_values(item, found)


def check_nothing_real_is_left(text: str, written: list, real: dict[str, set[str]]) -> None:
    """Fails if a real tag appears anywhere in the text as a whole value (a field or a key),
    or a real name as the name of a player or club (an object with a tag) in the data.

    Whole values, not substrings: some real tags are 3 characters long (old accounts), and
    a fake tag can start with the same 3. Names only on players and clubs: some players are
    named after a brawler (CROW), a name every brawler object of that brawler still has.
    """
    left = [tag for tag in real["tags"] if json.dumps(tag) in text]
    found: dict[str, set[str]] = {"tags": set(), "names": set()}
    real_values(written, found)
    left += sorted(found["names"] & real["names"])
    if left:
        raise SystemExit(f"Real values left in the fixtures: {len(left)}, e.g. {left[:3]}")


def read(path: Path):
    return json.loads(gzip.decompress(path.read_bytes()))


def write(path: Path, data) -> str:
    text = json.dumps(data, separators=(",", ":"), ensure_ascii=False)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(compress_deterministic(text.encode("utf-8")))
    return text


def main() -> int:
    anonymizer = Anonymizer()
    real: dict[str, set[str]] = {"tags": set(), "names": set()}
    written: list[str] = []
    data_written: list = []
    for day in DAYS:
        for kind, anonymize in (
            ("snapshots", anonymizer.snapshots),
            ("battlelogs", anonymizer.battlelogs),
        ):
            source = common_paths.RAW / kind / f"{day}.json.gz"
            if not source.exists():
                raise SystemExit(f"Missing {source}: sync the raw data first (sync_from_r2.py)")
            data = read(source)
            kept = (
                {tag: data[tag] for tag in data if tag in PLAYERS}
                if kind == "battlelogs"
                else {"players": [p for p in data["players"] if p["tag"] in PLAYERS]}
            )
            real_values(kept, real)
            anonymized = anonymize(data)
            data_written.append(anonymized)
            written.append(write(GOLDEN_RAW / kind / f"{day}.json.gz", anonymized))
    check_nothing_real_is_left("\n".join(written), data_written, real)
    print(
        f"{len(DAYS)} days, {len(anonymizer.tags)} tags and {len(anonymizer.names)} names "
        f"replaced, none left. Written to {GOLDEN_RAW}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
