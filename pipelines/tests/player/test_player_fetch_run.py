"""`player fetch` end to end, against a fake API: what a run collects, retries, writes and
reports when players or clubs fail. No network, files in a temp folder."""

import gzip
import json
from datetime import datetime, timezone

import pytest
from fake_s3 import FakeS3

from common import paths as common_paths
from player import fetch, paths
from player.api import ApiMaintenanceError

NOW = datetime.now(timezone.utc)
RECENT = NOW.strftime("%Y%m%dT%H%M%S.000Z")


class FakeApi:
    """Answers like the API. `fail[(kind, tag)]` is how many of the next calls raise."""

    def __init__(self, members: dict[str, str]):
        self.members = members
        self.fail: dict[tuple[str, str], int] = {}
        self.maintenance_at: tuple[str, str] | None = None
        self.calls: list[tuple[str, str]] = []

    def _answer(self, kind: str, tag: str):
        self.calls.append((kind, tag))
        if self.maintenance_at == (kind, tag):
            raise ApiMaintenanceError("Brawl API in maintenance")
        if self.fail.get((kind, tag), 0) > 0:
            self.fail[(kind, tag)] -= 1
            raise Exception(f"API call failed for {kind} {tag}: 503")

    def club(self, tag, monitor=None):
        self._answer("club", tag)
        return {"tag": tag, "members": [{"tag": t, "name": n} for t, n in self.members.items()]}

    def battlelog(self, tag, monitor=None):
        self._answer("battlelog", tag)
        return {"items": [{"battleTime": RECENT, "battle": {"owner": tag}}]}

    def profile(self, tag, monitor=None):
        self._answer("profile", tag)
        return {"tag": tag, "name": f"name of {tag}"}


@pytest.fixture
def api(tmp_path, monkeypatch) -> FakeApi:
    """Club #C with members #A and #B, and #D tracked on its own."""
    data = tmp_path / "data"
    monkeypatch.setattr(common_paths, "DATA", data)
    monkeypatch.setattr(paths, "RAW_BATTLELOGS", data / "raw" / "battlelogs")
    monkeypatch.setattr(paths, "RAW_SNAPSHOTS", data / "raw" / "snapshots")
    tracked = tmp_path / "tracked.json"
    tracked.write_text(json.dumps({"clubs": ["#C"], "players": ["#D"]}))
    monkeypatch.setattr(paths, "TRACKED", tracked)

    fake = FakeApi({"#A": "a", "#B": "b"})
    monkeypatch.setattr(fetch, "fetch_club_data", fake.club)
    monkeypatch.setitem(fetch.MODES, "battlelogs", fake.battlelog)
    monkeypatch.setitem(fetch.MODES, "snapshots", fake.profile)
    return fake


def battlelogs_today() -> dict:
    with gzip.open(paths.battlelogs_file(paths.utc_day()), "rt") as f:
        return json.load(f)


def snapshots_today() -> dict:
    with gzip.open(paths.snapshots_file(paths.utc_day()), "rt") as f:
        return json.load(f)


def write_gz(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "wt") as f:
        json.dump(data, f)


def test_every_player_collected(api, monitor):
    stats = fetch.run(battlelogs=True, snapshots=True, monitor=monitor)

    assert sorted(battlelogs_today()) == ["#A", "#B", "#D"]
    assert [p["tag"] for p in snapshots_today()["players"]] == ["#A", "#B", "#D"]
    assert stats["Players"] == 3
    assert stats["Failed"] == 0
    assert not [call for call in monitor.calls if call[0] in ("warning", "error")]


def test_players_are_fetched_in_tag_order(api):
    fetch.run(battlelogs=True, snapshots=False)

    assert [tag for kind, tag in api.calls if kind == "battlelog"] == ["#A", "#B", "#D"]


def test_a_failure_is_retried_at_the_end_of_the_run(api, monitor):
    api.fail[("battlelog", "#A")] = 1

    stats = fetch.run(battlelogs=True, snapshots=False, monitor=monitor)

    assert [tag for kind, tag in api.calls if kind == "battlelog"] == ["#A", "#B", "#D", "#A"]
    assert "#A" in battlelogs_today()
    assert stats["Failed"] == 0
    failures = [call for call in monitor.calls if "Failed to fetch" in str(call)]
    assert failures == [
        (
            "log warning",
            "Failed to fetch battlelogs #A: API call failed for battlelog #A: 503"
            " (retried at the end of the run)",
        )
    ]
    assert not [call for call in monitor.calls if call[0] in ("error", "warning")]


def test_a_player_failing_twice_does_not_stop_the_others(api, monitor):
    api.fail[("battlelog", "#B")] = 2

    stats = fetch.run(battlelogs=True, snapshots=False, monitor=monitor)

    assert sorted(battlelogs_today()) == ["#A", "#D"]
    assert stats["Failed"] == 1
    [warning] = [call for call in monitor.calls if call[0] == "warning"]
    assert warning == (
        "warning",
        "Collection incomplete",
        "Script: player fetch\nBattlelogs: 1/3 players failed: #B (b)",
    )


