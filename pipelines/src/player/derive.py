"""Builds the player artifacts (`data/artifacts/`) from the raw battlelogs and snapshots."""

import gzip
import json
import os
import time
from collections.abc import Iterator
from datetime import date, datetime, timedelta
from pathlib import Path

from common.mem_profiling import StageProfiler
from common.pipeline_monitor import PipelineMonitor

from . import paths
from .battles.merge import merge_battles
from .battles.names import register_names
from .battles.parse import day_of, month_of, parse_battle
from .battles.tables import month_tables
from .columnar import lengths_match
from .brawl_account_columnar import BrawlAccountColumnar
from .brawl_battlelog import BattleLog
from .brawl_battlelog_columnar import BattleLogColumnar
from .brawl_battlelog_duels_detail import BattleLogDuelsDetail
from .brawl_snapshot_detail import PlayerSnapshotDetail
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
    """Read a gzip-compressed JSON file and return its contents as a dictionary"""
    if not file_path.endswith(".json.gz"):
        raise ValueError("File must be a .json.gz file")
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File not found: {file_path}")
    with gzip.open(file_path, "rt", encoding="utf-8") as f:
        return json.load(f)


def warn_stage_skipped(monitor: PipelineMonitor | None, stage: str, reason: str):
    """Report a skipped stage without failing the run (existing artifacts are left as-is)"""
    message = f"Script: player derive\n{stage} skipped: {reason}"
    if monitor:
        monitor.notify_warning("Artifact Stage Skipped", message)
    else:
        print(f"WARNING: {message}")


def gen_battlelog_core_artifact(
    out_dir: Path,
    tracked_tags: set[str],
    verbose: bool = False,
    monitor: PipelineMonitor | None = None,
) -> BattleLog | None:
    """Generate battlelog core artifact by loading and merging all available battlelog files

    Memory optimized: converts one file at a time to columnar, merges columnar chunks

    Returns:
        BattleLog of duels battles only (input for gen_battlelog_duels_detail_artifact),
        or None if the stage was skipped (no raw battlelogs)
    """
    if monitor:
        monitor.log_info("Starting battlelog artifact generation")

    t0 = time.perf_counter()

    file_paths = raw_files(paths.RAW_BATTLELOGS)

    bl_columnar = None
    duels_battlelog = (
        BattleLog()
    )  # Keep only duels battles for duels detail generation (may stay empty)

    # One file at a time: BattleLog objects are the memory hog (~1.5x raw size), so only one
    # file's worth is alive at once. Cross-file duplicates (a battle collected on two days) are
    # deduped by BattleLogColumnar.merge, which must agree with BattleLog.merge so the output
    # doesn't depend on how files are grouped.
    for file_idx, file_path in enumerate(file_paths, start=1):
        file_battlelog = BattleLog.from_raw_battlelog(read_gzip_json_file(file_path))

        duels_entries = [e for e in file_battlelog.entries if e.mode == "duels"]
        if duels_entries:
            duels_battlelog.merge(BattleLog(entries=duels_entries))

        file_columnar = BattleLogColumnar.from_battlelog(file_battlelog, tracked_tags)
        if bl_columnar is None:
            bl_columnar = file_columnar
        else:
            bl_columnar.merge(file_columnar)

        if verbose and file_idx % 20 == 0:
            print(f"{BATTLELOGS} Processed {file_idx}/{len(file_paths)} files")

    if bl_columnar is None:
        warn_stage_skipped(
            monitor, "Battlelog core", f"no battlelog files found in {paths.RAW_BATTLELOGS}"
        )
        return None

    # Validate (aborts on failure if monitor enabled)
    if monitor:
        monitor.validate_or_abort(
            bl_columnar.lengths_match(),
            "Battlelog validation failed: column length mismatch",
            "Battlelog Generation",
        )
    elif not bl_columnar.lengths_match():
        raise RuntimeError("Battlelog validation failed: column length mismatch")

    if verbose:
        print(f"{BATTLELOGS} Columnar BattleLog has {bl_columnar.n} rows")
        print(f"{BATTLELOGS} Unique players in columnar: {len(bl_columnar.player_dict)}")

    print(
        f"{BATTLELOGS} Battlelog core artifact generated in {time.perf_counter() - t0:.2f} seconds"
    )

    battlelog_artifact_path = out_dir / "battlelog_core.json"
    with open(battlelog_artifact_path, "w") as f:
        f.write(bl_columnar.to_json())
    if verbose:
        print(f"{BATTLELOGS} Columnar BattleLog artifact written to {battlelog_artifact_path}")

    return duels_battlelog


