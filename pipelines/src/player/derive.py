"""Builds the player artifacts (`data/artifacts/`) from the raw battlelogs and snapshots."""

import gzip
import json
import os
import time
from collections.abc import Iterator
from datetime import date, datetime, timedelta
from pathlib import Path

from common.gzip_helpers import compress_deterministic
from common.mem_profiling import StageProfiler
from common.pipeline_monitor import PipelineMonitor

from . import paths
from .battles.merge import merge_battles
from .battles.names import register_names
from .battles.parse import day_of, month_of, parse_battle
from .battles.tables import month_tables
from .columnar import lengths_match
from .names import NameRegistry
from .snapshots import accounts as snapshot_accounts
from .snapshots import history as snapshot_history
from .snapshots.names import register_names as register_snapshot_names

BATTLELOGS = "[BATTLELOGS]"
SNAPSHOTS = "[SNAPSHOTS]"


def raw_files(directory: Path) -> list[str]:
    """Every `.json.gz` file of `directory`, sorted (by date, since files are named by day)."""
    return sorted(
        os.path.join(directory, f) for f in os.listdir(directory) if f.endswith(".json.gz")
    )


def read_gzip_json_file(file_path: str) -> dict:
    """One raw file (a path from `raw_files`), parsed."""
    with gzip.open(file_path, "rt", encoding="utf-8") as f:
        return json.load(f)


def warn_stage_skipped(monitor: PipelineMonitor | None, stage: str, reason: str):
    """Report a skipped stage without failing the run (existing artifacts are left as-is)"""
    message = f"Script: player derive\n{stage} skipped: {reason}"
    if monitor:
        monitor.notify_warning("Artifact Stage Skipped", message)
    else:
        print(f"WARNING: {message}")


def write_artifact(path: Path, text: str) -> None:
    """An artifact file, `.json.gz`: its JSON gzipped, the same bytes on every machine
    (`compress_deterministic`), so an unchanged artifact is never uploaded again."""
    path.write_bytes(compress_deterministic(text.encode("utf-8")))


def write_json(path: Path, data) -> None:
    """Compact JSON (decision record 0003, section 6), non-ASCII names kept as is, gzipped."""
    write_artifact(path, json.dumps(data, separators=(",", ":"), ensure_ascii=False))


def file_day(file_path: str) -> date:
    """The day a raw file is named after (`YYYY-MM-DD.json.gz`)."""
    return date.fromisoformat(Path(file_path).name[:10])


def battle_months(file_paths: list[str]) -> dict[str, list[str]]:
    """Every month the raw files can hold battles of, in order, with the files that can.

    Picked by file name alone: the file of day D holds battles from day
    D - `paths.BATTLELOG_MAX_LAG_DAYS` to day D (fetch keeps only recent battles), so a
    month is in its own files and the first days of the next month. `month_copies` stops
    with an error if a file breaks this.
    """
    months: dict[str, list[str]] = {}
    for file_path in file_paths:
        day = file_day(file_path)
        lags = range(paths.BATTLELOG_MAX_LAG_DAYS + 1)
        for month in sorted({(day - timedelta(days=lag)).strftime("%Y-%m") for lag in lags}):
            months.setdefault(month, []).append(file_path)
    return dict(sorted(months.items()))


def month_copies(file_paths: list[str], month: str) -> Iterator[dict]:
    """Every copy of the month's battles, earliest first as `merge` needs: files by date,
    then owners by tag.

    Raises if a file holds a battle older than the window `battle_months` relies on: that
    battle's month would be missing some of its copies.
    """
    for file_path in file_paths:
        oldest = file_day(file_path) - timedelta(days=paths.BATTLELOG_MAX_LAG_DAYS)
        battlelogs = read_gzip_json_file(file_path)
        for owner in sorted(battlelogs):
            for item in battlelogs[owner].get("items", []):
                battle_time = item["battleTime"]
                if day_of(battle_time) < oldest:
                    raise ValueError(
                        f"{file_path}: battle at {battle_time} is older than the "
                        f"{paths.BATTLELOG_MAX_LAG_DAYS}-day battlelog window"
                    )
                if month_of(battle_time) == month:
                    yield parse_battle(item, owner)


def gen_battle_artifacts(
    out_dir: Path,
    tracked_tags: set[str],
    registry: NameRegistry,
    verbose: bool = False,
    monitor: PipelineMonitor | None = None,
):
    """Generate `battles/{YYYY-MM}.json`, and add the battles' ids and names to `registry`.

    One month at a time, so memory is bounded by the biggest month, not by the whole
    history: each month reads only the raw files that hold its battles.
    """
    if monitor:
        monitor.log_info("Starting battle artifacts generation")

    t0 = time.perf_counter()
    file_paths = raw_files(paths.RAW_BATTLELOGS)
    if not file_paths:
        warn_stage_skipped(
            monitor, "Battles", f"no battlelog files found in {paths.RAW_BATTLELOGS}"
        )
        return

    battles_dir = out_dir / "battles"
    battles_dir.mkdir(parents=True, exist_ok=True)
    for month, month_files in battle_months(file_paths).items():
        battles = merge_battles(month_copies(month_files, month))
        if not battles:  # a month only reached through the window, with no battle in it
            continue
        for battle in battles:
            register_names(battle, registry)
        tables = month_tables(battles, tracked_tags)

        message = f"Battles validation failed: column length mismatch in {month}"
        if monitor:
            monitor.validate_or_abort(lengths_match(tables), message, "Battles Generation")
        elif not lengths_match(tables):
            raise RuntimeError(message)

        write_json(battles_dir / f"{month}.json.gz", tables)
        if verbose:
            print(f"{BATTLELOGS} {month}: {len(battles)} battles from {len(month_files)} files")

    print(f"{BATTLELOGS} Battle artifacts generated in {time.perf_counter() - t0:.2f} seconds")