def test_a_player_who_failed_keeps_the_battles_already_in_todays_file(api):
    write_gz(
        paths.battlelogs_file(paths.utc_day()),
        {"#B": {"items": [{"battleTime": "earlier"}]}},
    )
    api.fail[("battlelog", "#B")] = 2

    fetch.run(battlelogs=True, snapshots=False)

    assert battlelogs_today()["#B"] == {"items": [{"battleTime": "earlier"}]}


def test_a_failed_snapshot_is_named_from_the_last_snapshot(api, monitor):
    write_gz(
        paths.snapshots_file("2026-01-01"),
        {"timestamp": "2026-01-01T21:00:00Z", "players": [{"tag": "#D", "name": "Dee"}]},
    )
    api.fail[("profile", "#D")] = 2

    fetch.run(battlelogs=False, snapshots=True, monitor=monitor)

    assert [p["tag"] for p in snapshots_today()["players"]] == ["#A", "#B"]
    [warning] = [call for call in monitor.calls if call[0] == "warning"]
    assert warning[2].endswith("Snapshots: 1/3 players failed: #D (Dee)")


def test_every_player_failing_raises_and_writes_nothing(api):
    write_gz(paths.battlelogs_file(paths.utc_day()), {"#A": {"items": [{"battleTime": "kept"}]}})
    for tag in ("#A", "#B", "#D"):
        api.fail[("battlelog", tag)] = 2

    with pytest.raises(Exception, match="Nothing collected for battlelogs: every player failed"):
        fetch.run(battlelogs=True, snapshots=False)
    assert battlelogs_today() == {"#A": {"items": [{"battleTime": "kept"}]}}


def test_one_mode_failing_entirely_still_writes_the_other(api):
    for tag in ("#A", "#B", "#D"):
        api.fail[("battlelog", tag)] = 2

    with pytest.raises(Exception, match="Nothing collected for battlelogs"):
        fetch.run(battlelogs=True, snapshots=True)
    assert len(snapshots_today()["players"]) == 3
    assert not paths.battlelogs_file(paths.utc_day()).exists()


def test_a_club_that_answers_at_the_end_has_its_members_collected(api, monitor):
    api.fail[("club", "#C")] = 1

    stats = fetch.run(battlelogs=True, snapshots=True, monitor=monitor)

    assert sorted(battlelogs_today()) == ["#A", "#B", "#D"]
    assert len(snapshots_today()["players"]) == 3
    assert stats["Players"] == 3
    assert stats["Failed"] == 0


def test_a_club_failing_twice_still_collects_the_others(api, monitor):
    api.fail[("club", "#C")] = 2

    stats = fetch.run(battlelogs=True, snapshots=False, monitor=monitor)

    assert sorted(battlelogs_today()) == ["#D"]
    assert stats["Failed"] == 1
    [warning] = [call for call in monitor.calls if call[0] == "warning"]
    assert warning[2] == "Script: player fetch\nClubs failed (members not collected): #C"


def test_no_player_at_all_raises(api, monkeypatch, tmp_path):
    tracked = tmp_path / "only_club.json"
    tracked.write_text(json.dumps({"clubs": ["#C"], "players": []}))
    monkeypatch.setattr(paths, "TRACKED", tracked)
    api.fail[("club", "#C")] = 2

    with pytest.raises(Exception, match=r"No player to collect: every club failed \(#C\)"):
        fetch.run(battlelogs=True, snapshots=False)


def test_maintenance_writes_what_was_collected_then_propagates(api):
    api.maintenance_at = ("battlelog", "#B")

    with pytest.raises(ApiMaintenanceError):
        fetch.run(battlelogs=True, snapshots=False)
    assert sorted(battlelogs_today()) == ["#A"]


def test_remote_fallback_merges_into_the_remote_copy(api, s3: FakeS3):
    key = f"raw/battlelogs/{paths.utc_day()}.json.gz"
    s3.objects[key] = gzip.compress(json.dumps({"#Z": {"items": [{"battleTime": "r"}]}}).encode())

    fetch.run(battlelogs=True, snapshots=False, remote_fallback=True)

    assert sorted(battlelogs_today()) == ["#A", "#B", "#D", "#Z"]


def test_without_remote_fallback_a_missing_file_starts_empty(api, s3: FakeS3, monitor):
    key = f"raw/battlelogs/{paths.utc_day()}.json.gz"
    s3.objects[key] = gzip.compress(json.dumps({"#Z": {"items": []}}).encode())

    fetch.run(battlelogs=True, snapshots=False, monitor=monitor)

    assert "#Z" not in battlelogs_today()
    assert any(
        "no remote fallback, starting empty" in call[1]
        for call in monitor.calls
        if call[0] == "log warning"
    )
