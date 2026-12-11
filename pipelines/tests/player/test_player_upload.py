"""`player upload`: today's raw files, yesterday's catch-up, the artifacts (no network)."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fake_s3 import FakeS3

from common import paths as common_paths
from player import paths, upload

NOW = datetime.now(timezone.utc)
TODAY, YESTERDAY = paths.utc_day(NOW), paths.utc_day(NOW - timedelta(days=1))


@pytest.fixture
def data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    data = tmp_path / "data"
    monkeypatch.setattr(common_paths, "DATA", data)
    monkeypatch.setattr(paths, "RAW_BATTLELOGS", data / "raw" / "battlelogs")
    monkeypatch.setattr(paths, "RAW_SNAPSHOTS", data / "raw" / "snapshots")
    monkeypatch.setattr(paths, "ARTIFACTS", data / "artifacts")
    return data


def write(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    return path


def test_today_is_uploaded_and_an_unchanged_yesterday_is_not(s3: FakeS3, data: Path):
    write(paths.battlelogs_file(TODAY), "today")
    write(paths.battlelogs_file(YESTERDAY), "final")
    s3.objects[f"raw/battlelogs/{YESTERDAY}.json.gz"] = b"final"

    stats = upload.run(battlelogs=True, snapshots=False, artifacts=False, dry_run=False)

    assert s3.uploads == [f"raw/battlelogs/{TODAY}.json.gz"]
    assert stats["Raw files"] == 1


def test_yesterday_is_caught_up_when_its_last_upload_failed(s3: FakeS3, data: Path):
    write(paths.snapshots_file(TODAY), "today")
    write(paths.snapshots_file(YESTERDAY), "final")
    s3.objects[f"raw/snapshots/{YESTERDAY}.json.gz"] = b"30 minutes before"

    stats = upload.run(battlelogs=False, snapshots=True, artifacts=False, dry_run=False)

    assert s3.uploads == [f"raw/snapshots/{TODAY}.json.gz", f"raw/snapshots/{YESTERDAY}.json.gz"]
    assert s3.objects[f"raw/snapshots/{YESTERDAY}.json.gz"] == b"final"
    assert stats["Raw files"] == 2


def test_yesterday_missing_on_the_storage_is_uploaded(s3: FakeS3, data: Path):
    write(paths.battlelogs_file(TODAY), "today")
    write(paths.battlelogs_file(YESTERDAY), "final")

    upload.run(battlelogs=True, snapshots=False, artifacts=False, dry_run=False)

    assert f"raw/battlelogs/{YESTERDAY}.json.gz" in s3.objects


def test_yesterday_missing_locally_is_left_alone(s3: FakeS3, data: Path):
    write(paths.battlelogs_file(TODAY), "today")
    s3.objects[f"raw/battlelogs/{YESTERDAY}.json.gz"] = b"on the storage only"

    upload.run(battlelogs=True, snapshots=False, artifacts=False, dry_run=False)

    assert s3.objects[f"raw/battlelogs/{YESTERDAY}.json.gz"] == b"on the storage only"


def test_today_missing_raises(s3: FakeS3, data: Path):
    with pytest.raises(FileNotFoundError, match="Raw file not found"):
        upload.run(battlelogs=True, snapshots=False, artifacts=False, dry_run=False)


def test_dry_run_uploads_nothing(s3: FakeS3, data: Path):
    write(paths.battlelogs_file(TODAY), "today")
    write(paths.battlelogs_file(YESTERDAY), "final")
    write(paths.ARTIFACTS / "names.json.gz", "{}")

    stats = upload.run(battlelogs=True, snapshots=False, artifacts=True, dry_run=True)

    assert s3.uploads == []
    assert stats == {"Raw files": 2, "Artifact files": 1, "Dry run": "yes"}


def test_artifacts_go_names_first_and_only_when_changed(s3: FakeS3, data: Path, capsys):
    write(paths.ARTIFACTS / "accounts.json.gz", "accounts")
    write(paths.ARTIFACTS / "battles" / "2026-11.json.gz", "november")
    write(paths.ARTIFACTS / "names.json.gz", "names")
    s3.objects["artifacts/battles/2026-11.json.gz"] = b"november"
    s3.objects["artifacts/snapshot_detail/A.json"] = b"old format"

    stats = upload.run(battlelogs=False, snapshots=False, artifacts=True, dry_run=False)

    assert s3.uploads == ["artifacts/names.json.gz", "artifacts/accounts.json.gz"]
    assert s3.headers["artifacts/names.json.gz"] == {
        "ContentType": "application/json",
        "ContentEncoding": "gzip",
    }
    assert "artifacts/snapshot_detail/A.json" not in s3.objects
    assert stats["Artifact files"] == 2
    assert "Uploaded 2 artifact files (1 unchanged), deleted 1" in capsys.readouterr().out


def test_upload_is_a_dry_run_by_default(s3: FakeS3, data: Path):
    write(paths.battlelogs_file(TODAY), "today")

    assert upload.run(battlelogs=True, snapshots=False, artifacts=False)["Dry run"] == "yes"
    assert s3.uploads == []


def test_stats_count_only_what_was_sent(s3: FakeS3, data: Path):
    write(paths.battlelogs_file(TODAY), "today")

    stats = upload.run(battlelogs=True, snapshots=False, artifacts=False, dry_run=False)

    assert stats == {"Raw files": 1, "Artifact files": 0, "Dry run": "no"}


def test_uploads_are_logged(s3: FakeS3, data: Path, monitor):
    write(paths.battlelogs_file(TODAY), "today")
    write(paths.battlelogs_file(YESTERDAY), "final")
    write(paths.ARTIFACTS / "names.json.gz", "{}")

    upload.run(battlelogs=True, snapshots=False, artifacts=True, dry_run=False, monitor=monitor)

    assert monitor.calls == [
        ("info", f"Uploaded raw/battlelogs/{TODAY}.json.gz"),
        ("info", f"Uploaded raw/battlelogs/{YESTERDAY}.json.gz"),
        ("info", "Uploaded 1 artifact files (0 unchanged), deleted 0"),
    ]


def test_dry_run_says_what_it_would_do(s3: FakeS3, data: Path, capsys):
    write(paths.ARTIFACTS / "names.json.gz", "{}")
    s3.objects["artifacts/old.json"] = b"old"

    upload.run(battlelogs=False, snapshots=False, artifacts=True, dry_run=True)

    assert (
        "[DRY-RUN] Would upload 1 artifact files (0 unchanged), would delete 1"
        in capsys.readouterr().out
    )


def test_both_kinds_are_counted(s3: FakeS3, data: Path):
    for file_of in (paths.battlelogs_file, paths.snapshots_file):
        write(file_of(TODAY), "today")
        write(file_of(YESTERDAY), "final")

    stats = upload.run(battlelogs=True, snapshots=True, artifacts=False, dry_run=False)

    assert stats["Raw files"] == 4


def test_raw_files_are_uploaded_without_the_json_headers(s3: FakeS3, data: Path):
    write(paths.battlelogs_file(TODAY), "today")

    upload.run(battlelogs=True, snapshots=False, artifacts=False, dry_run=False)

    assert s3.headers[f"raw/battlelogs/{TODAY}.json.gz"] == {}
