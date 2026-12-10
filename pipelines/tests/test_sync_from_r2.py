"""What sync_from_r2 compares, skips and downloads."""

import sys
from pathlib import Path

import pytest
import sync_from_r2
from fake_s3 import FakeS3
from sync_from_r2 import (
    DiffStatus,
    FileInfo,
    all_in_sync,
    compare_files,
    files_to_download,
    list_local_files,
    print_results,
    synced_prefix,
)
from reference.core.paths import HISTORY_INDEX_KEY, HISTORY_PREFIX, REFERENCE_PREFIX

BATTLELOG = "raw/battlelogs/2026-11-20.json.gz"
SNAPSHOT = "raw/snapshots/2026-11-20.json.gz"
ARTIFACT = "artifacts/battlelog_core.json"
ARCHIVE = f"{HISTORY_PREFIX}2026-11-20T210113Z/csv_logic/cards.json.gz"
REFERENCE = f"{REFERENCE_PREFIX}brawler_stats.json"


def info(key: str, size: int = 10, etag: str | None = "md5") -> FileInfo:
    return FileInfo(path=key, size=size, etag=etag)


def statuses(local: dict, r2: dict) -> dict[str, DiffStatus]:
    results, _ = compare_files(local, r2)
    return {res.path: res.status for res in results}


def test_synced_prefix_matches_only_at_the_start():
    assert synced_prefix(ARTIFACT) == "artifacts/"
    assert synced_prefix("artifacts-backup-20261120T210000/battlelog_core.json") is None
    assert synced_prefix("old/raw/battlelogs/2026-11-20.json.gz") is None


def test_statuses():
    local = {BATTLELOG: info(BATTLELOG), ARTIFACT: info(ARTIFACT)}
    r2 = {BATTLELOG: info(BATTLELOG), SNAPSHOT: info(SNAPSHOT)}
    assert statuses(local, r2) == {
        BATTLELOG: DiffStatus.EQUAL,
        SNAPSHOT: DiffStatus.MISSING,
        ARTIFACT: DiffStatus.EXTRA,
    }


def test_gz_compared_by_size_only():
    same_size = statuses(
        {BATTLELOG: info(BATTLELOG, etag=None)}, {BATTLELOG: info(BATTLELOG, etag="abc-2")}
    )
    other_size = statuses({BATTLELOG: info(BATTLELOG, size=9)}, {BATTLELOG: info(BATTLELOG)})
    assert same_size[BATTLELOG] == DiffStatus.EQUAL
    assert other_size[BATTLELOG] == DiffStatus.DIFFERENT


def test_other_files_compared_by_size_and_md5():
    result = statuses({ARTIFACT: info(ARTIFACT, etag="a")}, {ARTIFACT: info(ARTIFACT, etag="b")})
    assert result[ARTIFACT] == DiffStatus.DIFFERENT


def test_keys_outside_synced_prefixes_are_skipped_not_compared():
    backup = "artifacts-backup-20261120T210000/battlelog_core.json"
    results, skipped = compare_files({}, {backup: info(backup), ARTIFACT: info(ARTIFACT)})
    assert [res.path for res in results] == [ARTIFACT]
    assert skipped == [backup]


def test_all_in_sync_only_when_every_file_is_equal():
    both = {BATTLELOG: info(BATTLELOG), ARTIFACT: info(ARTIFACT)}
    backup = "artifacts-backup-20261120T210000/battlelog_core.json"
    assert all_in_sync(compare_files(both, {**both, backup: info(backup)})[0])
    assert not all_in_sync(compare_files(both, {BATTLELOG: info(BATTLELOG)})[0])
    assert not all_in_sync(compare_files({BATTLELOG: info(BATTLELOG)}, both)[0])


def test_downloads_missing_and_different_from_r2():
    local = {BATTLELOG: info(BATTLELOG, size=9), ARTIFACT: info(ARTIFACT)}
    r2 = {BATTLELOG: info(BATTLELOG), SNAPSHOT: info(SNAPSHOT), ARTIFACT: info(ARTIFACT)}
    results, _ = compare_files(local, r2)
    assert [f.path for f in files_to_download(results)] == [BATTLELOG, SNAPSHOT]
    assert all(f is r2[f.path] for f in files_to_download(results))


