"""
Check that every raw player file (battlelogs and snapshots) is in the format `player derive` reads.

Prints nothing and exits with 0 when every file is fine. Otherwise prints one line per bad file
(its path, the first problem and how many more there are) and exits with 1. `--all` prints
every problem.

Usage: uv run pipelines/scripts/check_raw.py [--all]
"""

import argparse
import sys

from player import paths
from player.raw_check import check_battlelogs, check_dir, check_snapshots


def main() -> int:
    parser = argparse.ArgumentParser(description="Check the format of every raw player file.")
    parser.add_argument("--all", action="store_true", help="print every problem of a bad file")
    args = parser.parse_args()

    bad = {}
    for directory, check in (
        (paths.RAW_BATTLELOGS, check_battlelogs),
        (paths.RAW_SNAPSHOTS, check_snapshots),
    ):
        if not directory.is_dir():
            print(f"{directory}: missing")
            return 1
        bad |= check_dir(directory, check)

    for path, problems in bad.items():
        if args.all:
            print(f"{path}:")
            for problem in problems:
                print(f"  {problem}")
        else:
            more = f" (+{len(problems) - 1} more)" if len(problems) > 1 else ""
            print(f"{path}: {problems[0]}{more}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
