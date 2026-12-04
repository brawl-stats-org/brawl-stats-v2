"""Fixtures shared by every test folder."""

import pytest
from fake_s3 import BUCKET, FakeS3

from common import storage


@pytest.fixture
def s3(monkeypatch: pytest.MonkeyPatch) -> FakeS3:
    fake = FakeS3()
    monkeypatch.setattr(storage, "_bucket", lambda: storage._Bucket(fake, BUCKET))
    return fake
