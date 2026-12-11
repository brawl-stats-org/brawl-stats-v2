"""`player derive` as a whole: the three stages wired together, and what they report."""

import gzip
import json
import sys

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
}


def snapshot_player(tag, name):
    return {
        "tag": tag,
        "name": name,
        "trophies": 1000,
        "highestTrophies": 1200,
        "3vs3Victories": 30,
        "soloVictories": 10,
        "duoVictories": 20,
        "expLevel": 100,
        "brawlers": [SHELLY],
    }


def battle_player(tag, name):
    return {
        "tag": tag,
        "name": name,
        "brawler": {"id": 16000001, "name": "COLT", "power": 11, "trophies": 900},
    }


BATTLE = {
    "battleTime": "20261101T100000.000Z",
    "event": {"id": 15000001, "mode": "brawlBall", "modeId": 5, "map": "Sunny Soccer"},
    "battle": {
        "mode": "brawlBall",
        "type": "ranked",
        "result": "victory",
        "duration": 91,
        "trophyChange": 8,
        "starPlayer": None,
        "teams": [[battle_player("#A", "a")], [battle_player("#Z", "Zoé ✨")]],
    },
}


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt", encoding="utf-8") as f:
        json.dump(data, f)


@pytest.fixture
def raw(tmp_path, monkeypatch):
    """One day of raw data: #A tracked (in the snapshots), playing against #Z, who is not."""
    snapshots, battlelogs = tmp_path / "raw" / "snapshots", tmp_path / "raw" / "battlelogs"
    write(
        snapshots / "2026-11-01.json.gz",
        {"timestamp": "2026-11-01T21:00:00+00:00", "players": [snapshot_player("#A", "Joël")]},
    )
    write(battlelogs / "2026-11-01.json.gz", {"#A": {"items": [BATTLE]}})
    monkeypatch.setattr(paths, "RAW_SNAPSHOTS", snapshots)
    monkeypatch.setattr(paths, "RAW_BATTLELOGS", battlelogs)
    return tmp_path


def read(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def test_run_builds_every_artifact(raw):
    out = raw / "artifacts" / "nested"  # run creates the folder

    stats = derive.run(out_dir=out)

    assert sorted(p.name for p in out.iterdir()) == [
        "accounts.json.gz",
        "battles",
        "names.json.gz",
        "players",
    ]
    assert 0 <= float(stats["Duration"].removesuffix("s")) < 60
    if sys.platform == "linux":  # the profiler reads /proc
        assert 0 < float(stats["Peak RAM"].removesuffix(" MB")) < 2000


def test_tracked_players_go_from_the_snapshots_to_the_battles(raw):
    out = raw / "artifacts"
    derive.run(out_dir=out)

    month = read(out / "battles" / "2026-11.json.gz")
    assert month["lists"]["player"] == ["#A"]
    assert month["participants"]["player"] == [0, -1]
    assert month["participants"]["name"] == [None, "Zoé ✨"]
    assert month["trophy_changes"] == {"n": 1, "participant": [0], "trophy_change": [8]}


def test_names_get_both_stages(raw):
    out = raw / "artifacts"
    derive.run(out_dir=out)

    names = read(out / "names.json.gz")
    assert names["gadget"]["23000255"]["names"] == ["FAST FORWARD"]  # from a snapshot
    assert names["map"]["15000001"]["names"] == ["Sunny Soccer"]  # from a battle
    assert set(names["brawler"]) == {"16000000", "16000001"}


def test_files_keep_non_ascii_names(raw):
    out = raw / "artifacts"
    derive.run(out_dir=out)

    assert "Zoé ✨" in gzip.decompress((out / "battles" / "2026-11.json.gz").read_bytes()).decode()
    assert "Joël" in gzip.decompress((out / "players" / "A.json.gz").read_bytes()).decode()


def test_a_second_run_rebuilds_the_same_files(raw):
    out = raw / "artifacts"
    derive.run(out_dir=out)
    first = {p: p.read_bytes() for p in out.rglob("*.json.gz")}
    assert len(first) == 4

    derive.run(out_dir=out)

    assert {p: p.read_bytes() for p in out.rglob("*.json.gz")} == first


def test_stages_report_to_the_monitor(raw, monitor):
    out = raw / "artifacts"
    out.mkdir()
    registry = NameRegistry()

    derive.gen_snapshot_artifacts(out, registry, monitor=monitor)
    derive.gen_battle_artifacts(out, {"#A"}, registry, monitor=monitor)

    assert monitor.calls == [
        ("info", "Starting snapshot artifacts generation"),
        (
            "validate",
            True,
            "Snapshots validation failed: column length mismatch in accounts.json.gz",
            "Snapshots Generation",
        ),
        ("info", "Starting battle artifacts generation"),
        (
            "validate",
            True,
            "Battles validation failed: column length mismatch in 2026-11",
            "Battles Generation",
        ),
    ]


def test_a_failed_validation_aborts_through_the_monitor(raw, monitor, monkeypatch):
    monkeypatch.setattr(derive, "lengths_match", lambda tables: False)

    with pytest.raises(RuntimeError, match="column length mismatch in accounts.json.gz"):
        derive.gen_snapshot_artifacts(raw, NameRegistry(), monitor=monitor)
    with pytest.raises(RuntimeError, match="column length mismatch in 2026-11"):
        derive.gen_battle_artifacts(raw, set(), NameRegistry(), monitor=monitor)
    assert not (raw / "accounts.json.gz").exists()
    assert not (raw / "battles" / "2026-11.json.gz").exists()


def test_skipped_stages_warn_the_monitor(tmp_path, monkeypatch, monitor):
    for name in ("RAW_SNAPSHOTS", "RAW_BATTLELOGS"):
        (tmp_path / name).mkdir()
        monkeypatch.setattr(paths, name, tmp_path / name)

    derive.run(out_dir=tmp_path / "artifacts", monitor=monitor)  # type: ignore[arg-type]

    warnings = [call for call in monitor.calls if call[0] == "warning"]
    assert [title for _, title, _ in warnings] == ["Artifact Stage Skipped"] * 3
    assert [message.split("\n")[1].split(" skipped")[0] for _, _, message in warnings] == [
        "Snapshots",
        "Battles",
        "Names",
    ]
    assert all(message.startswith("Script: player derive\n") for _, _, message in warnings)
    assert warnings[0][2].endswith(f"no snapshot files found in {tmp_path / 'RAW_SNAPSHOTS'}")
    assert warnings[1][2].endswith(f"no battlelog files found in {tmp_path / 'RAW_BATTLELOGS'}")
    assert warnings[2][2] == "Script: player derive\nNames skipped: no ids found in the raw data"
