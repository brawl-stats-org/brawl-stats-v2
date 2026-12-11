import json

import pytest

from player import paths
from player.tracked import Tracked, load_tracked, normalize_tag


@pytest.mark.parametrize(
    "typed, tag",
    [
        ("#2L0U0PGRL", "#2L0U0PGRL"),
        ("#2l0u0pgrl", "#2L0U0PGRL"),
        ("  #2L0U0PGRL \n", "#2L0U0PGRL"),
        ("#ROGY0JUY2", "#R0GY0JUY2"),  # the letter O typed for a zero
        ("#rogyojuy2", "#R0GY0JUY2"),
    ],
)
def test_normalize_tag(typed: str, tag: str):
    assert normalize_tag(typed) == tag


def test_load_tracked_normalizes_every_tag(tmp_path, monkeypatch):
    tracked = tmp_path / "tracked.json"
    tracked.write_text(json.dumps({"clubs": ["#8oqpp8v8p"], "players": [" #ROGY ", "#2L0"]}))
    monkeypatch.setattr(paths, "TRACKED", tracked)

    assert load_tracked() == Tracked(clubs=["#80QPP8V8P"], players=["#R0GY", "#2L0"])
