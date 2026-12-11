"""An in-memory stand-in for the boto3 S3 client, for tests that exercise common.storage."""

import base64
import hashlib
from datetime import datetime, timezone
from pathlib import Path

from botocore.exceptions import ClientError


BUCKET = "bucket"
"""The only bucket the fake holds: a call naming another one fails, like a missing bucket."""

STAMP = datetime(2026, 12, 3, tzinfo=timezone.utc)
"""LastModified of every object."""


def md5(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()


def _check_bucket(name: str) -> None:
    if name != BUCKET:
        raise ClientError({"Error": {"Code": "NoSuchBucket"}}, "Bucket")


class FakeS3:
    """The subset of the boto3 S3 client that common.storage calls, over a dict.

    `fail_upload` makes one upload raise, to test recovery. `damage_uploads` changes the
    bytes of every upload on the way, like a corrupted transfer.
    `missing_code` is the error code a missing key raises (R2 and S3 differ).
    `conflicts` maps an operation name to how many of its next calls answer a 409, like the
    transient conflict R2 once answered (#153). `refuse_delete` lists keys a batch delete
    reports in `Errors` instead of deleting them.
    """

    def __init__(self):
        self.objects: dict[str, bytes] = {}
        self.uploads: list[str] = []
        self.delete_calls: list[int] = []
        self.fail_upload: str | None = None
        self.missing_code = "404"
        self.conflicts: dict[str, int] = {}
        self.calls: list[str] = []
        self.refuse_delete: set[str] = set()
        self.damage_uploads = False
        self.headers: dict[str, dict] = {}

    def _call(self, operation: str) -> None:
        self.calls.append(operation)
        if self.conflicts.get(operation, 0) > 0:
            self.conflicts[operation] -= 1
            raise ClientError(
                {"Error": {"Code": "Conflict"}, "ResponseMetadata": {"HTTPStatusCode": 409}},
                operation,
            )

    def list_objects_v2(self, Bucket: str, MaxKeys: int):
        _check_bucket(Bucket)
        return {"KeyCount": min(MaxKeys, len(self.objects))}

    def head_object(self, Bucket: str, Key: str):
        _check_bucket(Bucket)
        self._call("HeadObject")
        if Key not in self.objects:
            raise ClientError({"Error": {"Code": self.missing_code}}, "HeadObject")
        return {"ETag": f'"{md5(self.objects[Key])}"', **self.headers.get(Key, {})}

    def get_paginator(self, operation: str):
        return self

    def paginate(self, Bucket: str, Prefix: str):
        _check_bucket(Bucket)
        self._call("ListObjectsV2")
        contents = [
            {"Key": key, "Size": len(data), "ETag": f'"{md5(data)}"', "LastModified": STAMP}
            for key, data in sorted(self.objects.items())
            if key.startswith(Prefix)
        ]
        # Like S3: a page with no object has no Contents at all.
        yield {"Contents": contents} if contents else {"KeyCount": 0}

    def put_object(self, Bucket: str, Key: str, Body: bytes, ContentMD5: str, **headers):
        """Like S3: refuses a body whose MD5 is not `ContentMD5` (BadDigest, 400)."""
        _check_bucket(Bucket)
        self._call("PutObject")
        if Key == self.fail_upload:
            raise OSError(f"upload of {Key} failed")
        if self.damage_uploads:
            Body = Body + b" "
        if base64.b64encode(hashlib.md5(Body).digest()).decode() != ContentMD5:
            raise ClientError(
                {"Error": {"Code": "BadDigest"}, "ResponseMetadata": {"HTTPStatusCode": 400}},
                "PutObject",
            )
        self.objects[Key] = Body
        self.headers[Key] = headers
        self.uploads.append(Key)

    def download_file(self, Bucket: str, Key: str, Filename: str):
        _check_bucket(Bucket)
        Path(Filename).write_bytes(self.objects[Key])

    def get_object(self, Bucket: str, Key: str):
        _check_bucket(Bucket)
        data = self.objects[Key]

        class Body:
            def read(self):
                return data

        return {"Body": Body()}

    def delete_objects(self, Bucket: str, Delete: dict):
        _check_bucket(Bucket)
        self._call("DeleteObjects")
        self.delete_calls.append(len(Delete["Objects"]))
        errors = []
        for obj in Delete["Objects"]:
            if obj["Key"] in self.refuse_delete:
                errors.append({"Key": obj["Key"], "Code": "AccessDenied"})
            else:
                self.objects.pop(obj["Key"], None)
        return {"Errors": errors} if errors else {}

    def copy_object(self, Bucket: str, CopySource: dict, Key: str):
        _check_bucket(Bucket)
        _check_bucket(CopySource["Bucket"])
        self._call("CopyObject")
        self.objects[Key] = self.objects[CopySource["Key"]]
