"""`uv run reference ...`: every documented command (docs/reference/commands.md) reaches
its own function, and the pipeline commands follow the common.cli contract."""

import sys
from typing import cast

import pytest

from common import cli as common_cli
from common.pipeline_monitor import PipelineMonitor
from reference import cli


class FakeDump:
    """The parser only asks the dump for its locales."""

    def locales(self) -> list[str]:
        return ["en", "fr"]


class SilentMonitor:
    def __init__(self, ntfy_topic: str | None = None):
        pass

    def log_info(self, message: str):
        pass

    def log_error(self, message: str, error: Exception | None = None):
        pass


@pytest.fixture(autouse=True)
def no_dump(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(cli, "Dump", FakeDump)


def parse(*argv: str):
    return cli.parser().parse_args(argv)


# E3.1, E3.2: one row per command of docs/reference/commands.md
@pytest.mark.parametrize(
    ("argv", "handler", "pipeline"),
    [
        (["fetch", "--full"], "cmd_fetch", True),
        (["derive", "fr"], "cmd_derive", True),
        (["upload", "--execute"], "cmd_upload", True),
        (["review", "shelly", "--positional"], "cmd_review", False),
        (["review", "--check"], "cmd_review", False),
        (["trace", "TID_X_DESC", "card.Value"], "cmd_trace", False),
        (["coverage"], "cmd_coverage", False),
        (["check-texts", "en"], "cmd_check_texts", False),
        (["literals", "list"], "cmd_literals", False),
        (["literals", "set", "Card", "VALUE1", "50", "--why", "x"], "cmd_literals", False),
        (["literals", "scale", "Card", "VALUE1", "1.5"], "cmd_literals", False),
        (["history", "checkout", "2026-11-13T151935Z", "out"], "cmd_history", False),
    ],
)
def test_each_command_reaches_its_function(argv, handler, pipeline):
    args = parse(*argv)
    assert args.run is getattr(cli, handler)
    assert args.pipeline is pipeline


def test_history_checkout_arguments_do_not_shadow_the_dispatch():
    """Regression: a positional named `run` once replaced args.run, the function to call."""
    args = parse("history", "checkout", "2026-11-13T151935Z", "out")
    assert (args.run_name, args.out) == ("2026-11-13T151935Z", "out")
    assert callable(args.run)


@pytest.mark.parametrize("action", ["list", "check"])
def test_literals_actions_without_arguments(action):
    assert parse("literals", action).action == action


@pytest.mark.parametrize("action", ["set", "scale"])
def test_literals_set_and_scale_read_a_number(action):
    args = parse("literals", action, "Card", "VALUE1", "1.5", "--why", "patch notes")
    assert (args.action, args.card, args.token, args.number, args.why) == (
        action,
        "Card",
        "VALUE1",
        1.5,
        "patch notes",
    )


def test_trace_reads_the_description_and_the_token():
    args = parse("trace", "TID_X_DESC", "card.Value")
    assert (args.desc_tid, args.token) == ("TID_X_DESC", "card.Value")


def test_history_checkout_is_the_action():
    assert parse("history", "checkout", "2026-11-13T151935Z", "out").action == "checkout"


@pytest.mark.parametrize("argv", [[], ["literals"], ["history"]])
def test_a_command_group_without_its_subcommand_is_rejected(argv):
    with pytest.raises(SystemExit):
        parse(*argv)


# E3.3
def test_upload_is_a_dry_run_unless_execute():
    assert parse("upload").execute is False
    assert parse("upload", "--execute").execute is True


# E3.4
def test_derive_rejects_an_unknown_locale():
    with pytest.raises(SystemExit):
        parse("derive", "xx")


def test_pipeline_commands_take_the_notification_flags():
    args = parse("fetch", "--notify-errors", "--notify-success")
    assert (args.notify_errors, args.notify_success) == (True, True)


# E3.5
def test_a_failing_pipeline_command_exits_1(monkeypatch: pytest.MonkeyPatch):
    def broken(args, monitor):
        raise RuntimeError("BrawlAPI down")

    monkeypatch.setattr(cli, "cmd_fetch", broken)
    monkeypatch.setattr(common_cli, "PipelineMonitor", SilentMonitor)
    monkeypatch.setattr(sys, "argv", ["reference", "fetch"])
    assert cli.main() == 1


def test_a_successful_pipeline_command_exits_0(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(cli, "cmd_derive", lambda args, monitor: {"Steps": 9})
    monkeypatch.setattr(common_cli, "PipelineMonitor", SilentMonitor)
    monkeypatch.setattr(sys, "argv", ["reference", "derive"])
    assert cli.main() == 0


def test_main_hands_a_pipeline_command_to_the_contract(monkeypatch: pytest.MonkeyPatch):
    calls = []

    def fake_run_pipeline(name, run, notify_errors, notify_success):
        calls.append((name, notify_errors, notify_success, run("the monitor")))
        return 0

    monkeypatch.setattr(cli, "run_pipeline", fake_run_pipeline)
    monkeypatch.setattr(cli, "cmd_upload", lambda args, monitor: (args.command, monitor))
    monkeypatch.setattr(sys, "argv", ["reference", "upload", "--notify-errors"])
    assert cli.main() == 0
    assert calls == [("reference upload", True, False, ("upload", "the monitor"))]


def test_main_runs_an_interactive_tool_with_its_arguments(monkeypatch: pytest.MonkeyPatch):
    seen = []
    monkeypatch.setattr(cli, "cmd_history", lambda args: seen.append(args.run_name))
    monkeypatch.setattr(sys, "argv", ["reference", "history", "checkout", "run1", "out"])
    assert cli.main() == 0
    assert seen == ["run1"]


def test_a_failing_interactive_tool_raises(monkeypatch: pytest.MonkeyPatch):
    def broken(args):
        raise ValueError("unknown run")

    monkeypatch.setattr(cli, "cmd_history", broken)
    monkeypatch.setattr(sys, "argv", ["reference", "history", "checkout", "nope", "out"])
    with pytest.raises(ValueError, match="unknown run"):
        cli.main()


class Recorder:
    """Stands in for the function a command calls, and keeps its arguments."""

    def __init__(self, returns=None):
        self.calls = []
        self.returns = returns

    def __call__(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        return self.returns


MONITOR = cast(PipelineMonitor, object())
"""A monitor the commands only pass along: the real one is a singleton writing pipeline.log."""


def test_fetch_forwards_full(monkeypatch: pytest.MonkeyPatch):
    from reference.fetch import run

    fake = Recorder(returns={"Files": 3})
    monkeypatch.setattr(run, "run", fake)
    assert cli.cmd_fetch(parse("fetch", "--full"), monitor=MONITOR) == {"Files": 3}
    assert fake.calls == [((), {"full": True})]


@pytest.mark.parametrize(
    ("argv", "locales"), [(["derive", "en"], ["en"]), (["derive"], ["fr", "en"])]
)
def test_derive_forwards_its_locales_or_the_defaults(
    monkeypatch: pytest.MonkeyPatch, argv, locales
):
    from reference.derive import pipeline

    fake = Recorder(returns={"Steps": 9})
    monkeypatch.setattr(pipeline, "run", fake)
    assert cli.cmd_derive(parse(*argv), monitor=MONITOR) == {"Steps": 9}
    assert fake.calls == [((locales,), {})]


@pytest.mark.parametrize(
    ("argv", "dry_run", "verbose"),
    [
        (["upload"], True, False),
        (["upload", "--execute"], False, False),
        (["upload", "--verbose"], True, True),
        (["upload", "-v"], True, True),
    ],
)
def test_upload_forwards_execute_and_verbose(
    monkeypatch: pytest.MonkeyPatch, argv, dry_run, verbose
):
    from reference import upload

    fake = Recorder(returns={"Uploaded": 2})
    monkeypatch.setattr(upload, "run", fake)
    assert cli.cmd_upload(parse(*argv), monitor=MONITOR) == {"Uploaded": 2}
    assert fake.calls == [((), {"dry_run": dry_run, "verbose": verbose, "monitor": MONITOR})]


def test_upload_warns_only_on_a_dry_run(monkeypatch: pytest.MonkeyPatch, capsys):
    from reference import upload

    monkeypatch.setattr(upload, "run", Recorder())
    cli.cmd_upload(parse("upload"), monitor=MONITOR)
    assert "[DRY-RUN MODE]" in capsys.readouterr().out
    cli.cmd_upload(parse("upload", "--execute"), monitor=MONITOR)
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize(
    ("argv", "generate", "check"),
    [
        (["review", "shelly", "--positional"], [(("shelly", True), {})], []),
        (["review"], [(("", False), {})], []),
        (["review", "--check"], [], [((), {})]),
    ],
)
def test_review_generates_or_checks(monkeypatch: pytest.MonkeyPatch, argv, generate, check):
    from reference.tools import review

    fake_generate, fake_check = Recorder(), Recorder()
    monkeypatch.setattr(review, "generate", fake_generate)
    monkeypatch.setattr(review, "check", fake_check)
    cli.cmd_review(parse(*argv))
    assert (fake_generate.calls, fake_check.calls) == (generate, check)


@pytest.mark.parametrize(
    ("argv", "called", "arguments"),
    [
        (["literals", "list"], "list_entries", ()),
        (["literals", "check"], "check", ()),
        (
            ["literals", "set", "Card", "VALUE1", "50", "--why", "x"],
            "set_value",
            ("Card", "VALUE1", 50.0, "x"),
        ),
        (
            ["literals", "scale", "Card", "VALUE1", "1.5", "--why", "y"],
            "scale",
            ("Card", "VALUE1", 1.5, "y"),
        ),
    ],
)
def test_literals_calls_one_action(monkeypatch: pytest.MonkeyPatch, argv, called, arguments):
    from reference.tools import literals

    fakes = {name: Recorder() for name in ("list_entries", "check", "set_value", "scale")}
    for name, fake in fakes.items():
        monkeypatch.setattr(literals, name, fake)
    cli.cmd_literals(parse(*argv))
    assert {name: fake.calls for name, fake in fakes.items() if fake.calls} == {
        called: [(arguments, {})]
    }


def test_history_checks_out_one_run_from_the_archive(monkeypatch: pytest.MonkeyPatch):
    from pathlib import Path

    from reference.core import paths
    from reference.fetch import history

    fake = Recorder(returns=4)
    monkeypatch.setattr(history, "checkout", fake)
    cli.cmd_history(parse("history", "checkout", "run1", "out"))
    assert fake.calls == [((paths.HISTORY, "run1", Path("out")), {})]


def test_trace_forwards_the_description_and_the_token(monkeypatch: pytest.MonkeyPatch):
    from reference.tools import trace

    fake = Recorder()
    monkeypatch.setattr(trace, "trace", fake)
    cli.cmd_trace(parse("trace", "TID_X_DESC", "card.Value"))
    assert fake.calls == [(("TID_X_DESC", "card.Value"), {})]


@pytest.mark.parametrize(
    ("argv", "audited"), [(["check-texts", "en"], ["en"]), (["check-texts"], ["de", "fr"])]
)
def test_check_texts_audits_its_locales_or_the_generated_ones(
    monkeypatch: pytest.MonkeyPatch, argv, audited
):
    from reference.tools import check_texts

    fake = Recorder()
    monkeypatch.setattr(check_texts, "audit", fake)
    monkeypatch.setattr(check_texts, "generated_locales", lambda: ["de", "fr"])
    cli.cmd_check_texts(parse(*argv))
    assert fake.calls == [((locale,), {}) for locale in audited]
