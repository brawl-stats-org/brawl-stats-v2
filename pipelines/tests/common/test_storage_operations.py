"""The storage operations end to end, against an in-memory bucket (no network)."""

import gzip
import json
import re
from pathlib import Path

import pytest
from botocore.exceptions import ClientError
from fake_s3 import STAMP, FakeS3

from common import storage


def write_files(root: Path, files: dict[str, str]) -> Path:
    for name, content in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(content)
    return root


# --- Basic operations ---


@pytest.mark.parametrize("code", ["404", "NoSuchKey", "NotFound"])
def test_exists_is_false_on_a_missing_key_and_true_otherwise(s3: FakeS3, code: str):
    s3.missing_code = code
    s3.objects["a.json"] = b"{}"
    assert storage.exists("a.json")
    assert not storage.exists("missing.json")


def test_exists_raises_on_other_errors(s3: FakeS3, monkeypatch: pytest.MonkeyPatch):
    def denied(Bucket: str, Key: str):
        raise ClientError({"Error": {"Code": "403"}}, "HeadObject")

    monkeypatch.setattr(s3, "head_object", denied)
    with pytest.raises(ClientError):
        storage.exists("a.json")


def test_list_files_describes_each_file(s3: FakeS3):
    s3.objects = {"raw/a.json": b"abc", "other/b.json": b""}
    assert storage.list_files("raw/") == [
        storage.RemoteFile(key="raw/a.json", size=3, etag="etag-raw/a.json", last_modified=STAMP)
    ]


def test_list_files_without_a_prefix_lists_the_whole_storage(s3: FakeS3):
    s3.objects = {"raw/a.json": b"", "other/b.json": b""}
    assert [file.key for file in storage.list_files()] == ["other/b.json", "raw/a.json"]


def test_list_files_of_an_empty_prefix_is_empty(s3: FakeS3):
    assert storage.list_files("raw/") == []
    assert storage.list_keys("raw/") == set()


def test_download_file_writes_the_key_and_reports_a_missing_one(s3: FakeS3, tmp_path: Path):
    s3.objects = {"raw/a.json": b'{"a": 1}', "raw/b.json": b"{}"}
    target = tmp_path / "two" / "levels" / "a.json"
    assert storage.download_file("raw/a.json", target)
    assert target.read_bytes() == b'{"a": 1}'
    assert storage.download_file("raw/b.json", target.with_name("b.json"))
    assert not storage.download_file("raw/missing.json", tmp_path / "missing.json")


def test_read_gzip_json_decodes_and_returns_none_when_missing(s3: FakeS3):
    s3.objects["raw/b.json.gz"] = gzip.compress(json.dumps({"b": 2}).encode())
    assert storage.read_gzip_json("raw/b.json.gz") == {"b": 2}
    assert storage.read_gzip_json("raw/missing.json.gz") is None


def test_upload_file_refuses_a_missing_file(s3: FakeS3, tmp_path: Path):
    with pytest.raises(FileNotFoundError, match="missing.json"):
        storage.upload_file(tmp_path / "missing.json", "raw/missing.json")
    assert s3.objects == {}


def test_delete_keys_sends_batches_of_at_most_1000(s3: FakeS3):
    keys = [f"raw/{i}.json" for i in range(2500)]
    s3.objects = dict.fromkeys(keys, b"")
    storage.delete_keys(keys)
    assert s3.delete_calls == [1000, 1000, 500]
    assert s3.objects == {}


# --- Syncing a directory ---


def test_mirror_dir_uploads_everything_then_deletes_what_is_gone(s3: FakeS3, tmp_path: Path):
    s3.objects = {"reference/kept.json": b"old", "reference/gone.json": b"old"}
    root = write_files(tmp_path, {"kept.json": "new", "added/a.json": "new"})
    assert storage.mirror_dir(root, "reference/") == storage.SyncResult(uploaded=2, deleted=1)
    assert s3.objects == {"reference/added/a.json": b"new", "reference/kept.json": b"new"}


