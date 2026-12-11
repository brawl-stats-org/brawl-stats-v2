"""Rewrites golden/expected/ from the current code, on the golden input. Review the diff
before committing: every change in it is a change of `derive`'s output.

    uv run python pipelines/tests/player/regenerate_player_golden.py
"""

import shutil
import tempfile
from pathlib import Path

from test_player_golden import EXPECTED, build, expected_text

with tempfile.TemporaryDirectory() as tmp:
    artifacts = build(Path(tmp))
shutil.rmtree(EXPECTED, ignore_errors=True)
for name, data in artifacts.items():
    path = EXPECTED / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(expected_text(data), encoding="utf-8")
print(f"{len(artifacts)} expected artifacts written to {EXPECTED}")
