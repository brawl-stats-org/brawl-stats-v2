"""The API client: what it sends, what it retries, what it raises. No network: `requests.get`
is replaced by a fake that answers from a queue."""

import pytest
import requests

from player import api


class FakeResponse:
    def __init__(self, status: int, body=None, text: str = ""):
        self.status_code = status
        self.ok = 200 <= status < 300
        self._body = body
        self.text = text or str(body)

    def json(self):
        if self._body is None:
            raise ValueError("no JSON")
        return self._body


class FakeGet:
    """Answers each call with the next queued response, or raises it if it is an exception."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls: list[dict] = []

    def __call__(self, url, headers, timeout):
        self.calls.append({"url": url, "headers": headers, "timeout": timeout})
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


@pytest.fixture
def http(monkeypatch):
    """Replaces the network: set `http.answers`, read `http.calls` and `http.sleeps`."""
    fake = FakeGet()
    fake.sleeps = []  # type: ignore[attr-defined]
    monkeypatch.setattr(api.requests, "get", fake)
    monkeypatch.setattr(api.time, "sleep", fake.sleeps.append)  # type: ignore[attr-defined]
    monkeypatch.setattr(api, "_config", lambda: ("https://api.test/v1", "token"))
    return fake


def test_a_call_sends_the_token_and_a_timeout(http):
    http.answers = [FakeResponse(200, {"tag": "#A"})]

    assert api.api_call("players/%23A").json() == {"tag": "#A"}
    assert http.calls == [
        {
            "url": "https://api.test/v1/players/%23A",
            "headers": {"Accept": "application/json", "Authorization": "Bearer token"},
            "timeout": api.TIMEOUT,
        }
    ]
    assert http.sleeps == []


def test_through_the_proxy_no_token_is_sent(http, monkeypatch):
    monkeypatch.setattr(api, "_config", lambda: ("http://proxy:8080", None))
    http.answers = [FakeResponse(200, {})]

    api.api_call("players/%23A")
    assert http.calls[0]["url"] == "http://proxy:8080/players/%23A"
    assert "Authorization" not in http.calls[0]["headers"]


@pytest.mark.parametrize("status", [429, 500, 502, 503, 504])
def test_a_transient_status_is_retried(http, status):
    http.answers = [FakeResponse(status, {"reason": "x"}), FakeResponse(200, {"ok": 1})]

    assert api.api_call("e").json() == {"ok": 1}
    assert len(http.calls) == 2
    assert http.sleeps == [2]


def test_a_network_error_is_retried(http):
    http.answers = [
        requests.ConnectionError("reset"),
        requests.Timeout("slow"),
        FakeResponse(200, {}),
    ]

    api.api_call("e")
    assert len(http.calls) == 3
    assert http.sleeps == [2, 4]


def test_a_lasting_failure_is_raised_after_the_last_attempt(http, monitor):
    http.answers = [FakeResponse(503, None, "down")] * 3

    with pytest.raises(Exception, match="API call failed after 3 attempts for e: .*503 - down"):
        api.api_call("e", monitor=monitor)
    assert len(http.calls) == 3
    assert http.sleeps == [2, 4]
    warnings = [message for kind, message in monitor.calls if kind == "log warning"]
    assert len(warnings) == 2
    assert warnings[0].startswith("API call attempt 1/3 failed for e:")
    assert warnings[0].endswith("Retrying in 2s...")


def test_not_found_raises_at_once(http):
    http.answers = [FakeResponse(404, {"reason": "notFound"})]

    with pytest.raises(api.NotFoundError, match="404"):
        api.api_call("players/%23A")
    assert len(http.calls) == 1


@pytest.mark.parametrize("status", [400, 403])
def test_other_errors_raise_at_once(http, status):
    http.answers = [FakeResponse(status, {"reason": "accessDenied"}, "denied")]

    with pytest.raises(Exception, match=f"API call failed for endpoint e: {status} - denied"):
        api.api_call("e")
    assert len(http.calls) == 1


def test_maintenance_raises_at_once(http):
    http.answers = [FakeResponse(503, {"reason": "inMaintenance"})]

    with pytest.raises(api.ApiMaintenanceError, match="maintenance"):
        api.api_call("e")
    assert len(http.calls) == 1


def test_an_error_body_that_is_not_json_is_not_maintenance(http):
    http.answers = [FakeResponse(403, None, "<html>")]

    with pytest.raises(Exception, match="403"):
        api.api_call("e")


def test_endpoints_encode_the_tag(http):
    http.answers = [FakeResponse(200, {"tag": "#A"}), FakeResponse(200, {"members": []})]

    assert api.fetch_player_data("#2L0U0PGRL") == {"tag": "#A"}
    assert api.fetch_club_data("#80QPP8V8P") == {"members": []}
    assert [call["url"] for call in http.calls] == [
        "https://api.test/v1/players/%232L0U0PGRL",
        "https://api.test/v1/clubs/%2380QPP8V8P",
    ]


def test_battlelog(http):
    http.answers = [FakeResponse(200, {"items": [{"battleTime": "T"}]})]

    assert api.fetch_battlelog("#A") == {"items": [{"battleTime": "T"}]}
    assert http.calls[0]["url"] == "https://api.test/v1/players/%23A/battlelog"


def test_a_battlelog_not_found_is_empty(http, monitor):
    # 404 for a player with no battle since the last reset (a game update): not an error.
    http.answers = [FakeResponse(404, {"reason": "notFound"})]

    assert api.fetch_battlelog("#A", monitor=monitor) == {"items": []}
    assert monitor.calls == [
        ("log warning", "Battlelog not found for #A (no battles since reset), treating as empty")
    ]


class TestConfig:
    @pytest.fixture(autouse=True)
    def env(self, monkeypatch):
        monkeypatch.setattr(api, "load_dotenv", lambda path: None)
        for name in ("BRAWL_STARS_PROXY_URL", "BRAWL_STARS_API_TOKEN"):
            monkeypatch.delenv(name, raising=False)
        api._config.cache_clear()
        yield
        api._config.cache_clear()

    def test_the_proxy_wins(self, monkeypatch):
        monkeypatch.setenv("BRAWL_STARS_PROXY_URL", "http://proxy:8080")
        monkeypatch.setenv("BRAWL_STARS_API_TOKEN", "token")
        assert api._config() == ("http://proxy:8080", None)

    def test_without_a_proxy_the_token_goes_to_the_official_api(self, monkeypatch):
        monkeypatch.setenv("BRAWL_STARS_API_TOKEN", "token")
        assert api._config() == (api.OFFICIAL_URL, "token")

    def test_neither_raises(self):
        with pytest.raises(ValueError, match="BRAWL_STARS_API_TOKEN not found"):
            api._config()


def test_three_network_errors_raise_the_last_one(http):
    http.answers = [requests.ConnectionError("reset")] * 2 + [requests.Timeout("too slow")]

    with pytest.raises(Exception, match="API call failed after 3 attempts for e: too slow"):
        api.api_call("e")


@pytest.mark.parametrize("call", [api.fetch_player_data, api.fetch_club_data, api.fetch_battlelog])
def test_endpoints_pass_the_monitor_to_the_call(http, monitor, call):
    http.answers = [FakeResponse(503, {"reason": "x"}), FakeResponse(200, {"items": []})]

    call("#A", monitor=monitor)
    assert [kind for kind, *_ in monitor.calls] == ["log warning"]
