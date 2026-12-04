import sys

import os
import time
import argparse
import io
import subprocess
from datetime import datetime, timezone
from dotenv import load_dotenv
from common.paths import ENV
from common import storage
from common.pipeline_monitor import PipelineMonitor

load_dotenv(ENV)


def now_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def run_command(
    cmd: list[str], description: str, monitor: PipelineMonitor, verbose: bool, timeout: int = 600
) -> bool:
    """Run subprocess command and return success status

    Args:
        cmd: Command to run as list
        description: Human-readable description
        monitor: Pipeline monitor
        verbose: Print command being run
        timeout: Timeout in seconds

    Returns:
        True if exit code 0, False otherwise
    """
    if verbose:
        print(f"Running: {' '.join(cmd)}")

    if monitor:
        monitor.log_info(f"Running: {description}")

    try:
        # Never capture output - let subprocess print directly (controlled by its -v flag)
        result = subprocess.run(cmd, timeout=timeout)

        if result.returncode != 0:
            error_msg = f"{description} failed with exit code {result.returncode}"
            print(error_msg)
            if monitor:
                monitor.log_error(error_msg)
            return False

        if monitor:
            monitor.log_info(f"{description} completed successfully")

        return True

    except subprocess.TimeoutExpired:
        error_msg = f"{description} timed out after {timeout}s"
        print(error_msg)
        if monitor:
            monitor.log_error(error_msg)
        return False

    except Exception as e:
        error_msg = f"{description} failed: {e}"
        print(error_msg)
        if monitor:
            monitor.log_error(error_msg, e)
        return False


def check_r2(args: argparse.Namespace, monitor: PipelineMonitor) -> bool:
    """R2 preflight. Returns False, after a warning, if R2 is unreachable.

    R2 down must not block collection (API only returns recent battles, a skipped run loses data),
    so the run degrades to local-only: no R2 fallback in collection, no uploads.
    """
    try:
        storage.check_connection()
        return True
    except Exception as e:
        msg = f"R2 unreachable, running local-only (no R2 fallback, no uploads): {e}"
        print(f"Warning: {msg}")
        if args.notify_errors:
            monitor.notify_warning("R2 Unreachable", f"Script: vm.py\n{msg}")
        else:
            monitor.log_warning(msg)
        return False


def run_collection(args: argparse.Namespace, monitor: PipelineMonitor, r2_available: bool) -> int:
    """Collect, upload and generate artifacts. Returns the exit code."""
    try:
        monitor.log_info("VM orchestrator started")
        t0 = time.perf_counter()

        # Track what was collected
        collected = []

        upload_r2 = args.upload_r2 and r2_available
        skip_upload_msg = (
            "\n(Skipping R2 upload — pass --upload-r2 to enable)"
            if r2_available
            else "\n(Skipping R2 upload — R2 unreachable)"
        )

        # --- Collect battlelogs ---
        if args.battlelogs:
            print("=== Collecting battlelogs ===")

            # 1. Collect data
            cmd = ["uv", "run", "player", "fetch", "--battlelogs"]
            if r2_available:
                cmd.append("--remote-fallback")
            if args.notify_errors:
                cmd.append("--notify-errors")
            if args.verbose:
                cmd.append("-v")
            success = run_command(cmd, "Battlelog collection", monitor, args.verbose)
            if not success:
                # Subscript already notified error (if --notify-errors passed)
                return 1

            # 2. Upload raw battlelog
            if upload_r2:
                print("\n=== Uploading raw battlelogs ===")
                cmd = ["uv", "run", "player", "upload", "--battlelogs", "--execute"]
                if args.notify_errors:
                    cmd.append("--notify-errors")
                if args.verbose:
                    cmd.append("-v")
                success = run_command(cmd, "Battlelog upload", monitor, args.verbose)
                if not success:
                    print("Warning: Battlelog upload failed (raw data saved locally)")
                    if monitor:
                        monitor.log_error("Battlelog upload failed, continuing with local data")
            else:
                print(skip_upload_msg)

            collected.append("battlelogs")

        # --- Collect snapshots ---
        if args.snapshots:
            print("\n=== Collecting snapshots ===")

            # 1. Collect data
            cmd = ["uv", "run", "player", "fetch", "--snapshots"]
            if args.notify_errors:
                cmd.append("--notify-errors")
            if args.verbose:
                cmd.append("-v")
            success = run_command(cmd, "Snapshot collection", monitor, args.verbose)
            if not success:
                # Subscript already notified error (if --notify-errors passed)
                return 1

            # 2. Upload raw snapshot
            if upload_r2:
                print("\n=== Uploading raw snapshots ===")
                cmd = ["uv", "run", "player", "upload", "--snapshots", "--execute"]
                if args.notify_errors:
                    cmd.append("--notify-errors")
                if args.verbose:
                    cmd.append("-v")
                success = run_command(cmd, "Snapshot upload", monitor, args.verbose)
                if not success:
                    print("Warning: Snapshot upload failed (raw data saved locally)")
                    if monitor:
                        monitor.log_error("Snapshot upload failed, continuing with local data")
            else:
                print(skip_upload_msg)

            collected.append("snapshots")

        # --- Generate artifacts (if any data was collected) ---
        if collected:
            print("\n=== Generating artifacts ===")

            cmd = ["uv", "run", "player", "derive"]
            if args.notify_errors:
                cmd.append("--notify-errors")
            if args.verbose:
                cmd.append("-v")
            success = run_command(cmd, "Artifact generation", monitor, args.verbose)
            if not success:
                # Subscript already notified error (if --notify-errors passed)
                return 1

            # --- Upload artifacts ---
            if upload_r2:
                print("\n=== Uploading artifacts ===")
                cmd = ["uv", "run", "player", "upload", "--artifacts", "--execute"]
                if args.notify_errors:
                    cmd.append("--notify-errors")
                if args.verbose:
                    cmd.append("-v")
                success = run_command(cmd, "Artifact upload", monitor, args.verbose)
                if not success:
                    print("Warning: Artifact upload failed (artifacts saved locally)")
                    if monitor:
                        monitor.log_error("Artifact upload failed, continuing with local artifacts")
            else:
                print(skip_upload_msg)

        duration = time.perf_counter() - t0
        print(f"\n=> Collection and artifacts complete in {duration:.2f}s\n")

        # Success notification (only if enabled)
        if args.notify_success:
            monitor.notify_success(
                {"Collected": ", ".join(collected), "Duration": f"{duration:.2f}s"}
            )

        monitor.log_info(f"VM orchestrator complete: {', '.join(collected)} in {duration:.2f}s")
        return 0

    except Exception as e:
        # Orchestration-level failure (not subscript failure)
        print(f"\nError during VM pipeline: {e}")

        if args.notify_errors:
            context = f"Script: vm.py\nError: {str(e)}"
            monitor.send_ntfy(
                title="VM Pipeline Failed", message=context, priority="high", tags=["warning", "x"]
            )

        return 1


