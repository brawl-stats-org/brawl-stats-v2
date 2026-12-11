"""Remote storage of the pipelines' data (Cloudflare R2 today).

Packages only see keys and local paths: nothing here exposes R2 or boto3, so moving to
another storage only changes this module. Keys mirror paths under `data/`
(`paths.remote_key`). The client is created on first use, never at import.

Every function raises on failure; logging and notifying are the caller's job.
"""

import base64
import gzip
import hashlib
import json
import os
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from functools import cache
from pathlib import Path
from typing import Any

from .paths import ENV

DELETE_BATCH = 1000
"""Most keys one delete call accepts."""

GZIPPED_JSON: dict[str, str] = {"ContentType": "application/json", "ContentEncoding": "gzip"}
"""Headers of a gzipped JSON file served as JSON: a browser decompresses it on its own, and
the storage's CDN decompresses it for a client that does not accept gzip."""

RETRY_DELAYS = (1, 2, 4)
"""Seconds waited before each retry of a call the storage failed transiently (`_retry`)."""


@dataclass(frozen=True)
class RemoteFile:
    key: str
    size: int
    etag: str
    last_modified: datetime


@dataclass(frozen=True)
class SyncResult:
    uploaded: int
    deleted: int = 0
    unchanged: int = 0
    """Files skipped because the remote copy has the same content."""


@dataclass(frozen=True)
class _Bucket:
    client: Any
    name: str


@cache
def _bucket() -> _Bucket:
    import boto3
    from botocore.config import Config
    from dotenv import load_dotenv

    load_dotenv(ENV)
    client = boto3.client(
        "s3",
        endpoint_url=os.getenv("R2_ENDPOINT"),
        aws_access_key_id=os.getenv("R2_ACCESS_KEY_ID"),
        aws_secret_access_key=os.getenv("R2_SECRET_ACCESS_KEY"),
        # Fail fast when R2 is unreachable (boto defaults: 60s timeouts + legacy retries)
        config=Config(
            connect_timeout=5,
            read_timeout=30,
            retries={"max_attempts": 3, "mode": "standard"},
        ),
    )
    return _Bucket(client, os.getenv("R2_BUCKET_NAME", ""))


def _is_transient(error: Exception) -> bool:
    """Whether the storage may accept the same call if it is sent again: a conflict (409),
    throttling (429) or a server error (5xx). R2 answered a 409 to one copy of an artifact
    upload, and an InternalError to one delete, out of about 23,000 calls (#153)."""
    from botocore.exceptions import ClientError

    if not isinstance(error, ClientError):
        return False
    status = error.response.get("ResponseMetadata", {}).get("HTTPStatusCode", 0)
    code = error.response.get("Error", {}).get("Code")
    return status in (409, 429) or status >= 500 or code in ("Conflict", "InternalError")


def _retry[T](call: Callable[..., T], *args, **kwargs) -> T:
    """`call(*args, **kwargs)`, sent again after each of `RETRY_DELAYS` while it fails
    transiently.

    boto3 already retries server errors and throttling a few times (the client's
    `retries`), not a 409; this also covers what is left when boto3 gives up.
    """
    for delay in RETRY_DELAYS:
        try:
            return call(*args, **kwargs)
        except Exception as error:
            if not _is_transient(error):
                raise
            time.sleep(delay)
    return call(*args, **kwargs)


# --- Basic operations ---


def check_connection() -> None:
    """Raises if the storage is unreachable or the credentials are refused.

    Lists one key rather than calling head_bucket: bucket-scoped tokens are known to
    allow listing, head_bucket isn't guaranteed.
    """
    bucket = _bucket()
    _retry(bucket.client.list_objects_v2, Bucket=bucket.name, MaxKeys=1)


def remote_etag(key: str) -> str | None:
    """The ETag of `key` (its MD5 when uploaded by `upload_file`), None if it does not exist."""
    from botocore.exceptions import ClientError

    bucket = _bucket()
    try:
        head = _retry(bucket.client.head_object, Bucket=bucket.name, Key=key)
    except ClientError as e:
        if e.response.get("Error", {}).get("Code") in ("404", "NoSuchKey", "NotFound"):
            return None
        raise
    return head["ETag"].strip('"')


def exists(key: str) -> bool:
    return remote_etag(key) is not None


def list_files(prefix: str = "") -> list[RemoteFile]:
    """Every file under `prefix` (the whole storage by default)."""
    bucket = _bucket()

    def list_all() -> list[RemoteFile]:
        pages = bucket.client.get_paginator("list_objects_v2").paginate(
            Bucket=bucket.name, Prefix=prefix
        )
        return [
            RemoteFile(
                key=obj["Key"],
                size=obj["Size"],
                etag=obj["ETag"].strip('"'),
                last_modified=obj["LastModified"],
            )
            for page in pages
            for obj in page.get("Contents", [])
        ]

    return _retry(list_all)


def list_keys(prefix: str) -> set[str]:
    return {file.key for file in list_files(prefix)}


def file_md5(path: Path) -> str:
    """The MD5 of a local file, in hex: the ETag the storage gives it once uploaded."""
    return hashlib.md5(path.read_bytes()).hexdigest()


