"""`player derive` end to end on real-world data, anonymized (#29).

golden/raw/ holds slices of the real raw data, anonymized (`anonymize_player_golden.py`):
real shapes and quirks (draws, duels, megaBoss20P, a month boundary, stats arriving, a
player tracked partway through), no one's identity. golden/expected/ holds what `derive`
must build from them, as indented JSON so a change reads as a diff.

After an intended change to the output, regenerate the expected files and review their
diff: `uv run python pipelines/tests/player/regenerate_player_golden.py`.
"""

import gzip
import json
import sys
from pathlib import Path
from typing import Literal

import pytest

from player import derive, paths

GOLDEN = Path(__file__).parent / "golden"
RAW = GOLDEN / "raw"
EXPECTED = GOLDEN / "expected"


def build(out_dir: Path) -> dict[str, object]:
    """Runs `derive` on the golden input into `out_dir`. Returns every artifact, by path
    relative to `out_dir` without `.gz`, decompressed and parsed."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(paths, "RAW_BATTLELOGS", RAW / "battlelogs")
        patch.setattr(paths, "RAW_SNAPSHOTS", RAW / "snapshots")
        derive.run(out_dir=out_dir)
    return {
        path.relative_to(out_dir).as_posix().removesuffix(".gz"): json.loads(
            gzip.decompress(path.read_bytes())
        )
        for path in sorted(out_dir.rglob("*.json.gz"))
    }


def expected_text(data) -> str:
    """How an expected file is written: indented, so a change is a readable diff."""
    return json.dumps(data, indent=1, ensure_ascii=False) + "\n"


def artifacts_scope(fixture_name: str, config: pytest.Config) -> Literal["function", "module"]:
    """Per test under mutmut, per module otherwise (like the reference goldens): mutmut
    reruns only the tests that called the mutated code, and a build shared by the module is
    credited to its first test only."""
    return "function" if "mutmut" in sys.modules else "module"


@pytest.fixture(scope=artifacts_scope)
def artifacts(tmp_path_factory: pytest.TempPathFactory) -> dict[str, object]:
    return build(tmp_path_factory.mktemp("golden"))


def expected_paths() -> list[Path]:
    return sorted(EXPECTED.rglob("*.json"))


def test_every_artifact_is_expected(artifacts):
    assert sorted(artifacts) == [p.relative_to(EXPECTED).as_posix() for p in expected_paths()]


@pytest.mark.parametrize("path", expected_paths(), ids=lambda p: p.relative_to(EXPECTED).as_posix())
def test_artifact_unchanged(artifacts, path: Path):
    assert expected_text(artifacts[path.relative_to(EXPECTED).as_posix()]) == path.read_text(
        encoding="utf-8"
    )
