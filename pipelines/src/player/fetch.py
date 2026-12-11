"""Collects the tracked players' battlelogs and snapshots into `data/raw/`.

The API has no past: a battle or a profile not collected in time is lost for good. So a
collection keeps everything it got. Players and clubs that fail are fetched again once at
the end of the run, what was collected is always written, failures are reported, and the
run only fails when a requested mode collected nothing at all.
"""

import os
import time
from collections.abc import Callable
from datetime import datetime, timezone

from common import paths as common_paths
from common import storage
from common.gzip_helpers import read_gzip_json, write_gzip_json
from common.pipeline_monitor import PipelineMonitor

from . import paths
from .api import ApiMaintenanceError, fetch_battlelog, fetch_club_data, fetch_player_data
from .tracked import load_tracked

BATTLELOGS = "[BATTLELOGS]"
SNAPSHOTS = "[SNAPSHOTS]"

MODES: dict[str, Callable[..., dict]] = {
    "battlelogs": fetch_battlelog,
    "snapshots": fetch_player_data,
}
"""What one player's fetch returns, per mode."""


# --- Pure logic ---


def recent_items(items: list[dict], cutoff: datetime) -> list[dict]:
    """The battles played at or after `cutoff` (`paths.BATTLELOG_WINDOW` before now).

    A battle whose time cannot be read is kept: dropping it would lose it, while keeping it
    lets `check_raw.py` report it.
    """
    recent = []
    for item in items:
        try:
            played = datetime.strptime(item.get("battleTime", "")[:15], "%Y%m%dT%H%M%S")
        except ValueError, TypeError:
            recent.append(item)
            continue
        if played.replace(tzinfo=timezone.utc) >= cutoff:
            recent.append(item)
    return recent


def merge_items(old: list[dict], new: list[dict]) -> list[dict]:
    """A player's battles of the day: `old` then `new`, one per `battleTime`.

    A battle fetched again replaces its old copy, in place: the newest copy is the most
    complete (stats and bans became public after some battles were first fetched).
    """
    merged = {item["battleTime"]: item for item in old}
    for item in new:
        merged[item["battleTime"]] = item
    return list(merged.values())


def merge_battlelogs(existing: dict, fetched: dict[str, dict], cutoff: datetime) -> dict:
    """Today's battlelog file with this run's battlelogs merged in.

    A player fetched now gets their recent battles merged into their battles of the day. A
    player not fetched now (they failed) keeps what the file had: nothing is ever lost.
    """
    merged = dict(existing)
    for tag, log in fetched.items():
        old = merged.get(tag, {}).get("items", [])
        merged[tag] = {"items": merge_items(old, recent_items(log.get("items", []), cutoff))}
    return merged


def snapshot_file(now: datetime, players: list[dict]) -> dict:
    """The content of a raw snapshot file: the time it was taken, and every profile."""
    return {"timestamp": now.strftime("%Y-%m-%dT%H:%M:%S.%fZ"), "players": players}


def club_members(club: dict) -> dict[str, str]:
    """A club's members, tag to in-game name."""
    return {m["tag"]: m.get("name", "") for m in club.get("members", []) if "tag" in m}


def describe(tags: list[str], names: dict[str, str]) -> str:
    """`#TAG (name), #TAG2`: a player's name when known."""
    return ", ".join(f"{tag} ({names[tag]})" if names.get(tag) else tag for tag in tags)


def failure_report(
    failed: dict[str, list[str]],
    totals: dict[str, int],
    failed_clubs: list[str],
    names: dict[str, str],
) -> str | None:
    """What a run could not collect, one line per mode, or None when nothing failed."""
    lines = [
        f"{mode.capitalize()}: {len(tags)}/{totals[mode]} players failed: {describe(tags, names)}"
        for mode, tags in failed.items()
        if tags
    ]
    if failed_clubs:
        lines.append(f"Clubs failed (members not collected): {', '.join(failed_clubs)}")
    return "\n".join(lines) or None