def gen_snapshot_artifacts(
    out_dir: Path,
    registry: NameRegistry,
    verbose: bool = False,
    monitor: PipelineMonitor | None = None,
) -> set[str]:
    """Generate `accounts.json` and `players/{TAG}.json`, and add the snapshots' ids and
    names to `registry`. Each raw snapshot file is read once.

    Returns the tracked players: every player of the raw snapshots. Derive builds from what
    is in `data/raw/`, never from the fetch settings, so a player added to the tracked list
    counts from their first snapshot on, for battles collected before it too.
    """
    if monitor:
        monitor.log_info("Starting snapshot artifacts generation")

    t0 = time.perf_counter()
    file_paths = raw_files(paths.RAW_SNAPSHOTS)
    if not file_paths:
        warn_stage_skipped(
            monitor, "Snapshots", f"no snapshot files found in {paths.RAW_SNAPSHOTS}"
        )
        return set()

    histories: dict[str, dict] = {}
    accounts = snapshot_accounts.new_accounts()
    for file_path in file_paths:
        raw = read_gzip_json_file(file_path)
        snapshot_time = int(datetime.fromisoformat(raw["timestamp"]).timestamp())
        seen = set()  # a player twice in one file counts once (the first)
        for player in raw["players"]:
            tag = player["tag"]
            if tag in seen:
                continue
            seen.add(tag)
            if tag not in histories:
                histories[tag] = snapshot_history.new_history(tag)
            snapshot_history.add_snapshot(histories[tag], snapshot_time, player)
            snapshot_accounts.add_snapshot(accounts, snapshot_time, player)
            register_snapshot_names(player, snapshot_time, registry)

    accounts_data = snapshot_accounts.accounts_file(accounts)
    message = "Snapshots validation failed: column length mismatch in accounts.json.gz"
    if monitor:
        monitor.validate_or_abort(lengths_match(accounts_data), message, "Snapshots Generation")
    elif not lengths_match(accounts_data):
        raise RuntimeError(message)

    write_json(out_dir / "accounts.json.gz", accounts_data)
    players_dir = out_dir / "players"
    players_dir.mkdir(parents=True, exist_ok=True)
    for tag, history in sorted(histories.items()):
        write_json(
            players_dir / f"{tag.lstrip('#')}.json.gz", snapshot_history.player_file(history)
        )

    if verbose:
        print(f"{SNAPSHOTS} {len(file_paths)} files, {len(histories)} players")
    print(f"{SNAPSHOTS} Snapshot artifacts generated in {time.perf_counter() - t0:.2f} seconds")
    return set(histories)


def gen_names_artifact(
    out_dir: Path, registry: NameRegistry, monitor: PipelineMonitor | None = None
):
    """Write `names.json.gz` from what the stages added to `registry`. Skipped when they
    added nothing (no raw data), leaving the old file in place like the other stages."""
    if not registry.kinds:
        warn_stage_skipped(monitor, "Names", "no ids found in the raw data")
        return
    write_artifact(out_dir / "names.json.gz", registry.to_json())


def run(
    out_dir: Path = paths.ARTIFACTS, verbose: bool = False, monitor: PipelineMonitor | None = None
) -> dict[str, str]:
    """Builds every player artifact into `out_dir`. Raises on failure, returns stats.

    A stage with no raw input is skipped with a warning, leaving its old artifact in place.
    """
    profiler = StageProfiler(monitor)
    t0 = time.perf_counter()
    out_dir.mkdir(parents=True, exist_ok=True)

    registry = NameRegistry()
    with profiler.stage("snapshots"):
        tracked_tags = gen_snapshot_artifacts(out_dir, registry, verbose=verbose, monitor=monitor)
    if verbose:
        print(f"{BATTLELOGS} {len(tracked_tags)} tracked players in the raw snapshots")
    with profiler.stage("battles"):
        gen_battle_artifacts(out_dir, tracked_tags, registry, verbose=verbose, monitor=monitor)
    with profiler.stage("names"):
        gen_names_artifact(out_dir, registry, monitor=monitor)

    duration = time.perf_counter() - t0
    print(f"\n=> Artifacts generation complete in {duration:.2f}s")
    profiler.report()

    stats = {"Duration": f"{duration:.2f}s"}
    if profiler.peak_mb is not None:
        stats["Peak RAM"] = f"{profiler.peak_mb:.1f} MB"
    return stats
