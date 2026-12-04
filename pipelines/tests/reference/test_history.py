"""Rebuilding a past dump from the history archive (fetch/history.py)."""

import gzip
import json

import pytest
from fake_s3 import FakeS3

from reference.fetch.history import checkout, download, files_at

INDEX = {
    "runs": [
        {"run": "2026-11-13T151935Z", "generatedAt": [], "files": ["a.json", "csv/b.json"]},
        {"run": "2026-12-01T210000Z", "generatedAt": [], "files": ["a.json", "c.json"]},
    ]
}


def test_files_at_first_run_takes_its_own_files():
    assert files_at(INDEX, "2026-11-13T151935Z") == {
        "a.json": "2026-11-13T151935Z",
        "csv/b.json": "2026-11-13T151935Z",
    }


def test_files_at_later_run_keeps_unchanged_files_from_earlier_runs():
    assert files_at(INDEX, "2026-12-01T210000Z") == {
        "a.json": "2026-12-01T210000Z",
        "csv/b.json": "2026-11-13T151935Z",
        "c.json": "2026-12-01T210000Z",
    }


def test_files_at_unknown_run_raises():
    with pytest.raises(ValueError, match="unknown run '2026-11-20T000000Z'"):
        files_at(INDEX, "2026-11-20T000000Z")


def test_checkout_writes_each_file_from_the_right_run(tmp_path):
    root = tmp_path / "history"
    root.mkdir()
    (root / "index.json").write_text(json.dumps(INDEX))
    contents = {
        ("2026-11-13T151935Z", "a.json"): b'{"v": 1}',
        ("2026-11-13T151935Z", "csv/b.json"): b'{"b": 1}',
        ("2026-12-01T210000Z", "a.json"): b'{"v": 2}',
        ("2026-12-01T210000Z", "c.json"): b'{"c": 2}',
    }
    for (run, label), data in contents.items():
        path = root / run / f"{label}.gz"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(gzip.compress(data))

    out = tmp_path / "dump"
    assert checkout(root, "2026-12-01T210000Z", out) == 3
    assert (out / "a.json").read_bytes() == b'{"v": 2}'
    assert (out / "csv" / "b.json").read_bytes() == b'{"b": 1}'
    assert (out / "c.json").read_bytes() == b'{"c": 2}'


def test_download_copies_the_remote_history_laid_out_like_the_local_one(s3: FakeS3, tmp_path):
    """The recovery path: R2's history is the only copy of past dump versions."""
    s3.objects = {
        "raw/brawlify/history/index.json": b"{}",
        "raw/brawlify/history/2026-11-13T151935Z/csv/b.json.gz": b"gz",
        "raw/brawlify/cards.json": b"not history",
    }
    dest = tmp_path / "history"
    assert download(dest) == 2
    assert (dest / "index.json").read_bytes() == b"{}"
    assert (dest / "2026-11-13T151935Z" / "csv" / "b.json.gz").read_bytes() == b"gz"
    assert sorted(p.name for p in dest.iterdir()) == ["2026-11-13T151935Z", "index.json"]