def gen_battlelog_duels_detail_artifact(
    out_dir: Path,
    duels_battlelog: BattleLog | None,
    tracked_tags: set[str],
    verbose: bool = False,
    monitor: PipelineMonitor | None = None,
):
    """Generate battlelog duels detail artifact from the duels battles collected by gen_battlelog_core_artifact

    Skipped when duels_battlelog is None (battlelog core was skipped), keeping it consistent with core.
    """
    if duels_battlelog is None:
        warn_stage_skipped(monitor, "Battlelog duels detail", "battlelog core was skipped")
        return

    if monitor:
        monitor.log_info("Starting battlelog duels detail generation")

    t1 = time.perf_counter()
    duels_details = BattleLogDuelsDetail.from_battlelog(duels_battlelog, tracked_tags)

    # Validate (aborts on failure if monitor enabled)
    if monitor:
        monitor.validate_or_abort(
            duels_details.lengths_match(),
            "Battlelog duels detail validation failed: column length mismatch",
            "Battlelog Duels Detail Generation",
        )
    elif not duels_details.lengths_match():
        raise RuntimeError("Battlelog duels detail validation failed: column length mismatch")

    if verbose:
        print(f"{BATTLELOGS} Duels detail has {duels_details.n} rows")

    print(
        f"{BATTLELOGS} Battlelog duels detail artifact generated in {time.perf_counter() - t1:.2f} seconds"
    )

    duels_detail_artifact_path = out_dir / "battlelog_duels_detail.json"
    with open(duels_detail_artifact_path, "w") as f:
        f.write(duels_details.to_json())
    if verbose:
        print(f"{BATTLELOGS} Duels detail artifact written to {duels_detail_artifact_path}")


def write_json(path: Path, data) -> None:
    """Compact JSON (decision record 0003, section 6), non-ASCII names kept as is."""
    path.write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")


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

        write_json(battles_dir / f"{month}.json", tables)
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
    message = "Snapshots validation failed: column length mismatch in accounts.json"
    if monitor:
        monitor.validate_or_abort(lengths_match(accounts_data), message, "Snapshots Generation")
    elif not lengths_match(accounts_data):
        raise RuntimeError(message)

    write_json(out_dir / "accounts.json", accounts_data)
    players_dir = out_dir / "players"
    players_dir.mkdir(parents=True, exist_ok=True)
    for tag, history in sorted(histories.items()):
        write_json(players_dir / f"{tag.lstrip('#')}.json", snapshot_history.player_file(history))

    if verbose:
        print(f"{SNAPSHOTS} {len(file_paths)} files, {len(histories)} players")
    print(f"{SNAPSHOTS} Snapshot artifacts generated in {time.perf_counter() - t0:.2f} seconds")
    return set(histories)


def gen_names_artifact(
    out_dir: Path, registry: NameRegistry, monitor: PipelineMonitor | None = None
):
    """Write `names.json` from what the stages added to `registry`. Skipped when they added
    nothing (no raw data), leaving the old file in place like the other stages."""
    if not registry.kinds:
        warn_stage_skipped(monitor, "Names", "no ids found in the raw data")
        return
    (out_dir / "names.json").write_text(registry.to_json(), encoding="utf-8")


def gen_snapshots_core_artifact(
    out_dir: Path, verbose: bool = False, monitor: PipelineMonitor | None = None
):
    """Generate snapshot core artifact (columnar format)

    Memory optimized: converts each raw file directly to columnar rows, no BrawlAccount objects
    """
    if monitor:
        monitor.log_info("Starting snapshot core artifact generation")

    t0 = time.perf_counter()

    file_paths = raw_files(paths.RAW_SNAPSHOTS)

    if not file_paths:
        warn_stage_skipped(
            monitor, "Snapshots core", f"no snapshot files found in {paths.RAW_SNAPSHOTS}"
        )
        return

    # One raw file in memory at a time, rows appended straight into the columnar
    snapshot_columnar = BrawlAccountColumnar()
    for file_idx, file_path in enumerate(file_paths, start=1):
        snapshot_columnar.add_raw_snapshot(read_gzip_json_file(file_path))

        if verbose and file_idx % 20 == 0:
            print(f"{SNAPSHOTS} Processed {file_idx}/{len(file_paths)} files")

    # Validate (aborts on failure if monitor enabled)
    if monitor:
        monitor.validate_or_abort(
            snapshot_columnar.lengths_match(),
            "Snapshot validation failed: column length mismatch",
            "Snapshot Generation",
        )
    elif not snapshot_columnar.lengths_match():
        raise RuntimeError("Snapshot validation failed: column length mismatch")

    if verbose:
        print(f"{SNAPSHOTS} Columnar Snapshots has {snapshot_columnar.n} rows")
        print(f"{SNAPSHOTS} Unique players in columnar: {len(snapshot_columnar.player_dict)}")

    print(f"{SNAPSHOTS} Snapshot core artifact generated in {time.perf_counter() - t0:.2f} seconds")

    snapshot_artifact_path = out_dir / "snapshots_core.json"
    with open(snapshot_artifact_path, "w") as f:
        f.write(snapshot_columnar.to_json())
    if verbose:
        print(f"{SNAPSHOTS} Columnar Snapshots artifact written to {snapshot_artifact_path}")


