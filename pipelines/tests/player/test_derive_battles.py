"""The battles stage of `player derive`: raw battlelog files in, month files and names out."""

import gzip
import json

import pytest

from player import derive, paths
from player.names import NameRegistry


def player(tag):
    return {
        "tag": tag,
        "name": tag.lower(),
        "brawler": {"id": 16000000, "name": "SHELLY", "power": 11, "trophies": 1000},
    }


def item(battle_time, owner_result, trophy_change, teams=None):
    return {
        "battleTime": battle_time,
        "event": {"id": 15000001, "mode": "brawlBall", "modeId": 5, "map": "Sunny Soccer"},
        "battle": {
            "mode": "brawlBall",
            "type": "ranked",
            "result": owner_result,
            "duration": 91,
            "trophyChange": trophy_change,
            "starPlayer": None,
            "teams": teams or [[player("#A"), player("#B")], [player("#C")]],
        },
    }


OCTOBER_LAST_MINUTE = "20261031T235900.000Z"
NOVEMBER = "20261101T100000.000Z"


@pytest.fixture
def raw_dir(tmp_path, monkeypatch):
    directory = tmp_path / "battlelogs"
    directory.mkdir()
    monkeypatch.setattr(paths, "RAW_BATTLELOGS", directory)
    return directory


def write_raw(directory, day, battlelogs):
    with gzip.open(directory / f"{day}.json.gz", "wt", encoding="utf-8") as f:
        json.dump(battlelogs, f)


def read(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def test_battles_and_names_from_two_days(raw_dir, tmp_path):
    # #A's copy of the October battle on 10-31, #B's copy only on 11-01, next to a November one.
    write_raw(raw_dir, "2026-10-31", {"#A": {"items": [item(OCTOBER_LAST_MINUTE, "victory", 8)]}})
    write_raw(
        raw_dir,
        "2026-11-01",
        {
            "#B": {
                "items": [
                    item(NOVEMBER, "defeat", -5),
                    item(OCTOBER_LAST_MINUTE, "victory", 7),
                ]
            }
        },
    )
    out_dir, registry = tmp_path / "artifacts", NameRegistry()
    out_dir.mkdir()

    derive.gen_battle_artifacts(out_dir, {"#A", "#B"}, registry)

    assert sorted(p.name for p in (out_dir / "battles").iterdir()) == [
        "2026-10.json.gz",
        "2026-11.json.gz",
    ]
    october = read(out_dir / "battles" / "2026-10.json.gz")
    assert october["battles"]["n"] == 1
    assert october["battles"]["winner"] == [0]
    assert october["lists"]["player"] == ["#A", "#B"]
    assert october["trophy_changes"] == {"n": 2, "participant": [0, 1], "trophy_change": [8, 7]}
    november = read(out_dir / "battles" / "2026-11.json.gz")
    assert november["battles"]["winner"] == [1]
    assert november["trophy_changes"]["trophy_change"] == [-5]

    derive.gen_names_artifact(out_dir, registry)
    names = read(out_dir / "names.json.gz")
    assert names["map"]["15000001"]["names"] == ["Sunny Soccer"]
    assert names["brawler"]["16000000"]["first_seen"] == 1793491140  # 2026-10-31 23:59 UTC


def test_month_files_are_compact_json(raw_dir, tmp_path):
    write_raw(raw_dir, "2026-11-01", {"#A": {"items": [item(NOVEMBER, "victory", 8)]}})

    derive.gen_battle_artifacts(tmp_path, set(), NameRegistry())

    text = gzip.decompress((tmp_path / "battles" / "2026-11.json.gz").read_bytes()).decode()
    assert "\n" not in text
    assert ", " not in text


def test_battle_months_by_file_name_with_a_two_day_window(monkeypatch):
    monkeypatch.setattr(paths, "BATTLELOG_MAX_LAG_DAYS", 2)
    days = ["2026-10-30", "2026-10-31", "2026-11-01", "2026-11-02", "2026-11-03"]
    files = [f"raw/{day}.json.gz" for day in days]

    assert derive.battle_months(files) == {"2026-10": files[:4], "2026-11": files[2:]}


def test_window_is_two_days_for_48_hours():
    assert paths.BATTLELOG_MAX_LAG_DAYS == 2


def test_a_month_with_no_battle_is_not_written(raw_dir, tmp_path):
    # 2026-11-01's file can hold October battles, but this one has none.
    write_raw(raw_dir, "2026-11-01", {"#A": {"items": [item(NOVEMBER, "victory", 8)]}})

    derive.gen_battle_artifacts(tmp_path, set(), NameRegistry())

    assert [p.name for p in (tmp_path / "battles").iterdir()] == ["2026-11.json.gz"]


def test_battle_older_than_the_window_raises(raw_dir, tmp_path):
    write_raw(raw_dir, "2026-11-03", {"#A": {"items": [item(OCTOBER_LAST_MINUTE, "victory", 8)]}})

    with pytest.raises(ValueError, match="older than the 2-day battlelog window"):
        derive.gen_battle_artifacts(tmp_path, set(), NameRegistry())


def test_battle_at_the_edge_of_the_window_is_kept(raw_dir, tmp_path):
    write_raw(raw_dir, "2026-11-02", {"#A": {"items": [item(OCTOBER_LAST_MINUTE, "victory", 8)]}})

    derive.gen_battle_artifacts(tmp_path, set(), NameRegistry())

    assert read(tmp_path / "battles" / "2026-10.json.gz")["battles"]["n"] == 1


def test_no_raw_battlelogs_skips_the_stage(raw_dir, tmp_path, capsys):
    registry = NameRegistry()

    derive.gen_battle_artifacts(tmp_path, set(), registry)
    derive.gen_names_artifact(tmp_path, registry)

    assert not (tmp_path / "battles").exists()
    assert not (tmp_path / "names.json.gz").exists()
    assert "Battles skipped" in capsys.readouterr().out


def test_column_mismatch_raises(raw_dir, tmp_path, monkeypatch):
    write_raw(raw_dir, "2026-11-01", {"#A": {"items": [item(NOVEMBER, "victory", 8)]}})
    monkeypatch.setattr(derive, "lengths_match", lambda tables: False)

    with pytest.raises(RuntimeError, match="column length mismatch in 2026-11"):
        derive.gen_battle_artifacts(tmp_path, set(), NameRegistry())
