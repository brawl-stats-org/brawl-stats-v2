"""`reference fetch` against a fake BrawlAPI (docs/reference/workflow/fetch-history.md):
conditional GETs, what gets archived, write order, the report."""

import json
import re
import time
from pathlib import Path

import httpx
import pytest

from reference.core import paths
from reference.fetch import history as history_module
from reference.fetch import run as run_module
from reference.fetch.http import CDN_TREE_URL
from reference.fetch.run import State, compare

V1 = ["brawlers", "maps", "gamemodes", "icons"]


class FakeApi:
    """BrawlAPI and the GitHub tree, honoring If-None-Match like the real servers."""

    def __init__(self):
        self.version = {name: 1 for name in [*V1, "cdn", "cards"]}
        self.types = {"Name": "string", "Damage": "int"}
        self.cdn_truncated = False
        self.requests: list[httpx.Request] = []

    def etag(self, name: str) -> str:
        return f'"{name}-{self.version[name]}"'

    def respond(self, name: str, request: httpx.Request, body: object) -> httpx.Response:
        if request.headers.get("If-None-Match") == self.etag(name):
            return httpx.Response(304)
        return httpx.Response(200, json=body, headers={"ETag": self.etag(name)})

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        url = str(request.url)
        if url == CDN_TREE_URL:
            tree = [
                {"type": "blob", "path": f"brawlers/{self.version['cdn']}.png"},
                {"type": "blob", "path": "README.md"},
                {"type": "tree", "path": "brawlers"},
            ]
            return self.respond("cdn", request, {"truncated": self.cdn_truncated, "tree": tree})
        path = request.url.path
        if path == "/game":
            return httpx.Response(200, json=["csv_logic/cards"])
        if path.startswith("/v1/"):
            name = path.removeprefix("/v1/")
            return self.respond(name, request, {"list": [{"name": name, "v": self.version[name]}]})
        if path == "/v2/raw/csv_logic/cards":
            body = {
                "metadata": {"generatedAt": "2026-10-03", "types": self.types},
                "data": {"Card": {"Damage": self.version["cards"]}},
            }
            return self.respond("cards", request, body)
        return httpx.Response(404)

    def if_none_match(self, path: str) -> str | None:
        """The ETag sent with the last request for `path`."""
        sent = [r for r in self.requests if r.url.path == path or str(r.url) == path]
        return sent[-1].headers.get("If-None-Match")