def upload_file(
    path: Path, key: str, verbose: bool = False, headers: Mapping[str, str] | None = None
) -> None:
    """Uploads `path` to `key`, overwriting it. Raises FileNotFoundError if `path` is missing.

    One PUT with the body's MD5 (`Content-MD5`): the storage checks it on arrival and refuses
    a body damaged on the way, so a stored file is always the local one. The ETag of a file
    uploaded in one PUT is that MD5, which `mirror_dir` compares to skip unchanged files.
    `headers` are the object's headers as the storage serves them (`GZIPPED_JSON`).
    """
    if not path.is_file():
        raise FileNotFoundError(f"Local file not found: {path}")
    if verbose:
        print(f"Uploading {path} → {key}")
    body = path.read_bytes()
    md5 = base64.b64encode(hashlib.md5(body).digest()).decode()
    bucket = _bucket()
    _retry(
        bucket.client.put_object,
        Bucket=bucket.name,
        Key=key,
        Body=body,
        ContentMD5=md5,
        **(headers or {}),
    )


def download_file(key: str, path: Path, verbose: bool = False) -> bool:
    """Downloads `key` to `path`. Returns False if `key` does not exist."""
    if not exists(key):
        if verbose:
            print(f"File not found in storage: {key}")
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    if verbose:
        print(f"Downloading {key} → {path}")
    bucket = _bucket()
    _retry(bucket.client.download_file, bucket.name, key, str(path))
    return True


def read_gzip_json(key: str, verbose: bool = False) -> dict | list | None:
    """Downloads and parses a gzipped JSON file. Returns None if `key` does not exist."""
    if not exists(key):
        if verbose:
            print(f"File not found in storage: {key}")
        return None
    if verbose:
        print(f"Downloading {key}")
    bucket = _bucket()
    response = _retry(bucket.client.get_object, Bucket=bucket.name, Key=key)
    body = response["Body"].read()
    return json.loads(gzip.decompress(body).decode("utf-8"))


def delete_keys(keys: Iterable[str]) -> None:
    """Deletes `keys`, in batches. Raises if the storage refused any of them: a batch
    delete answers success even when some keys failed, and lists them in `Errors`."""
    bucket = _bucket()
    keys = list(keys)
    for i in range(0, len(keys), DELETE_BATCH):
        objects = [{"Key": key} for key in keys[i : i + DELETE_BATCH]]
        response = _retry(
            bucket.client.delete_objects, Bucket=bucket.name, Delete={"Objects": objects}
        )
        if errors := (response or {}).get("Errors"):
            failed = ", ".join(f"{e.get('Key')} ({e.get('Code')})" for e in errors)
            raise RuntimeError(f"Could not delete {len(errors)} keys: {failed}")


# --- Syncing a local directory ---


def local_keys(root: Path, prefix: str) -> dict[str, Path]:
    """Maps every file under `root` to its key: `prefix` + its path relative to `root`."""
    return {
        f"{prefix}{path.relative_to(root).as_posix()}": path
        for path in root.rglob("*")
        if path.is_file()
    }


def _local_keys_or_raise(root: Path, prefix: str) -> dict[str, Path]:
    files = local_keys(root, prefix) if root.is_dir() else {}
    if not files:
        raise FileNotFoundError(f"Nothing to upload: {root} is missing or empty")
    return files


def keys_to_upload_new(local: set[str], remote: set[str], refresh: set[str]) -> list[str]:
    """The local keys missing remotely, plus the `refresh` ones, which always go and go last."""
    return sorted(
        (key for key in local if key not in remote or key in refresh),
        key=lambda key: (key in refresh, key),
    )


def upload_order(keys: Iterable[str], first: Iterable[str] = ()) -> list[str]:
    """`keys` in upload order: the ones of `first` in their order, then the others sorted."""
    keys = set(keys)
    head = [key for key in first if key in keys]
    return head + sorted(keys - set(head))


def mirror_dir(
    root: Path,
    prefix: str,
    *,
    first: Iterable[str] = (),
    headers: Mapping[str, str] | None = None,
    dry_run: bool = False,
    verbose: bool = False,
) -> SyncResult:
    """Makes `prefix` an exact copy of `root`: uploads every file, then deletes keys gone locally.

    Uploading before deleting means no moment where a file present locally is missing
    remotely, and each upload replaces one file at once: a reader always finds a complete
    set, each file either its old or its new version. If an upload fails, the files sent
    before it are new, the others old, and nothing is deleted. `first` lists keys to send
    before the others (a file the others refer to).

    A file whose remote copy has the same content (its MD5 equals the remote ETag) is not
    sent again: a deterministic build re-uploads only what changed. `headers` go with every
    upload; they are not compared, so changing them alone re-sends nothing.
    """
    files = _local_keys_or_raise(root, prefix)
    remote = {file.key: file.etag for file in list_files(prefix)}
    stale = sorted(set(remote) - set(files))
    changed = [key for key in upload_order(files, first) if remote.get(key) != file_md5(files[key])]
    if not dry_run:
        for key in changed:
            upload_file(files[key], key, verbose, headers)
        delete_keys(stale)
    return SyncResult(
        uploaded=len(changed), deleted=len(stale), unchanged=len(files) - len(changed)
    )


def upload_new(
    root: Path,
    prefix: str,
    *,
    refresh: Iterable[str] = (),
    dry_run: bool = False,
    verbose: bool = False,
) -> SyncResult:
    """Uploads the files of `root` missing under `prefix`. Add-only: never deletes.

    For files that never change once written. `refresh` lists keys that do change (an
    index, say): they are always uploaded, and last, so they never point to a file not
    uploaded yet.
    """
    files = _local_keys_or_raise(root, prefix)
    to_upload = keys_to_upload_new(set(files), list_keys(prefix), set(refresh))
    if not dry_run:
        for key in to_upload:
            upload_file(files[key], key, verbose)
    return SyncResult(uploaded=len(to_upload))
