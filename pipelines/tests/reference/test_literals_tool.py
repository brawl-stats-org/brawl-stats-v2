"""`reference literals set|scale|check` (docs/reference/tokens/literals.md).

The real pipelines/inputs/reference/literals.json is irreplaceable: every test writes a
temp copy, and a guard checks the real file is byte-for-byte untouched.
"""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from reference.core import paths
from reference.tokens.literals import Literals
from reference.tools import literals as tool

DUMP_DATE = "2026-10-03T16:59:28.000Z"


class FakeDump:
    def generated_at(self) -> str:
        return DUMP_DATE


@pytest.fixture(autouse=True)
def real_file_untouched():
    before = hashlib.sha256(paths.LITERALS.read_bytes()).hexdigest()
    yield
    assert hashlib.sha256(paths.LITERALS.read_bytes()).hexdigest() == before


@pytest.fixture
def literals_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A temp literals.json the tool reads and writes instead of the real one.

    Literals() binds its default path at import time: patching paths.LITERALS would not be
    enough, the tool's Literals itself is replaced.
    """
    path = tmp_path / "literals.json"
    path.write_text(
        json.dumps(
            {
                "Duelist_unique_2.VALUE2": {
                    "value": 1410,
                    "verified": "2026-10-20",
                    "dump": "2026-09-01T00:00:00.000Z",
                    "why": "measured 470 x3",
                }
            }
        )
    )
    monkeypatch.setattr(tool, "Literals", lambda: Literals(path))
    monkeypatch.setattr(tool, "Dump", FakeDump)
    return path


def entries(path: Path) -> dict:
    return json.loads(path.read_text())


def today() -> str:
    return datetime.now(tz=UTC).date().isoformat()


# E6.1
def test_set_stores_the_value_with_its_provenance(literals_file: Path):
    tool.set_value("Cactus_unique", "VALUE1", 75.0, "Spike Super lifesteal")
    assert entries(literals_file)["Cactus_unique.VALUE1"] == {
        "value": 75,
        "verified": today(),
        "dump": DUMP_DATE,
        "why": "Spike Super lifesteal",
    }
    assert '"value": 75,' in literals_file.read_text()  # 75, not 75.0


def test_set_without_why_keeps_the_previous_one(literals_file: Path):
    tool.set_value("Duelist_unique_2", "VALUE2", 1440, None)
    entry = entries(literals_file)["Duelist_unique_2.VALUE2"]
    assert (entry["value"], entry["why"]) == (1440, "measured 470 x3")


def test_non_whole_values_are_kept_as_floats(literals_file: Path):
    tool.set_value("Card", "VALUE1", 12.5, "x")
    assert entries(literals_file)["Card.VALUE1"]["value"] == 12.5


# E6.2
def test_scale_multiplies_and_restamps(literals_file: Path):
    tool.scale("Duelist_unique_2", "VALUE2", 1.5, None)
    entry = entries(literals_file)["Duelist_unique_2.VALUE2"]
    assert entry["value"] == 2115
    assert (entry["verified"], entry["dump"]) == (today(), DUMP_DATE)
    assert entry["why"] == "measured 470 x3"


def test_scale_keeps_decimals_and_a_new_why(literals_file: Path):
    tool.scale("Duelist_unique_2", "VALUE2", 1.001, "patch 64")
    entry = entries(literals_file)["Duelist_unique_2.VALUE2"]
    assert (entry["value"], entry["why"]) == (1411.41, "patch 64")


# E6.3
def test_scale_refuses_an_unknown_literal_and_writes_nothing(literals_file: Path):
    before = literals_file.read_bytes()
    with pytest.raises(SystemExit) as exit:
        tool.scale("Nobody", "VALUE1", 2, None)
    assert exit.value.code == 1
    assert literals_file.read_bytes() == before


def test_a_missing_file_has_no_literals(tmp_path: Path):
    assert Literals(tmp_path / "missing.json").entries == {}


def test_save_keeps_the_file_readable_in_a_diff(tmp_path: Path):
    literals = Literals(tmp_path / "literals.json")
    literals.entries = {"Card.VALUE1": {"value": 1, "why": "dégâts"}}
    literals.save()
    assert (tmp_path / "literals.json").read_text() == (
        '{\n  "Card.VALUE1": {\n    "value": 1,\n    "why": "dégâts"\n  }\n}\n'
    )


def test_a_crash_while_saving_leaves_the_previous_file_intact(
    literals_file: Path, monkeypatch: pytest.MonkeyPatch
):
    before = literals_file.read_bytes()

    def crash(self, target):
        raise OSError("disk full")

    monkeypatch.setattr(Path, "replace", crash)
    with pytest.raises(OSError):
        tool.set_value("Cactus_unique", "VALUE1", 75, "x")
    assert literals_file.read_bytes() == before


# E6.5 (on the pinned dump: needs the real corpus to know which literals still fire)
def test_check_flags_unused_and_stale_literals(
    dump, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
):
    real = json.loads(paths.LITERALS.read_text())
    used_key = "Duelist_unique_2.VALUE2"
    path = tmp_path / "literals.json"
    path.write_text(
        json.dumps(
            {
                used_key: {**real[used_key], "dump": dump.generated_at()},
                "ShotgunGirl_unique.VALUE9": {"value": 1, "dump": ""},
                "Cactus_unique.VALUE1": {**real["Cactus_unique.VALUE1"], "dump": "2025-01-01"},
            }
        )
    )
    monkeypatch.setattr(tool, "Literals", lambda: Literals(path))
    monkeypatch.setattr(tool, "Dump", lambda: dump)

    tool.check()
    out = capsys.readouterr().out
    assert "ShotgunGirl_unique.VALUE9  unused" in out
    assert f"{used_key}  unused" not in out
    assert "Cactus_unique.VALUE1  verified against an older dump" in out
    assert f"{used_key}  verified against an older dump" not in out
    assert "ShotgunGirl_unique.VALUE9  verified" not in out  # no dump date: never stale
