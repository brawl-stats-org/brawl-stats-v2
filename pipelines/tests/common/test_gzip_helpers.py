"""Gzipped JSON files on local disk (the raw player data)."""

from pathlib import Path

from common.gzip_helpers import read_gzip_json, write_gzip_json


# E5.1, E5.3
def test_write_then_read_gives_the_same_data_and_creates_folders(tmp_path: Path):
    data = {"players": [{"tag": "#2L0U0PGRL", "trophies": 51234}], "timestamp": "2026-12-03"}
    target = tmp_path / "raw" / "snapshots" / "2026-12-03.json.gz"
    write_gzip_json(target, data)
    assert read_gzip_json(target) == data
    assert read_gzip_json(str(target)) == data


def test_lists_round_trip_too(tmp_path: Path):
    write_gzip_json(str(tmp_path / "a.json.gz"), [1, 2, 3])
    assert read_gzip_json(tmp_path / "a.json.gz") == [1, 2, 3]


# E5.2
def test_reading_a_missing_file_returns_none(tmp_path: Path):
    assert read_gzip_json(tmp_path / "missing.json.gz") is None
