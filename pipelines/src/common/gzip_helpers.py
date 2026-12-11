import os
import gzip
import json
from pathlib import Path

from zlib_ng import gzip_ng


def compress_deterministic(data: bytes) -> bytes:
    """`data` gzipped, the same bytes for the same data on every machine we run on.

    The bytes of a gzip file depend on two things besides the data. The header holds a
    modification time: set to 0 here. And the compressor itself: Python's `gzip` uses the
    zlib its build was linked with, and two builds compress differently (Fedora's zlib-ng
    and Ubuntu's zlib 1.3.2 give different bytes for the same file, both valid). So this
    uses the `zlib-ng` package instead, whose compressor is built into its wheel and pinned
    in `uv.lock`: checked to give identical bytes on Fedora and Ubuntu, x86_64 (2026-12-11).

    Not checked on another architecture (ARM, Apple Silicon): the compressor has code paths
    per CPU. Before relying on it there, compare the bytes of one file with an x86_64
    machine (`docs/player/artifacts.md`, "Encoding"). Bumping `zlib-ng` in `uv.lock` may
    change the bytes too: every artifact is then uploaded once more, nothing else.
    """
    return gzip_ng.compress(data, compresslevel=9, mtime=0)


def write_gzip_json(local_path: str | Path, data: dict | list, verbose: bool = False):
    """Write data to gzipped JSON file

    Args:
        local_path: Local file path (should end with .json.gz)
        data: Dict or list to serialize
        verbose: Print write progress
    """
    # Create parent directory if needed
    Path(local_path).parent.mkdir(parents=True, exist_ok=True)

    if verbose:
        print(f"Writing {local_path}")

    json_str = json.dumps(data, separators=(",", ":"))
    with gzip.open(local_path, "wt", encoding="utf-8") as f:
        f.write(json_str)


def read_gzip_json(local_path: str | Path, verbose: bool = False) -> dict | list | None:
    """Read gzipped JSON file from local disk

    Args:
        local_path: Local file path
        verbose: Print read progress

    Returns:
        Parsed JSON, or None if file doesn't exist
    """
    if not os.path.exists(local_path):
        if verbose:
            print(f"Local file not found: {local_path}")
        return None

    if verbose:
        print(f"Reading {local_path}")

    with gzip.open(local_path, "rt", encoding="utf-8") as f:
        return json.load(f)
