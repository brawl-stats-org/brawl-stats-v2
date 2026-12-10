"""One-off (#148): restore the brawler ids of the raw snapshots collected by v1.

v1 dropped `id` from every brawler of the snapshots of 2026-03-14 to 2026-05-08. Every other
raw file has it: later snapshots, and battles since March. A brawler's id never changes and
each name belongs to one id, so the ids are found by name in the raw data itself. A rename
keeps the id: GLOWBERT (GLOWY since 2026-04-22) is only in battles under its old name.

Three steps, each its own run, from the repository root:

    uv run pipelines/scripts/restore_snapshot_brawler_ids.py            # what would change
    uv run pipelines/scripts/restore_snapshot_brawler_ids.py --execute  # rewrite local files
    uv run pipelines/scripts/restore_snapshot_brawler_ids.py --upload   # back up R2, upload

A file is rewritten only if the result differs from the original by the added ids alone.
`--upload` checks the same against R2's copy, saves it under `BACKUP_PREFIX`, uploads the
local file and reads it back.
"""

import argparse
import copy
import json
import sys
import tempfile
from pathlib import Path

from common import paths as common_paths
from common import storage
from common.gzip_helpers import read_gzip_json, write_gzip_json

RAW_SNAPSHOTS = common_paths.RAW / "snapshots"
RAW_BATTLELOGS = common_paths.RAW / "battlelogs"
BACKUP_PREFIX = "backup/148-v1-snapshots/"


def read(path: Path) -> dict:
    """A raw file's JSON object. Raises if the file is missing or not an object."""
    data = read_gzip_json(path)
    if not isinstance(data, dict):
        raise ValueError(f"{path}: not a raw file (expected a JSON object)")
    return data


def battle_brawlers(battlelogs: dict):
    """Every brawler of a raw battlelog file: played, played in duels, banned."""
    for log in battlelogs.values():
        for item in log.get("items", []):
            battle = item["battle"]
            teams = battle.get("teams") or [battle.get("players", [])]
            for team in teams:
                for player in team:
                    yield from [player.get("brawler"), *player.get("brawlers", [])]
                    yield player.get("bannedBrawler")


def snapshot_brawlers(snapshot: dict):
    for player in snapshot["players"]:
        yield from player["brawlers"]


def add_name_ids(ids: dict[str, int], brawlers) -> None:
    """Adds the name and id of every brawler that has an id. Raises if a name already
    belongs to another id: then a name alone would not say which brawler it is."""
    for brawler in brawlers:
        if brawler is None or "id" not in brawler:
            continue
        name, id = brawler["name"], brawler["id"]
        if ids.setdefault(name, id) != id:
            raise ValueError(f"{name} is both {ids[name]} and {id}")


def with_ids(snapshot: dict, ids: dict[str, int]) -> tuple[dict, int]:
    """A copy of the snapshot where every brawler has an id, and how many were added.
    The id goes first; brawlers that have one are left as they are."""
    result = copy.deepcopy(snapshot)
    added = 0
    for player in result["players"]:
        for i, brawler in enumerate(player["brawlers"]):
            if "id" in brawler:
                continue
            if brawler["name"] not in ids:
                raise ValueError(f"{player['tag']}: no id known for {brawler['name']}")
            player["brawlers"][i] = {"id": ids[brawler["name"]], **brawler}
            added += 1
    return result, added


def only_ids_added(original: dict, restored: dict) -> bool:
    """Whether `restored` is `original` with ids added to brawlers that had none."""
    stripped = copy.deepcopy(restored)
    for player, original_player in zip(stripped["players"], original["players"], strict=False):
        for brawler, original_brawler in zip(
            player["brawlers"], original_player["brawlers"], strict=False
        ):
            if "id" not in original_brawler:
                brawler.pop("id", None)
    return json.dumps(stripped) == json.dumps(original)


def name_ids_from_raw() -> dict[str, int]:
    ids: dict[str, int] = {}
    for path in sorted(RAW_SNAPSHOTS.glob("*.json.gz")):
        add_name_ids(ids, snapshot_brawlers(read(path)))
    for path in sorted(RAW_BATTLELOGS.glob("*.json.gz")):
        add_name_ids(ids, battle_brawlers(read(path)))
    return ids


def restore(execute: bool) -> int:
    ids = name_ids_from_raw()
    print(f"{len(ids)} brawler names with an id in the raw data")
    changed = 0
    for path in sorted(RAW_SNAPSHOTS.glob("*.json.gz")):
        original = read(path)
        restored, added = with_ids(original, ids)
        if not added:
            continue
        if not only_ids_added(original, restored):
            raise RuntimeError(f"{path.name}: the result differs by more than the ids")
        changed += 1
        if execute:
            write_gzip_json(path, restored)
        print(f"{'Restored' if execute else 'Would restore'} {added} ids in {path.name}")
    print(f"{changed} files {'rewritten' if execute else 'to rewrite'}")
    return changed


def upload() -> int:
    """Uploads the local snapshots whose R2 copy lacks ids, after backing that copy up."""
    uploaded = 0
    with tempfile.TemporaryDirectory() as tmp:
        for path in sorted(RAW_SNAPSHOTS.glob("*.json.gz")):
            key = common_paths.remote_key(path)
            remote = read(download(key, Path(tmp) / f"remote-{path.name}"))
            if not any("id" not in b for b in snapshot_brawlers(remote)):
                continue
            local = read(path)
            if not only_ids_added(remote, local):
                raise RuntimeError(f"{key}: local file is not R2's copy with ids added")

            backup_key = BACKUP_PREFIX + key
            storage.upload_file(Path(tmp) / f"remote-{path.name}", backup_key)
            storage.upload_file(path, key)
            check = download(key, Path(tmp) / f"check-{path.name}")
            if check.read_bytes() != path.read_bytes():
                raise RuntimeError(f"{key}: R2's copy differs from the local file after upload")
            uploaded += 1
            print(f"Uploaded {key} (original saved as {backup_key})")
    print(f"{uploaded} files uploaded")
    return uploaded


def download(key: str, path: Path) -> Path:
    if not storage.download_file(key, path):
        raise RuntimeError(f"{key}: not on R2")
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description="Restore the brawler ids of v1 raw snapshots")
    steps = parser.add_mutually_exclusive_group()
    steps.add_argument("--execute", action="store_true", help="rewrite the local files")
    steps.add_argument("--upload", action="store_true", help="back up R2's copies, upload")
    args = parser.parse_args()
    if args.upload:
        upload()
    else:
        restore(execute=args.execute)
    return 0


if __name__ == "__main__":
    sys.exit(main())