def gen_snapshots_detail_artifacts(
    out_dir: Path, verbose: bool = False, monitor: PipelineMonitor | None = None
):
    """Generate snapshot detail artifacts (per-player brawler histories)

    Single pass over raw files: each file is read once and fed into per-player builders,
    so only the (compact) columnar details stay in memory, never raw data.
    """
    if monitor:
        monitor.log_info("Starting snapshot detail generation")

    t0 = time.perf_counter()

    file_paths = raw_files(paths.RAW_SNAPSHOTS)
    detail_dir = out_dir / "snapshot_detail"

    details: dict[str, PlayerSnapshotDetail] = {}
    for file_path in file_paths:  # sorted by date, so each brawler's series stays chronological
        raw_data = read_gzip_json_file(file_path)
        timestamp = int(datetime.fromisoformat(raw_data["timestamp"]).timestamp())

        seen_in_file = set()  # a duplicated player in one file only counts once (first occurrence)
        for player in raw_data["players"]:
            tag = player["tag"]
            if tag in seen_in_file:
                continue
            seen_in_file.add(tag)
            if tag not in details:
                details[tag] = PlayerSnapshotDetail(player_tag=tag)
            details[tag].add_raw_snapshot(timestamp, player["brawlers"])

    if verbose:
        print(f"{SNAPSHOTS} Read {len(file_paths)} files, found {len(details)} unique players")

    player_count = len(details)
    # pop() releases each detail once written
    for player_tag in sorted(details):
        detail = details.pop(player_tag)
        path = detail_dir / f"{player_tag.lstrip('#')}.json"
        with open(path, "w") as f:
            f.write(detail.to_json())

    if verbose:
        print(f"{SNAPSHOTS} Generated {player_count} player detail artifacts")

    print(
        f"{SNAPSHOTS} Snapshot detail artifacts generated in {time.perf_counter() - t0:.2f} seconds"
    )
    if verbose:
        print(f"{SNAPSHOTS} Player detail artifacts written to {detail_dir}/{{TAG}}.json")


def run(
    out_dir: Path = paths.ARTIFACTS, verbose: bool = False, monitor: PipelineMonitor | None = None
) -> dict[str, str]:
    """Builds every player artifact into `out_dir`. Raises on failure, returns stats.

    A stage with no raw input is skipped with a warning, leaving its old artifact in place.
    """
    profiler = StageProfiler(monitor)
    t0 = time.perf_counter()
    (out_dir / "snapshot_detail").mkdir(parents=True, exist_ok=True)

    registry = NameRegistry()
    with profiler.stage("snapshots"):
        tracked_tags = gen_snapshot_artifacts(out_dir, registry, verbose=verbose, monitor=monitor)
    if verbose:
        print(f"{BATTLELOGS} {len(tracked_tags)} tracked players in the raw snapshots")
    with profiler.stage("battlelog_core"):
        duels_battlelog = gen_battlelog_core_artifact(
            out_dir, tracked_tags, verbose=verbose, monitor=monitor
        )
    with profiler.stage("battlelog_duels_detail"):
        gen_battlelog_duels_detail_artifact(
            out_dir, duels_battlelog, tracked_tags, verbose=verbose, monitor=monitor
        )
    del duels_battlelog  # Don't carry it into the snapshot stages
    with profiler.stage("battles"):
        gen_battle_artifacts(out_dir, tracked_tags, registry, verbose=verbose, monitor=monitor)
    with profiler.stage("snapshots_core"):
        gen_snapshots_core_artifact(out_dir, verbose=verbose, monitor=monitor)
    with profiler.stage("snapshots_detail"):
        gen_snapshots_detail_artifacts(out_dir, verbose=verbose, monitor=monitor)
    with profiler.stage("names"):
        gen_names_artifact(out_dir, registry, monitor=monitor)

    duration = time.perf_counter() - t0
    print(f"\n=> Artifacts generation complete in {duration:.2f}s")
    profiler.report()

    stats = {"Duration": f"{duration:.2f}s"}
    if profiler.peak_mb is not None:
        stats["Peak RAM"] = f"{profiler.peak_mb:.1f} MB"
    return stats