def run_reference(args: argparse.Namespace, monitor: PipelineMonitor, r2_available: bool) -> int:
    """Fetch the Brawlify dump, derive the reference data, then upload both. Returns the exit code.

    Independent of collection: runs even if collection failed. With --upload-r2 and R2
    reachable, uploads data/reference/ and the new dump archives.
    """
    print("\n=== Reference data ===")
    steps = [
        (["uv", "run", "reference", command], f"Reference {command}")
        for command in ("fetch", "derive")
    ]
    if args.upload_r2 and r2_available:
        upload = ["uv", "run", "reference", "upload", "--execute"]
        if args.verbose:
            upload.append("-v")
        steps.append((upload, "Reference upload"))

    for cmd, description in steps:
        if args.notify_errors:
            cmd.append("--notify-errors")
        if args.notify_success:
            cmd.append("--notify-success")
        if not run_command(cmd, description, monitor, args.verbose):
            # Subscript already notified error (if --notify-errors passed)
            return 1
    return 0


def main():
    parser = argparse.ArgumentParser(description="VM orchestrator for Brawl Stars data pipeline")
    parser.add_argument("--battlelogs", action="store_true", help="Collect battlelogs")
    parser.add_argument("--snapshots", action="store_true", help="Collect snapshots")
    parser.add_argument(
        "--reference",
        action="store_true",
        help="Fetch and derive the reference data (BrawlAPI dump), even if collection failed",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="Verbose output")
    parser.add_argument(
        "--notify-errors", action="store_true", help="Send ntfy notifications on errors"
    )
    parser.add_argument(
        "--notify-success", action="store_true", help="Send ntfy notifications on success"
    )
    parser.add_argument(
        "--upload-r2",
        action="store_true",
        help="Upload raw files and artifacts to R2 (off by default to prevent accidental overwrites)",
    )
    args = parser.parse_args()

    # Validate at least one mode specified
    if not args.battlelogs and not args.snapshots and not args.reference:
        print("Error: Specify --battlelogs, --snapshots and/or --reference")
        parser.print_help()
        return 1

    # Initialize monitor
    ntfy_topic = os.getenv("NTFY_TOPIC") if args.notify_errors or args.notify_success else None
    monitor = PipelineMonitor(ntfy_topic=ntfy_topic)

    steps = [name for name in ("battlelogs", "snapshots", "reference") if getattr(args, name)]
    print(f"=== VM run {now_utc()}: {', '.join(steps)} ===")
    t0 = time.perf_counter()
    exit_code = 1
    try:
        r2_available = check_r2(args, monitor)
        collect = args.battlelogs or args.snapshots
        exit_code = run_collection(args, monitor, r2_available) if collect else 0
        if args.reference:
            exit_code = max(exit_code, run_reference(args, monitor, r2_available))
    finally:
        result = "complete" if exit_code == 0 else "FAILED"
        print(f"\n=> VM run {result} at {now_utc()}, in {time.perf_counter() - t0:.2f}s\n")
    return exit_code


if __name__ == "__main__":
    # Cron sends stdout to a file, where Python buffers it: without this, these lines land
    # after the output of the steps, which run as separate processes and write straight away.
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(line_buffering=True)
    sys.exit(main())
