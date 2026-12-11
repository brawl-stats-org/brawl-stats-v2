"""Gzipped JSON files on local disk (the raw player data)."""

import gzip
import hashlib
from pathlib import Path

from common.gzip_helpers import compress_deterministic, read_gzip_json, write_gzip_json

EXPECTED_MD5 = "006a14bd24d2353f6fbe12fe2d43d895"
"""Checked on Fedora and on the VM (Ubuntu), x86_64, zlib-ng 1.1.0, 2026-12-11."""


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


def test_compress_deterministic_gives_the_same_bytes_every_time():
    data = '{"name": "Joël", "trophies": [1, 2, 3]}'.encode() * 100
    first = compress_deterministic(data)

    assert compress_deterministic(data) == first
    assert gzip.decompress(first) == data
    assert first[4:8] == b"\x00\x00\x00\x00"  # no modification time in the header
    assert len(first) < len(data)


def test_compress_deterministic_matches_the_bytes_checked_across_machines():
    # Fedora (zlib-ng) and Ubuntu (zlib 1.3.2) give different bytes with Python's gzip; the
    # pinned zlib-ng package gave these on both, x86_64 (2026-12-11). If this fails after a
    # zlib-ng bump, every artifact is uploaded once more: update the hash.
    data = b'{"check": 130}' * 50
    assert hashlib.md5(compress_deterministic(data)).hexdigest() == EXPECTED_MD5
