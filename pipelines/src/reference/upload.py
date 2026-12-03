"""Sends the reference data to remote storage: the served files and the dump archives."""

from common import storage
from common.pipeline_monitor import PipelineMonitor
from reference.core import paths


def report(message: str, monitor: PipelineMonitor | None) -> None:
    print(message)
    if monitor:
        monitor.log_info(message)


def run(
    dry_run: bool = True, verbose: bool = False, monitor: PipelineMonitor | None = None
) -> dict[str, str | int]:
    """Mirrors data/reference/ and adds the new dump archives. Raises on failure, returns stats.

    History is add-only: its archives exist nowhere upstream, so nothing remote is ever deleted.
    """
    verb = "[DRY-RUN] Would upload" if dry_run else "Uploaded"
    reference = storage.mirror_dir(
        paths.DERIVED, paths.REFERENCE_PREFIX, dry_run=dry_run, verbose=verbose
    )
    report(
        f"{verb} {reference.uploaded} reference files, {reference.deleted} stale deleted", monitor
    )
    history = storage.upload_new(
        paths.HISTORY,
        paths.HISTORY_PREFIX,
        refresh={paths.HISTORY_INDEX_KEY},
        dry_run=dry_run,
        verbose=verbose,
    )
    report(f"{verb} {history.uploaded} history files", monitor)
    return {
        "Reference files": reference.uploaded,
        "History files": history.uploaded,
        "Dry run": "yes" if dry_run else "no",
    }
