"""Dump: the few answers it computes rather than reads, on a dump written in a temp folder."""

import json
from pathlib import Path

from reference.core.dump import CDN_BASE, Dump


def write(path: Path, content: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content))


def test_locales_are_the_localization_files_plus_english(tmp_path: Path):
    for stem in ("texts", "texts_patch", "fr", "de"):
        write(tmp_path / "csv" / "localization" / f"{stem}.json", {"data": {}})
    write(tmp_path / "csv" / "localization" / "notes.txt", "")
    assert Dump(tmp_path).locales() == ["de", "en", "fr"]


def test_generated_at_comes_from_the_cards_metadata(tmp_path: Path):
    cards = tmp_path / "csv" / "csv_logic" / "cards.json"
    write(cards, {"metadata": {"generatedAt": "2026-10-03"}, "data": {}})
    assert Dump(tmp_path).generated_at() == "2026-10-03"
    write(cards, {"data": {}})
    assert Dump(tmp_path).generated_at() == ""


def test_cdn_url_only_for_files_the_cdn_has(tmp_path: Path):
    write(tmp_path / "cdn.json", {"files": ["brawlers/1.png"]})
    dump = Dump(tmp_path)
    assert dump.cdn_url("brawlers", 1) == f"{CDN_BASE}/brawlers/1.png"
    assert dump.cdn_url("brawlers", 2) is None