@pytest.fixture
def raw(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """data/raw/brawlify/ in a temp folder."""
    data = tmp_path / "brawlify"
    monkeypatch.setattr(paths, "DATA", data)
    monkeypatch.setattr(paths, "CSV", data / "csv")
    monkeypatch.setattr(paths, "HISTORY", data / "history")
    monkeypatch.setattr(paths, "ETAGS", data / "etags.json")
    return data


@pytest.fixture
def api(monkeypatch: pytest.MonkeyPatch) -> FakeApi:
    fake = FakeApi()
    real_client = httpx.Client

    def client(**kw):
        assert kw.get("timeout"), "without a timeout, a stuck server hangs the VM run"
        return real_client(transport=httpx.MockTransport(fake), **kw)

    monkeypatch.setattr(run_module.httpx, "Client", client)

    # A run is named after the second it starts: hand out distinct names to back-to-back runs,
    # after checking the real name has the shape `history checkout RUN` and pinned.py use.
    names = iter(f"2026-12-0{day}T210000Z" for day in range(1, 10))
    real_strftime = time.strftime

    def strftime(fmt, t=None):
        assert t is not None, "a run name from local time"
        assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d{6}Z", real_strftime(fmt, t))
        return next(names)

    monkeypatch.setattr(run_module.time, "strftime", strftime)
    return fake


def index(raw: Path) -> list[dict]:
    path = raw / "history" / "index.json"
    return json.loads(path.read_text())["runs"] if path.exists() else []


# E4.1
def test_compare(tmp_path: Path):
    local = tmp_path / "a.json"
    assert compare(local, None) == (State.SAME, None)
    state, data = compare(local, {"a": 1})
    assert state == State.NEW and data
    local.write_bytes(data)
    assert compare(local, {"a": 1})[0] == State.SAME
    assert compare(local, {"a": 2})[0] == State.CHANGED


def test_first_fetch_writes_and_archives_everything(raw: Path, api: FakeApi):
    stats = run_module.run()
    files = ["brawlers.json", "maps.json", "gamemodes.json", "icons.json", "cdn.json"]
    for name in files:
        assert (raw / name).exists()
    assert (raw / "csv" / "csv_logic" / "cards.json").exists()
    (run,) = index(raw)
    assert sorted(run["files"]) == sorted([*files, "csv/csv_logic/cards.json"])
    assert run["generatedAt"] == ["2026-10-03"]
    assert (stats["Files"], stats["New"], stats["Changed"]) == (6, 6, 0)
    assert stats["Schema changes"] == "none"
    assert re.fullmatch(r"\d+\.\ds", str(stats["Duration"]))
    assert float(str(stats["Duration"])[:-1]) < 60
    assert json.loads((raw / "cdn.json").read_text()) == {"files": ["brawlers/1.png"]}


# E4.3, E4.5
def test_unchanged_dump_sends_etags_archives_nothing_and_rewrites_nothing(raw: Path, api: FakeApi):
    run_module.run()
    cards = raw / "csv" / "csv_logic" / "cards.json"
    mtime = cards.stat().st_mtime_ns

    stats = run_module.run()
    assert api.if_none_match("/v2/raw/csv_logic/cards") == '"cards-1"'
    assert api.if_none_match(CDN_TREE_URL) == '"cdn-1"'
    assert len(index(raw)) == 1
    assert cards.stat().st_mtime_ns == mtime
    assert (stats["New"], stats["Changed"]) == (0, 0)


# E4.4, E4.8
def test_a_changed_table_is_archived_in_a_new_run_with_its_schema_change(raw: Path, api: FakeApi):
    run_module.run()
    api.version["cards"] = 2
    api.types = {"Name": "string", "Damage": "float", "Speed": "int"}

    stats = run_module.run()
    first, second = index(raw)
    assert second["files"] == ["csv/csv_logic/cards.json"]
    assert json.loads((raw / "csv" / "csv_logic" / "cards.json").read_text())["data"] == {
        "Card": {"Damage": 2}
    }
    assert stats["Changed"] == 1
    assert stats["Schema changes"] == "csv_logic/cards"


# E4.5
def test_a_deleted_file_is_downloaded_again_not_answered_by_304(raw: Path, api: FakeApi):
    run_module.run()
    (raw / "maps.json").unlink()
    run_module.run()
    assert api.if_none_match("/v1/maps") is None
    assert (raw / "maps.json").exists()


# E4.3: a 200 with identical content (what --full gets) must not rewrite the file either
def test_an_identical_download_does_not_rewrite_the_file(raw: Path, api: FakeApi):
    run_module.run()
    cards = raw / "csv" / "csv_logic" / "cards.json"
    mtime = cards.stat().st_mtime_ns
    stats = run_module.run(full=True)
    assert cards.stat().st_mtime_ns == mtime
    assert len(index(raw)) == 1
    assert (stats["New"], stats["Changed"]) == (0, 0)


# E4.7
def test_full_ignores_the_stored_etags(raw: Path, api: FakeApi):
    run_module.run()
    run_module.run(full=True)
    assert api.if_none_match("/v2/raw/csv_logic/cards") is None


# E4.4 edge: a 304 on a file no run ever archived
def test_a_current_file_missing_from_the_history_is_archived_from_disk(raw: Path, api: FakeApi):
    run_module.run()
    (raw / "history" / "index.json").unlink()
    run_module.run()
    assert api.if_none_match("/v1/brawlers") == '"brawlers-1"'
    (run,) = index(raw)
    assert "brawlers.json" in run["files"]


def writes_of_a_changed_fetch(
    raw: Path, api: FakeApi, monkeypatch: pytest.MonkeyPatch
) -> list[str]:
    """Every file the second fetch writes, in order, after one table changed."""
    run_module.run()
    api.version["cards"] = 2
    writes: list[str] = []
    real_write = run_module.write_atomic

    def recording(path: Path, data: bytes):
        writes.append(str(path.relative_to(raw)))
        real_write(path, data)

    monkeypatch.setattr(run_module, "write_atomic", recording)
    monkeypatch.setattr(history_module, "write_atomic", recording)
    run_module.run()
    return writes


# E4.2
def test_a_change_is_written_archive_then_index_then_data_file(
    raw: Path, api: FakeApi, monkeypatch: pytest.MonkeyPatch
):
    writes = writes_of_a_changed_fetch(raw, api, monkeypatch)
    cards = [w for w in writes if "cards" in w or w == "history/index.json"]
    assert cards[:3] == [
        "history/2026-12-02T210000Z/csv/csv_logic/cards.json.gz",
        "history/index.json",
        "csv/csv_logic/cards.json",
    ]


# E4.6
def test_etags_are_written_last(raw: Path, api: FakeApi, monkeypatch: pytest.MonkeyPatch):
    writes = writes_of_a_changed_fetch(raw, api, monkeypatch)
    assert writes[-1] == "etags.json"


def disk_size(*files: Path) -> int:
    return sum(file.stat().st_size for file in files)


def test_the_report_groups_files_by_folder_with_their_size_on_disk(raw: Path, api: FakeApi):
    v1 = [raw / f"{name}.json" for name in V1]
    cards = raw / "csv" / "csv_logic" / "cards.json"
    for _ in range(2):  # downloaded, then measured on disk after a 304
        fetch = run_module.FetchRun(full=False)
        fetch.run()
        assert {name: (g.files, g.size) for name, g in fetch.groups.items()} == {
            "v1": (4, disk_size(*v1)),
            "cdn": (1, disk_size(raw / "cdn.json")),
            "csv_logic": (1, disk_size(cards)),
        }


def test_the_report_counts_every_changed_file(raw: Path, api: FakeApi):
    run_module.run()
    api.version["maps"] = api.version["icons"] = 2
    fetch = run_module.FetchRun(full=False)
    fetch.run()
    assert (fetch.groups["v1"].new, fetch.groups["v1"].changed) == (0, 2)


def test_the_notification_lists_every_schema_change(monkeypatch: pytest.MonkeyPatch, raw: Path):
    def fake_run(fetch):
        fetch.schema_changes = [("csv_logic/cards", "+Speed"), ("csv_logic/skills", "-Range")]

    monkeypatch.setattr(run_module.FetchRun, "run", fake_run)
    stats = run_module.run()
    assert stats["Schema changes"] == "csv_logic/cards, csv_logic/skills"


def test_a_truncated_cdn_listing_fails_instead_of_hiding_images(raw: Path, api: FakeApi):
    api.cdn_truncated = True
    with pytest.raises(RuntimeError, match="CDN tree truncated by GitHub"):
        run_module.run()
