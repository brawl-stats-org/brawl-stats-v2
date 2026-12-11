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
        calls.append((battlelogs, snapshots, remote_fallback, verbose, monitor))
        return {"Players": 1}

    monkeypatch.setattr("player.fetch.run", run)
    monitor = Monitor()
    assert cli.cmd_fetch(args("fetch", "--snapshots", "-v"), monitor) == {"Players": 1}  # type: ignore[arg-type]
    assert calls == [(False, True, False, True, monitor)]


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


def test_upload_without_execute_is_a_dry_run(monkeypatch, capsys):
    calls = []

    def run(battlelogs, snapshots, artifacts, dry_run, verbose, monitor):
        calls.append((battlelogs, snapshots, artifacts, dry_run, verbose, monitor))
        return {}

    monkeypatch.setattr("player.upload.run", run)
    monitor = Monitor()
    cli.cmd_upload(args("upload", "--artifacts"), monitor)  # type: ignore[arg-type]
    cli.cmd_upload(args("upload", "--battlelogs", "--snapshots", "--execute", "-v"), monitor)  # type: ignore[arg-type]

    assert calls == [
        (False, False, True, True, False, monitor),
        (True, True, False, False, True, monitor),
    ]
    out = capsys.readouterr().out
    assert out.count("[DRY-RUN MODE]") == 1
    assert out.startswith("[DRY-RUN MODE]")  # printed for the first call, the dry run


def test_derive_passes_its_flags(monkeypatch):
    calls = []
    monkeypatch.setattr(
        "player.derive.run", lambda verbose, monitor: calls.append((verbose, monitor)) or {}
    )
    monitor = Monitor()

    cli.cmd_derive(args("derive", "-v"), monitor)  # type: ignore[arg-type]
    assert calls == [(True, monitor)]


def test_each_command_runs_its_own_function():
    assert args("fetch", "--battlelogs").run is cli.cmd_fetch
    assert args("derive").run is cli.cmd_derive
    assert args("upload", "--artifacts").run is cli.cmd_upload


def test_a_command_is_required():
    with pytest.raises(SystemExit):
        args()


@pytest.mark.parametrize(
    "argv",
    [
        ["fetch", "--snapshots"],
        ["fetch", "--battlelogs"],
        ["upload", "--artifacts"],
        ["upload", "--snapshots"],
    ],
)
def test_one_kind_of_data_is_enough(monkeypatch, argv):
    monkeypatch.setattr(sys, "argv", ["player", *argv])
    monkeypatch.setattr(cli, "run_pipeline", lambda name, run, notify_errors, notify_success: 0)

    assert cli.main() == 0


@pytest.mark.parametrize(
    "command, message",
    [
        ("fetch", "fetch: pass --battlelogs and/or --snapshots"),
        ("upload", "upload: pass --battlelogs, --snapshots and/or --artifacts"),
    ],
)
def test_the_missing_data_error_says_what_to_pass(monkeypatch, capsys, command, message):
    monkeypatch.setattr(sys, "argv", ["player", command])
    with pytest.raises(SystemExit):
        cli.main()
    assert capsys.readouterr().err.endswith(f"error: {message}\n")


def test_main_runs_the_command_under_the_contract(monkeypatch):
    seen = {}

    def run_pipeline(name, run, notify_errors, notify_success):
        seen.update(name=name, notify_errors=notify_errors, notify_success=notify_success)
        seen["result"] = run("the monitor")
        return 0

    def cmd_derive(args, monitor):
        return {"command": args.command, "monitor": monitor}

    monkeypatch.setattr(sys, "argv", ["player", "derive", "--notify-errors"])
    monkeypatch.setattr(cli, "run_pipeline", run_pipeline)
    monkeypatch.setattr(cli, "cmd_derive", cmd_derive)

    assert cli.main() == 0
    assert seen == {
        "name": "player derive",
        "notify_errors": True,
        "notify_success": False,
        "result": {"command": "derive", "monitor": "the monitor"},
    }
