"""The snapshot stage of `player derive`: raw snapshot files in, player files, accounts and
names out."""

import gzip
import json

import pytest

from player import derive, paths
from player.names import NameRegistry

SHELLY = {
    "id": 16000000,
    "name": "SHELLY",
    "power": 9,
    "trophies": 500,
    "highestTrophies": 600,
    "rank": 20,
    "prestigeLevel": 0,
    "gadgets": [{"id": 23000255, "name": "FAST FORWARD"}],
    "starPowers": [],
    "hyperCharges": [],
    "gears": [{"id": 62000002, "name": "DAMAGE", "level": 1}],
    "skin": {"id": 29000722, "name": "NEW FIELD"},
}


def player(tag, trophies=1000, **extra):
    return {
        "tag": tag,
        "name": tag.lower(),
        "trophies": trophies,
        "highestTrophies": 1200,
        "3vs3Victories": 30,
        "soloVictories": 10,
        "duoVictories": 20,
        "expLevel": 100,
        "brawlers": [SHELLY],
        **extra,
    }


@pytest.fixture
def raw_dir(tmp_path, monkeypatch):
    directory = tmp_path / "snapshots"
    directory.mkdir()
    monkeypatch.setattr(paths, "RAW_SNAPSHOTS", directory)
    return directory


def write_raw(directory, day, timestamp, players):
    with gzip.open(directory / f"{day}.json.gz", "wt", encoding="utf-8") as f:
        json.dump({"timestamp": timestamp, "players": players}, f)


def read(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def test_players_accounts_and_tracked_tags(raw_dir, tmp_path):
    write_raw(raw_dir, "2026-11-01", "2026-11-01T21:00:00+00:00", [player("#A")])
    write_raw(
        raw_dir,
        "2026-11-02",
        "2026-11-02T21:00:00+00:00",
        [player("#A", trophies=1010), player("#B")],
    )
    registry = NameRegistry()

    tracked = derive.gen_snapshot_artifacts(tmp_path, registry)

    assert tracked == {"#A", "#B"}
    assert sorted(p.name for p in (tmp_path / "players").iterdir()) == ["A.json.gz", "B.json.gz"]
    a = read(tmp_path / "players" / "A.json.gz")
    assert a["tag"] == "#A"
    assert a["times"] == [1793566800, 1793653200]  # 2026-11-01 and 11-02 at 21:00 UTC
    assert a["brawlers"]["16000000"]["gadgets"] == {"23000255": 0}
    b = read(tmp_path / "players" / "B.json.gz")
    assert b["times"] == [1793653200]
    assert b["brawlers"]["16000000"]["unlocked"] == 0

    accounts = read(tmp_path / "accounts.json.gz")
    assert accounts["lists"]["player"] == ["#A", "#B"]
    assert accounts["accounts"]["trophies"] == [1000, 1010, 1000]
    assert accounts["accounts"]["time"] == [1793566800, 1793653200, 1793653200]

    names = registry.to_dict()
    assert names["gadget"]["23000255"]["names"] == ["FAST FORWARD"]
    assert names["gear"]["62000002"]["names"] == ["DAMAGE"]
    assert names["skin"]["29000722"]["names"] == ["NEW FIELD"]
    assert names["brawler"]["16000000"]["first_seen"] == 1793566800


def test_a_player_twice_in_one_file_counts_once(raw_dir, tmp_path):
    write_raw(
        raw_dir,
        "2026-11-01",
        "2026-11-01T21:00:00+00:00",
        [player("#A", trophies=1000), player("#A", trophies=9999), player("#B", trophies=500)],
    )

    derive.gen_snapshot_artifacts(tmp_path, NameRegistry())

    assert read(tmp_path / "accounts.json.gz")["accounts"]["trophies"] == [1000, 500]
    assert read(tmp_path / "players" / "A.json.gz")["times"] == [1793566800]
    assert read(tmp_path / "players" / "B.json.gz")["times"] == [1793566800]


def test_no_raw_snapshots_skips_the_stage(raw_dir, tmp_path, capsys):
    assert derive.gen_snapshot_artifacts(tmp_path, NameRegistry()) == set()

    assert not (tmp_path / "accounts.json.gz").exists()
    assert not (tmp_path / "players").exists()
    assert "Snapshots skipped" in capsys.readouterr().out


def test_column_mismatch_raises(raw_dir, tmp_path, monkeypatch):
    write_raw(raw_dir, "2026-11-01", "2026-11-01T21:00:00+00:00", [player("#A")])
    monkeypatch.setattr(derive, "lengths_match", lambda tables: False)

    with pytest.raises(RuntimeError, match="column length mismatch in accounts.json.gz"):
        derive.gen_snapshot_artifacts(tmp_path, NameRegistry())
