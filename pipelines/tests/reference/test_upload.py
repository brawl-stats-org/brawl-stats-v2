"""What `reference upload` sends to remote storage (decision record 0001, section 6;
docs/reference/workflow/fetch-history.md): the served files mirrored, the dump history
add-only with its index last."""

from pathlib import Path

import pytest
from fake_s3 import FakeS3

from reference import upload
from reference.core import paths

INDEX = "raw/brawlify/history/index.json"


@pytest.fixture
def local(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """data/reference/ with 2 files, and a history with 2 runs plus its index."""
    derived, history = tmp_path / "reference", tmp_path / "history"
    for path in (
        derived / "brawler_stats.json",
        derived / "tid.en.json",
        history / "2026-11-13T151935Z" / "cards.json.gz",
        history / "2026-12-01T210000Z" / "cards.json.gz",
        history / "index.json",
    ):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(path.name)
    monkeypatch.setattr(paths, "DERIVED", derived)
    monkeypatch.setattr(paths, "HISTORY", history)
    return tmp_path


def test_prefixes_are_the_served_and_history_ones():
    assert paths.REFERENCE_PREFIX == "reference/"
    assert paths.HISTORY_PREFIX == "raw/brawlify/history/"
    assert paths.HISTORY_INDEX_KEY == INDEX


# E1.1
def test_dry_run_is_the_default_and_writes_nothing(s3: FakeS3, local: Path):
    stats = upload.run()
    assert stats["Dry run"] == "yes"
    assert s3.objects == {}


# E1.2, E1.6
def test_served_files_are_mirrored(s3: FakeS3, local: Path):
    s3.objects["reference/removed.json"] = b"stale"
    stats = upload.run(dry_run=False)
    assert {k for k in s3.objects if k.startswith("reference/")} == {
        "reference/brawler_stats.json",
        "reference/tid.en.json",
    }
    assert stats["Reference files"] == 2
    assert stats["Dry run"] == "no"


# E1.3, E1.4
def test_history_adds_only_missing_archives_and_sends_the_index_last(s3: FakeS3, local: Path):
    s3.objects["raw/brawlify/history/2026-11-13T151935Z/cards.json.gz"] = b"already there"
    s3.objects[INDEX] = b"old index"
    s3.objects["raw/brawlify/history/2026-10-01T000000Z/cards.json.gz"] = b"only remote"
    stats = upload.run(dry_run=False)

    history_uploads = [k for k in s3.uploads if k.startswith("raw/brawlify/history/")]
    assert history_uploads == [
        "raw/brawlify/history/2026-12-01T210000Z/cards.json.gz",
        INDEX,
    ]
    assert s3.objects[INDEX] == b"index.json"
    assert s3.objects["raw/brawlify/history/2026-11-13T151935Z/cards.json.gz"] == b"already there"
    assert "raw/brawlify/history/2026-10-01T000000Z/cards.json.gz" in s3.objects
    assert stats["History files"] == 2


# E1.5
def test_mirror_never_touches_keys_outside_reference(s3: FakeS3, local: Path):
    others = {
        "reference-old/x.json": b"x",
        "artifacts/battlelog_core.json": b"a",
        "raw/battlelogs/2026-12-03.json.gz": b"b",
    }
    s3.objects.update(others)
    upload.run(dry_run=False)
    for key, data in others.items():
        assert s3.objects[key] == data