def test_local_files_keyed_like_r2(tmp_path):
    (tmp_path / "raw" / "battlelogs").mkdir(parents=True)
    (tmp_path / "raw" / "battlelogs" / "2026-11-20.json.gz").write_bytes(b"gz")
    (tmp_path / "artifacts" / "snapshot_detail").mkdir(parents=True)
    (tmp_path / "artifacts" / "snapshot_detail" / "TAG.json").write_text("{}")
    (tmp_path / "pipeline.log").write_text("not synced")

    files = list_local_files(tmp_path)

    assert set(files) == {BATTLELOG, "artifacts/snapshot_detail/TAG.json"}
    assert files[BATTLELOG].etag is None
    assert files["artifacts/snapshot_detail/TAG.json"].etag == "99914b932bd37a50b983c5e7c90ae93b"


def test_brawlify_history_and_reference_are_synced():
    assert synced_prefix(ARCHIVE) == HISTORY_PREFIX
    assert synced_prefix(HISTORY_INDEX_KEY) == HISTORY_PREFIX
    assert synced_prefix(REFERENCE) == REFERENCE_PREFIX


def test_brawlify_local_files_keyed_like_r2(tmp_path):
    archive = tmp_path / ARCHIVE
    archive.parent.mkdir(parents=True)
    archive.write_bytes(b"gz")
    (tmp_path / REFERENCE).parent.mkdir(parents=True)
    (tmp_path / REFERENCE).write_text("{}")
    assert set(list_local_files(tmp_path)) == {ARCHIVE, REFERENCE}


def missing_days(count: int) -> list[str]:
    return [f"raw/battlelogs/2026-11-{day:02}.json.gz" for day in range(1, count + 1)]


def printed_paths(capsys, keys: list[str], **kwargs) -> list[str]:
    results, skipped = compare_files({}, {key: info(key) for key in keys})
    print_results(results, skipped, **kwargs)
    return [line.split()[0] for line in capsys.readouterr().out.splitlines() if line[:4] == "    "]


def test_lists_capped_at_ten_per_status(capsys):
    days = missing_days(12)
    assert printed_paths(capsys, days) == days[:10] + ["..."]


def test_hidden_count_printed(capsys):
    results, skipped = compare_files({}, {key: info(key) for key in missing_days(12)})
    print_results(results, skipped)
    out = capsys.readouterr().out
    assert "MISSING (12):" in out
    assert "    ... and 2 more" in out


def test_no_cap_lists_everything(capsys):
    days = missing_days(12)
    assert printed_paths(capsys, days, limit=None) == days


def test_no_hidden_line_at_the_cap(capsys):
    days = missing_days(10)
    assert printed_paths(capsys, days) == days


def test_skipped_keys_capped_too(capsys):
    backups = [f"artifacts-backup-{n:02}/battlelog_core.json" for n in range(12)]
    assert printed_paths(capsys, backups, verbose=True) == backups[:10] + ["..."]


@pytest.fixture
def recovering(s3: FakeS3, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """R2 holds a battlelog and a snapshot; the local data/ only has the battlelog."""
    s3.objects = {BATTLELOG: b"battles", SNAPSHOT: b"snapshot"}
    data = tmp_path / "data"
    (data / BATTLELOG).parent.mkdir(parents=True)
    (data / BATTLELOG).write_bytes(b"battles")
    monkeypatch.chdir(tmp_path)  # DATA_ROOT is data/ under the working directory
    return data


def run_main(monkeypatch: pytest.MonkeyPatch, *argv: str):
    monkeypatch.setattr(sys, "argv", ["sync_from_r2.py", *argv])
    sync_from_r2.main()


def test_dry_run_downloads_nothing(recovering: Path, monkeypatch: pytest.MonkeyPatch, capsys):
    run_main(monkeypatch)
    assert f"{SNAPSHOT}  R2:" in capsys.readouterr().out
    assert not (recovering / SNAPSHOT).exists()


def test_execute_downloads_what_is_missing(recovering: Path, monkeypatch: pytest.MonkeyPatch):
    run_main(monkeypatch, "--execute")
    assert (recovering / SNAPSHOT).read_bytes() == b"snapshot"


def test_in_sync_says_so_in_one_line(recovering: Path, monkeypatch: pytest.MonkeyPatch, capsys):
    (recovering / SNAPSHOT).parent.mkdir(parents=True)
    (recovering / SNAPSHOT).write_bytes(b"snapshot")
    run_main(monkeypatch, "--execute")
    assert capsys.readouterr().out == "All 2 files in sync with R2\n"


def test_history_index_downloaded_last():
    r2 = {key: info(key) for key in (HISTORY_INDEX_KEY, ARCHIVE, BATTLELOG, REFERENCE)}
    results, _ = compare_files({}, r2)
    paths = [f.path for f in files_to_download(results)]
    assert paths[-1] == HISTORY_INDEX_KEY
    assert set(paths) == set(r2)