# --- Fetching ---


def fetch_each(
    tags: list[str],
    fetch_one: Callable[..., dict],
    what: str,
    final: bool,
    monitor: PipelineMonitor | None,
    into: dict[str, dict],
) -> list[str]:
    """Fetches every tag, one at a time, into `into`. Returns the tags that failed.

    `into` is filled as it goes, so what was fetched before a maintenance is kept. A failure
    is a warning on the first pass (the tag is fetched again at the end of the run) and an
    error on the final one. Maintenance stops everything: every endpoint is down.
    """
    failed: list[str] = []
    for tag in tags:
        try:
            into[tag] = fetch_one(tag, monitor=monitor)
        except ApiMaintenanceError:
            raise
        except Exception as e:
            failed.append(tag)
            message = f"Failed to fetch {what} {tag}: {e}"
            print(f"Warning: {message}")
            if monitor and final:
                monitor.log_error(message, e)
            elif monitor:
                monitor.log_warning(f"{message} (retried at the end of the run)")
    return failed


def fetch_clubs(
    club_tags: list[str], final: bool, monitor: PipelineMonitor | None
) -> tuple[dict[str, str], list[str]]:
    """The members of every club that answers (tag to name), and the clubs that failed."""
    clubs: dict[str, dict] = {}
    failed = fetch_each(club_tags, fetch_club_data, "club", final, monitor, into=clubs)
    members: dict[str, str] = {}
    for club in clubs.values():
        members.update(club_members(club))
    return members, failed


def known_names() -> dict[str, str]:
    """Tag to name from the latest raw snapshot, to name a player who failed. Empty when
    there is none: a name is only a help in the report."""
    files = sorted(paths.RAW_SNAPSHOTS.glob("*.json.gz")) if paths.RAW_SNAPSHOTS.is_dir() else []
    if not files:
        return {}
    data = read_gzip_json(files[-1])
    players = data.get("players", []) if isinstance(data, dict) else []
    return {p["tag"]: p.get("name", "") for p in players if "tag" in p}


# --- Writing ---


def todays_battlelogs(remote_fallback: bool, monitor: PipelineMonitor | None) -> dict:
    """Today's battlelog file as it stands: local, else remote storage with
    `remote_fallback`, else empty."""
    local_path = paths.battlelogs_file(paths.utc_day())
    existing = None
    if os.path.exists(local_path):
        existing = read_gzip_json(local_path)
    elif not remote_fallback:
        # TODO: if the remote storage has today's file, the next upload overwrites it with this partial one
        message = f"No local {local_path} and no remote fallback, starting empty"
        print(f"{BATTLELOGS} Warning: {message}")
        if monitor:
            monitor.log_warning(message)
    else:
        remote_key = common_paths.remote_key(local_path)
        if storage.exists(remote_key):
            existing = storage.read_gzip_json(remote_key)
    if existing is not None and not isinstance(existing, dict):
        raise ValueError(f"Battlelog file is not a JSON object: {local_path}")
    return existing or {}


def write_battlelogs(
    fetched: dict[str, dict], remote_fallback: bool, monitor: PipelineMonitor | None
) -> None:
    """Merges this run's battlelogs into today's file. Nothing fetched: the file is left as is."""
    if not fetched:
        return
    cutoff = datetime.now(timezone.utc) - paths.BATTLELOG_WINDOW
    merged = merge_battlelogs(todays_battlelogs(remote_fallback, monitor), fetched, cutoff)
    local_path = paths.battlelogs_file(paths.utc_day())
    write_gzip_json(local_path, merged)
    battles = sum(len(log["items"]) for log in merged.values())
    message = (
        f"Battlelog collection complete: {len(fetched)} players fetched, {len(merged)} in "
        f"today's file, {battles} battles, saved to {local_path}"
    )
    print(f"{BATTLELOGS} {message}")
    if monitor:
        monitor.log_info(message)


