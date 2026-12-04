"""An in-memory stand-in for the boto3 S3 client, for tests that exercise common.storage."""

from datetime import datetime, timezone
from pathlib import Path

from botocore.exceptions import ClientError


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