def test_upload_new_adds_missing_files_refreshes_the_index_last_and_never_deletes(
    s3: FakeS3, tmp_path: Path
):
    s3.objects = {"h/run1/a.gz": b"run1", "h/index.json": b"old", "h/remote-only.gz": b"r"}
    root = write_files(tmp_path, {"run1/a.gz": "local", "run2/a.gz": "run2", "index.json": "new"})
    result = storage.upload_new(root, "h/", refresh={"h/index.json"})
    assert result == storage.SyncResult(uploaded=2)
    assert s3.uploads == ["h/run2/a.gz", "h/index.json"]
    assert s3.objects["h/run1/a.gz"] == b"run1"
    assert "h/remote-only.gz" in s3.objects


def test_dry_runs_change_nothing(s3: FakeS3, tmp_path: Path):
    s3.objects = {"artifacts/old.json": b"old"}
    root = write_files(tmp_path, {"new.json": "new"})
    would = storage.SyncResult(uploaded=1)
    assert storage.mirror_dir(root, "artifacts/", dry_run=True) == storage.SyncResult(
        uploaded=1, deleted=1
    )
    assert storage.upload_new(root, "artifacts/", dry_run=True) == would
    assert storage.replace_with_backup(root, "artifacts/", dry_run=True) == would
    assert s3.objects == {"artifacts/old.json": b"old"}


# --- Replacing a prefix with a backup ---


def test_replace_with_backup_replaces_the_prefix_and_drops_the_backup(s3: FakeS3, tmp_path: Path):
    s3.objects = {"artifacts/old.json": b"old", "other/x.json": b"x"}
    root = write_files(tmp_path, {"new.json": "new"})
    result = storage.replace_with_backup(root, "artifacts/")
    assert result == storage.SyncResult(uploaded=1, deleted=1)
    assert s3.objects == {"artifacts/new.json": b"new", "other/x.json": b"x"}


def test_failed_upload_restores_exactly_the_old_files(s3: FakeS3, tmp_path: Path):
    s3.objects = {"artifacts/a.json": b"old a", "artifacts/b.json": b"old b"}
    # Uploads go in key order: n.json (a new file) lands before z.json fails.
    root = write_files(tmp_path, {"a.json": "new a", "n.json": "new n", "z.json": "new z"})
    s3.fail_upload = "artifacts/z.json"
    with pytest.raises(RuntimeError, match="previous files restored"):
        storage.replace_with_backup(root, "artifacts/")
    assert s3.objects == {"artifacts/a.json": b"old a", "artifacts/b.json": b"old b"}


def test_failed_restore_is_reported_as_critical(s3: FakeS3, tmp_path: Path):
    s3.objects = {"artifacts/a.json": b"old a"}
    root = write_files(tmp_path, {"a.json": "new a"})
    s3.fail_upload = "artifacts/a.json"
    s3.fail_copy_to = "artifacts/a.json"
    with pytest.raises(RuntimeError, match="AND restoring"):
        storage.replace_with_backup(root, "artifacts/")
    # The leftover backup docs/README.md tells the operator to look for, timestamped to the ms.
    [backup] = [key for key in s3.objects if key.startswith("artifacts-backup-")]
    assert re.fullmatch(r"artifacts-backup-\d{8}-\d{6}-\d{3}/a\.json", backup)
    assert s3.objects[backup] == b"old a"


def test_the_backup_renames_only_the_leading_prefix(s3: FakeS3, tmp_path: Path):
    s3.objects = {"artifacts/artifacts/a.json": b"old"}
    root = write_files(tmp_path, {"a.json": "new a"})
    s3.fail_upload = "artifacts/a.json"
    s3.fail_copy_to = "artifacts/artifacts/a.json"
    with pytest.raises(RuntimeError, match="AND restoring"):
        storage.replace_with_backup(root, "artifacts/")
    [backup] = [key for key in s3.objects if key.startswith("artifacts-backup-")]
    assert re.fullmatch(r"artifacts-backup-[\d-]+/artifacts/a\.json", backup)