def write_snapshots(fetched: dict[str, dict], monitor: PipelineMonitor | None) -> None:
    """Writes today's snapshot file with every profile fetched. Nothing fetched: no file."""
    if not fetched:
        return
    now = datetime.now(timezone.utc)
    local_path = paths.snapshots_file(paths.utc_day(now))
    write_gzip_json(local_path, snapshot_file(now, [fetched[tag] for tag in sorted(fetched)]))
    message = f"Snapshot collection complete: {len(fetched)} players, saved to {local_path}"
    print(f"{SNAPSHOTS} {message}")
    if monitor:
        monitor.log_info(message)


# --- The command ---


def run(
    battlelogs: bool,
    snapshots: bool,
    remote_fallback: bool = False,
    verbose: bool = False,
    monitor: PipelineMonitor | None = None,
) -> dict[str, str | int]:
    """Collects the selected data for every tracked player. Returns stats.

    Raises only when a requested mode collected nothing (or no player is known), after
    writing what the other mode collected. ApiMaintenanceError propagates, after writing
    what was collected before it: the caller decides whether maintenance is a failure.
    """
    t0 = time.perf_counter()
    modes = [
        mode
        for mode, selected in (("battlelogs", battlelogs), ("snapshots", snapshots))
        if selected
    ]
    tracked = load_tracked()
    previous_names = known_names()  # before this run writes today's snapshot
    if monitor:
        monitor.log_info(
            f"Fetching tracked tags: {len(tracked.clubs)} clubs, {len(tracked.players)} individuals"
        )

    fetched: dict[str, dict[str, dict]] = {mode: {} for mode in modes}
    failed: dict[str, list[str]] = {mode: [] for mode in modes}
    try:
        names, failed_clubs = fetch_clubs(tracked.clubs, final=False, monitor=monitor)
        tags = sorted(set(tracked.players) | set(names))
        if verbose:
            print(f"Total tracked players: {len(tags)}")
        for mode in modes:
            failed[mode] = fetch_each(tags, MODES[mode], mode, False, monitor, into=fetched[mode])

        # Final pass, some seconds later: the clubs and players that failed, and the members
        # of a club that answers now.
        if failed_clubs:
            late_members, failed_clubs = fetch_clubs(failed_clubs, final=True, monitor=monitor)
            new_tags = sorted(set(late_members) - set(tags))
            names |= late_members
            tags += new_tags
            for mode in modes:
                failed[mode] += new_tags
        for mode in modes:
            failed[mode] = fetch_each(
                failed[mode], MODES[mode], mode, True, monitor, into=fetched[mode]
            )
    finally:
        # Written whatever happened, maintenance included: nothing collected is dropped.
        if "battlelogs" in fetched:
            write_battlelogs(fetched["battlelogs"], remote_fallback, monitor)
        if "snapshots" in fetched:
            write_snapshots(fetched["snapshots"], monitor)

    if not tags:
        raise Exception(
            f"No player to collect: every club failed ({', '.join(failed_clubs)}) "
            "and no player is tracked on their own"
        )
    report = failure_report(
        failed, {mode: len(tags) for mode in modes}, failed_clubs, previous_names | names
    )
    if report and monitor:
        monitor.notify_warning("Collection incomplete", f"Script: player fetch\n{report}")
    elif report:
        print(f"Warning: collection incomplete\n{report}")
    empty = [mode for mode in modes if not fetched[mode]]
    if empty:
        raise Exception(f"Nothing collected for {', '.join(empty)}: every player failed\n{report}")

    duration = time.perf_counter() - t0
    print(f"\n=> Collection complete in {duration:.2f}s")
    return {
        "Mode": ", ".join(modes),
        "Players": len(tags),
        "Failed": sum(len(missing) for missing in failed.values()) + len(failed_clubs),
        "Duration": f"{duration:.2f}s",
    }
