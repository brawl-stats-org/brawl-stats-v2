"""The dump version the reference tests run on, the same locally and in CI.

Bumping `TEST_RUN` is its own PR, with regenerated goldens (regenerate_golden.py).
"""

import json
import os
import shutil
from pathlib import Path

from common.paths import ENV
from reference.core import paths
from reference.fetch.history import checkout, download

TEST_RUN = "2026-11-13T151935Z"
"""A run of R2's history (add-only, so it never changes)."""


class NoPinnedDump(Exception):
    """The pinned dump is not on disk and cannot be downloaded (no remote credentials)."""


def has_run(history: Path, run_name: str) -> bool:
    index = history / "index.json"
    return index.exists() and any(
        run["run"] == run_name for run in json.loads(index.read_text(encoding="utf-8"))["runs"]
    )


def pinned_dump() -> Path:
    """The pinned dump's directory, rebuilt on first use from the local history, or from
    remote storage when the local one lacks the run."""
    out = paths.TEST / TEST_RUN
    if out.exists():
        return out
    history = paths.HISTORY
    if not has_run(history, TEST_RUN):
        from dotenv import load_dotenv

        load_dotenv(ENV)
        if not os.getenv("R2_ENDPOINT"):
            raise NoPinnedDump(f"no {out} and no remote credentials to download run {TEST_RUN}")
        history = paths.TEST / "history"
        download(history)
    partial = out.with_name(f"{out.name}.partial")
    shutil.rmtree(partial, ignore_errors=True)
    checkout(history, TEST_RUN, partial)
    partial.rename(out)
    return out
