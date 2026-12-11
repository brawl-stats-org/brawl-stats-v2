"""`uv run player`: the flags each command takes, and what `fetch` does on maintenance."""

import sys

import pytest

from player import cli
from player.api import ApiMaintenanceError


class Monitor:
    def __init__(self):
        self.warnings: list[tuple[str, str]] = []

    def notify_warning(self, title, message):
        self.warnings.append((title, message))


def args(*argv: str):
    return cli.parser().parse_args(list(argv))


def test_fetch_flags():
    parsed = args("fetch", "--battlelogs", "--remote-fallback", "-v", "--notify-errors")
    assert (parsed.battlelogs, parsed.snapshots, parsed.remote_fallback) == (True, False, True)
    assert parsed.verbose and parsed.notify_errors
    assert parsed.run is cli.cmd_fetch


def test_upload_is_a_dry_run_without_execute():
    assert args("upload", "--artifacts").execute is False
    assert args("upload", "--artifacts", "--execute").execute is True


@pytest.mark.parametrize("argv", [["fetch"], ["upload"]])
def test_fetch_and_upload_need_something_to_do(monkeypatch, argv):
    monkeypatch.setattr(sys, "argv", ["player", *argv])
    with pytest.raises(SystemExit) as exit:
        cli.main()
    assert exit.value.code == 2


def test_fetch_passes_its_flags(monkeypatch):
    calls = []

    def run(battlelogs, snapshots, remote_fallback, verbose, monitor):
        calls.append((battlelogs, snapshots, remote_fallback, verbose))
        return {"Players": 1}

    monkeypatch.setattr("player.fetch.run", run)
    assert cli.cmd_fetch(args("fetch", "--snapshots", "-v"), Monitor()) == {"Players": 1}  # type: ignore[arg-type]
    assert calls == [(False, True, False, True)]


def test_maintenance_is_not_a_failure(monkeypatch):
    def run(*_, **__):
        raise ApiMaintenanceError("Brawl API in maintenance")

    monkeypatch.setattr("player.fetch.run", run)
    monitor = Monitor()

    assert cli.cmd_fetch(args("fetch", "--battlelogs"), monitor) == {"Skipped": "API maintenance"}  # type: ignore[arg-type]
    assert monitor.warnings == [
        ("API Maintenance", "Brawl API in maintenance, skipping data collection")
    ]


def test_main_returns_the_contract_exit_code(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["player", "derive"])
    monkeypatch.setattr(cli, "run_pipeline", lambda name, run, notify_errors, notify_success: 7)

    assert cli.main() == 7
