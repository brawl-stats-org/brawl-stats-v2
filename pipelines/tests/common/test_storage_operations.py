"""The storage operations end to end, against an in-memory bucket (no network)."""

import gzip
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from botocore.exceptions import ClientError

from common import storage


class FakeS3:
    """The subset of the boto3 S3 client that common.storage calls, over a dict.

    `fail_upload` and `fail_copy_to` make one upload or copy raise, to test recovery.
    """

    def __init__(self):
        self.objects: dict[str, bytes] = {}
        self.uploads: list[str] = []
        self.delete_calls: list[int] = []
        self.fail_upload: str | None = None
        self.fail_copy_to: str | None = None

    def list_objects_v2(self, Bucket: str, MaxKeys: int):
        return {"KeyCount": min(MaxKeys, len(self.objects))}

    def head_object(self, Bucket: str, Key: str):
        if Key not in self.objects:
            raise ClientError({"Error": {"Code": "404"}}, "HeadObject")
        return {}

    def get_paginator(self, operation: str):
        return self

    def paginate(self, Bucket: str, Prefix: str):
        stamp = datetime(2026, 12, 3, tzinfo=timezone.utc)
        yield {
            "Contents": [
                {"Key": key, "Size": len(data), "ETag": '"e"', "LastModified": stamp}
                for key, data in sorted(self.objects.items())
                if key.startswith(Prefix)
            ]
        }

    def upload_file(self, Filename: str, Bucket: str, Key: str):
        if Key == self.fail_upload:
            raise OSError(f"upload of {Key} failed")
        self.objects[Key] = Path(Filename).read_bytes()
        self.uploads.append(Key)

    def download_file(self, Bucket: str, Key: str, Filename: str):
        Path(Filename).write_bytes(self.objects[Key])

    def get_object(self, Bucket: str, Key: str):
        data = self.objects[Key]

        class Body:
            def read(self):
                return data

        return {"Body": Body()}

    def delete_objects(self, Bucket: str, Delete: dict):
        self.delete_calls.append(len(Delete["Objects"]))
        for obj in Delete["Objects"]:
            self.objects.pop(obj["Key"], None)

    def copy_object(self, Bucket: str, CopySource: dict, Key: str):
        if self.fail_copy_to and Key.startswith(self.fail_copy_to):
            raise OSError(f"copy to {Key} failed")
        self.objects[Key] = self.objects[CopySource["Key"]]


@pytest.fixture
def s3(monkeypatch: pytest.MonkeyPatch) -> FakeS3:
    fake = FakeS3()
    monkeypatch.setattr(storage, "_bucket", lambda: storage._Bucket(fake, "bucket"))
    return fake


def write_files(root: Path, files: dict[str, str]) -> Path:
    for name, content in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(content)
    return root


# --- Basic operations ---


def test_exists_is_false_on_404_and_true_otherwise(s3: FakeS3):
    s3.objects["a.json"] = b"{}"
    assert storage.exists("a.json")
    assert not storage.exists("missing.json")


def test_exists_raises_on_other_errors(s3: FakeS3, monkeypatch: pytest.MonkeyPatch):
    def denied(Bucket: str, Key: str):
        raise ClientError({"Error": {"Code": "403"}}, "HeadObject")

    monkeypatch.setattr(s3, "head_object", denied)
    with pytest.raises(ClientError):
        storage.exists("a.json")


def test_download_file_writes_the_key_and_reports_a_missing_one(s3: FakeS3, tmp_path: Path):
    s3.objects["raw/a.json"] = b'{"a": 1}'
    target = tmp_path / "nested" / "a.json"
    assert storage.download_file("raw/a.json", target)
    assert target.read_bytes() == b'{"a": 1}'
    assert not storage.download_file("raw/missing.json", tmp_path / "missing.json")


def test_read_gzip_json_decodes_and_returns_none_when_missing(s3: FakeS3):
    s3.objects["raw/b.json.gz"] = gzip.compress(json.dumps({"b": 2}).encode())
    assert storage.read_gzip_json("raw/b.json.gz") == {"b": 2}
    assert storage.read_gzip_json("raw/missing.json.gz") is None


def test_upload_file_refuses_a_missing_file(s3: FakeS3, tmp_path: Path):
    with pytest.raises(FileNotFoundError):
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
    storage.mirror_dir(root, "artifacts/", dry_run=True)
    storage.upload_new(root, "artifacts/", dry_run=True)
    storage.replace_with_backup(root, "artifacts/", dry_run=True)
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
    assert any(key.startswith("artifacts-backup-") for key in s3.objects)


def test_failed_upload_to_an_empty_prefix_raises_the_original_error(s3: FakeS3, tmp_path: Path):
    root = write_files(tmp_path, {"a.json": "new a"})
    s3.fail_upload = "artifacts/a.json"
    with pytest.raises(OSError, match="upload of artifacts/a.json failed"):
        storage.replace_with_backup(root, "artifacts/")
    assert s3.objects == {}


def test_check_connection_lists_one_key(s3: FakeS3):
    storage.check_connection()
