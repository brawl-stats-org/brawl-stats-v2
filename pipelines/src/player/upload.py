"""Sends the player data to remote storage: today's raw files and the artifacts."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

from common import paths as common_paths
from common import storage
from common.pipeline_monitor import PipelineMonitor

from . import paths


def upload_raw_file(
    path: Path, dry_run: bool, verbose: bool, monitor: PipelineMonitor | None
) -> None:
    """Uploads one raw file to the key that mirrors its path, overwriting the remote copy."""
    key = common_paths.remote_key(path)
    if not path.is_file():
        raise FileNotFoundError(f"Raw file not found: {path}")
    if dry_run:
        print(f"[DRY-RUN] Would upload {path} → {key}")
        return
    storage.upload_file(path, key, verbose)
    print(f"Uploaded {key}")
    if monitor:
        monitor.log_info(f"Uploaded {key}")


def catch_up_raw_file(
    path: Path, dry_run: bool, verbose: bool, monitor: PipelineMonitor | None
) -> bool:
    """Uploads a past day's raw file if the remote copy differs from it. Returns whether it did.

    Each run uploads only the file of its own day. If the last run of a day fails its upload,
    the runs of the next day would never send that day's final version: the first of them
    does, here. A file missing locally (a rebuilt VM) is left alone.
    """
    if not path.is_file():
        return False
    if storage.remote_etag(common_paths.remote_key(path)) == storage.file_md5(path):
        return False
    upload_raw_file(path, dry_run, verbose, monitor)
    return True


def upload_artifacts(dry_run: bool, verbose: bool, monitor: PipelineMonitor | None) -> int:
    """Makes the remote artifacts a copy of data/artifacts/ (`storage.mirror_dir`).

    Every artifact is a `.json.gz`, served as JSON (`storage.GZIPPED_JSON`): a browser
    downloads it compressed and decompresses it on its own. `names.json.gz` goes first: if
    the upload stops halfway, the names table already has every id the files sent after it
    use.
    """
    prefix = common_paths.remote_prefix(paths.ARTIFACTS)
    result = storage.mirror_dir(
        paths.ARTIFACTS,
        prefix,
        first=[f"{prefix}names.json.gz"],
        headers=storage.GZIPPED_JSON,
        dry_run=dry_run,
        verbose=verbose,
    )
    message = (
        f"{'[DRY-RUN] Would upload' if dry_run else 'Uploaded'} {result.uploaded} artifact files"
        f" ({result.unchanged} unchanged), {'would delete' if dry_run else 'deleted'} {result.deleted}"
    )
    print(message)
    if monitor:
        monitor.log_info(message)
    return result.uploaded


def run(
    battlelogs: bool,
    snapshots: bool,
    artifacts: bool,
    dry_run: bool = True,
    verbose: bool = False,
    monitor: PipelineMonitor | None = None,
) -> dict[str, str | int]:
    """Uploads the selected data. Dry run unless told otherwise. Raises on failure, returns stats.

    Raw files: today's file (UTC), the one fetch just wrote, and yesterday's if its remote
    copy is not the final version (`catch_up_raw_file`).
    """
    now = datetime.now(timezone.utc)
    today, yesterday = paths.utc_day(now), paths.utc_day(now - timedelta(days=1))
    kinds = [
        kind
        for kind, selected in (
            (paths.battlelogs_file, battlelogs),
            (paths.snapshots_file, snapshots),
        )
        if selected
    ]
    sent = 0
    for file_of in kinds:
        upload_raw_file(file_of(today), dry_run, verbose, monitor)
        sent += 1 + catch_up_raw_file(file_of(yesterday), dry_run, verbose, monitor)
    artifact_count = upload_artifacts(dry_run, verbose, monitor) if artifacts else 0

    return {
        "Raw files": sent,
        "Artifact files": artifact_count,
        "Dry run": "yes" if dry_run else "no",
    }
