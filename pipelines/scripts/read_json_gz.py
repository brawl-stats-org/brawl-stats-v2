"""Prints a `.json.gz` file (an artifact or a raw file) as JSON, or writes it to a file.

uv run pipelines/scripts/read_json_gz.py data/artifacts/names.json.gz
uv run pipelines/scripts/read_json_gz.py data/artifacts/names.json.gz --pretty
uv run pipelines/scripts/read_json_gz.py data/artifacts/battles/2026-11.json.gz -o nov.json

With -o, an existing file is never overwritten unless --force is given.
"""

import argparse
import gzip
import json
import os
import sys
from pathlib import Path


def read_json_gz(path: Path, pretty: bool = False) -> str:
    """The JSON text of a gzipped file, indented when `pretty`."""
    text = gzip.decompress(path.read_bytes()).decode("utf-8")
    if not pretty:
        return text
    return json.dumps(json.loads(text), indent=2, ensure_ascii=False)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Print a .json.gz file as JSON.")
    parser.add_argument("path", type=Path, help="the .json.gz file")
    parser.add_argument("--pretty", action="store_true", help="indent the JSON")
    parser.add_argument("-o", "--out", type=Path, help="write it to this file instead")
    parser.add_argument("--force", action="store_true", help="overwrite --out if it exists")
    args = parser.parse_args(argv)

    if args.out and args.out.exists() and not args.force:
        print(f"{args.out} exists: not overwritten (--force to overwrite)", file=sys.stderr)
        return 1
    text = read_json_gz(args.path, args.pretty)
    if args.out:
        args.out.write_text(text + "\n", encoding="utf-8")
        return 0
    try:
        print(text)
        sys.stdout.flush()
    except BrokenPipeError:
        # The reader stopped early (`| head`): not an error. stdout goes to /dev/null so
        # Python's own flush at exit does not fail on the closed pipe again.
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    return 0


if __name__ == "__main__":
    sys.exit(main())
