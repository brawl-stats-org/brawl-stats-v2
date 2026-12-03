"""Archive of every dump version: data/history/<run>/<file>.gz, listed in index.json.

BrawlAPI only serves the current dump, so a version not archived here is lost.
Write order for crash safety: see docs/reference/workflow/fetch-history.md.
"""

import gzip
import json
from pathlib import Path

from reference.core.store import write_atomic


class History:
    """The archive index, plus this run's entry once something gets archived."""

    def __init__(self, root: Path, run_name: str):
        self.root = root
        self.index_path = root / "index.json"
        self.run_name = run_name
        self.index = (
            json.loads(self.index_path.read_text(encoding="utf-8"))
            if self.index_path.exists()
            else {"runs": []}
        )
        self.known = {label for run in self.index["runs"] for label in run["files"]}
        self.archived: list[str] = []
        self.generated_at: set[str] = set()
        self._entry: dict | None = None

    def needs_archive(self, label: str, changed: bool) -> bool:
        """A file that moved, or one no earlier run archived."""
        return changed or label not in self.known

    def archive(self, label: str, data: bytes) -> None:
        """Writes the gzipped copy, then the index that lists it."""
        # mtime=0: identical bytes must give identical archives.
        write_atomic(self.root / self.run_name / f"{label}.gz", gzip.compress(data, mtime=0))
        self.archived.append(label)
        if self._entry is None:
            self._entry = {"run": self.run_name, "generatedAt": [], "files": []}
            self.index["runs"].append(self._entry)
        self.write_index()

    def write_index(self) -> None:
        if self._entry is None:
            return
        self._entry["files"] = sorted(self.archived)
        self._entry["generatedAt"] = sorted(self.generated_at)
        write_atomic(self.index_path, json.dumps(self.index, indent=2).encode("utf-8"))


def files_at(index: dict, run_name: str) -> dict[str, str]:
    """For each file, the run holding its version as of `run_name`: the latest run at or
    before it that archived the file. Raises ValueError if `run_name` is not in the index.

    The index records additions and changes, never removals: a file dropped from the dump
    still appears in every later version.
    """
    files: dict[str, str] = {}
    for run in sorted(index["runs"], key=lambda r: r["run"]):
        for label in run["files"]:
            files[label] = run["run"]
        if run["run"] == run_name:
            break
    else:
        raise ValueError(f"unknown run {run_name!r}")
    return files


def download(dest: Path) -> int:
    """Copies the whole history from remote storage into `dest`. Returns the number of files."""
    from common import storage
    from reference.core import paths

    keys = storage.list_keys(paths.HISTORY_PREFIX)
    for key in keys:
        storage.download_file(key, dest / key.removeprefix(paths.HISTORY_PREFIX))
    return len(keys)


def checkout(root: Path, run_name: str, out: Path) -> int:
    """Rebuilds the dump as of `run_name` from the history at `root` into `out`, with the
    layout of data/raw/brawlify/. Returns the number of files written."""
    index = json.loads((root / "index.json").read_text(encoding="utf-8"))
    files = files_at(index, run_name)
    for label, source in files.items():
        write_atomic(out / label, gzip.decompress((root / source / f"{label}.gz").read_bytes()))
    return len(files)