def test_failed_upload_to_an_empty_prefix_raises_the_original_error(s3: FakeS3, tmp_path: Path):
    root = write_files(tmp_path, {"a.json": "new a"})
    s3.fail_upload = "artifacts/a.json"
    with pytest.raises(OSError, match="upload of artifacts/a.json failed"):
        storage.replace_with_backup(root, "artifacts/")
    assert s3.objects == {}


def test_check_connection_lists_one_key(s3: FakeS3):
    storage.check_connection()


# --- Transient errors (#153) ---


def client_error(status: int, code: str) -> ClientError:
    return ClientError(
        {"Error": {"Code": code}, "ResponseMetadata": {"HTTPStatusCode": status}}, "Op"
    )


@pytest.mark.parametrize(
    "status, code, transient",
    [
        (409, "Conflict", True),
        (429, "SlowDown", True),
        (500, "InternalError", True),
        (503, "ServiceUnavailable", True),
        (200, "InternalError", True),  # a batch call can carry the error code alone
        (403, "AccessDenied", False),
        (404, "NoSuchKey", False),
    ],
)
def test_transient_errors(status: int, code: str, transient: bool):
    assert storage._is_transient(client_error(status, code)) is transient


def test_other_exceptions_are_not_transient():
    assert not storage._is_transient(OSError("disk full"))


def test_a_transient_failure_is_retried_after_each_delay(s3: FakeS3, tmp_path: Path, monkeypatch):
    monkeypatch.setattr(storage, "RETRY_DELAYS", (1, 2, 4))
    waits: list[float] = []
    monkeypatch.setattr(storage.time, "sleep", waits.append)
    s3.conflicts["PutObject"] = 3
    path = write_files(tmp_path, {"a.json": "a"}) / "a.json"

    storage.upload_file(path, "raw/a.json")

    assert waits == [1, 2, 4]
    assert s3.calls.count("PutObject") == 4
    assert s3.objects == {"raw/a.json": b"a"}


def test_a_failure_that_lasts_is_raised_after_the_last_retry(s3: FakeS3, tmp_path: Path):
    s3.conflicts["PutObject"] = 4
    path = write_files(tmp_path, {"a.json": "a"}) / "a.json"

    with pytest.raises(ClientError, match="Conflict"):
        storage.upload_file(path, "raw/a.json")
    assert s3.calls.count("PutObject") == 4
    assert s3.objects == {}


def test_a_permanent_failure_is_not_retried(s3: FakeS3, monkeypatch: pytest.MonkeyPatch):
    calls: list[str] = []

    def denied(Bucket: str, MaxKeys: int):
        calls.append("list")
        raise client_error(403, "AccessDenied")

    monkeypatch.setattr(s3, "list_objects_v2", denied)
    with pytest.raises(ClientError, match="AccessDenied"):
        storage.check_connection()
    assert calls == ["list"]


@pytest.mark.parametrize("operation", ["ListObjectsV2", "HeadObject", "DeleteObjects"])
def test_every_kind_of_call_is_retried(s3: FakeS3, operation: str):
    s3.objects = {"raw/a.json": b"a"}
    s3.conflicts[operation] = 1

    assert storage.list_keys("raw/") == {"raw/a.json"}
    assert storage.exists("raw/a.json")
    storage.delete_keys(["raw/a.json"])
    assert s3.objects == {}


def test_a_refused_delete_raises(s3: FakeS3):
    s3.objects = {"raw/a.json": b"a", "raw/b.json": b"b"}
    s3.refuse_delete = {"raw/b.json"}

    with pytest.raises(RuntimeError, match=r"Could not delete 1 keys: raw/b.json \(AccessDenied\)"):
        storage.delete_keys(["raw/a.json", "raw/b.json"])
    assert s3.objects == {"raw/b.json": b"b"}
