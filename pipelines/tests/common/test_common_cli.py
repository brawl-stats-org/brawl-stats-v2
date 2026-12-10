"""The pipeline command contract (decision record 0001, section 4): exit codes, logs,
notifications only when asked. vm.py relies on it and reads nothing but exit codes."""

import argparse

import pytest

from common import cli


class FakeMonitor:
    """Records what run_pipeline logs and sends, instead of writing pipeline.log or calling ntfy."""

    instances: list["FakeMonitor"] = []

    def __init__(self, ntfy_topic: str | None = None):
        self.ntfy_topic = ntfy_topic
        self.infos: list[str] = []
        self.errors: list[str] = []
        self.ntfy: list[dict] = []
        self.successes: list[dict] = []
        FakeMonitor.instances.append(self)

    def log_info(self, message: str):
        self.infos.append(message)

    def log_error(self, message: str, error: Exception | None = None):
        self.errors.append(message)

    def send_ntfy(self, **notification):
        self.ntfy.append(notification)

    def notify_success(self, stats: dict):
        self.successes.append(stats)


@pytest.fixture
def monitor(monkeypatch: pytest.MonkeyPatch):
    """The monitor run_pipeline creates, available once it ran."""
    FakeMonitor.instances = []
    monkeypatch.setattr(cli, "PipelineMonitor", FakeMonitor)
    monkeypatch.setenv("NTFY_TOPIC", "test-topic")
    return lambda: FakeMonitor.instances[-1]


def failing(monitor):
    raise RuntimeError("R2 unreachable")


# E2.1
def test_success_returns_0_and_logs_start_and_end(monitor):
    assert cli.run_pipeline("reference fetch", lambda m: {"Files": 3}) == 0
    infos = monitor().infos
    assert infos[0] == "reference fetch started"
    assert "reference fetch complete" in infos[-1]


# E2.2
def test_failure_returns_1_instead_of_raising(monitor):
    assert cli.run_pipeline("reference fetch", failing) == 1
    assert "R2 unreachable" in monitor().errors[0]


# E2.3
def test_failure_notifies_with_script_and_error_only_when_asked(monitor):
    cli.run_pipeline("reference fetch", failing, notify_errors=True)
    (notification,) = monitor().ntfy
    assert "reference fetch" in notification["title"]
    assert "Script: reference fetch" in notification["message"]
    assert "R2 unreachable" in notification["message"]
    assert (notification["priority"], notification["tags"]) == ("high", ["warning", "x"])

    cli.run_pipeline("reference fetch", failing)
    assert monitor().ntfy == []


# E2.4
def test_success_notifies_with_stats_only_when_asked(monitor):
    cli.run_pipeline("player derive", lambda m: {"Files": 3}, notify_success=True)
    assert monitor().successes == [{"Script": "player derive", "Files": 3}]

    cli.run_pipeline("player derive", lambda m: {"Files": 3})
    assert monitor().successes == []


def test_success_never_sends_an_error_notification(monitor):
    cli.run_pipeline("player derive", lambda m: {}, notify_errors=True)
    assert monitor().ntfy == []


# E2.5
def test_ntfy_topic_only_used_when_a_notification_flag_is_set(monitor):
    cli.run_pipeline("player derive", lambda m: {})
    assert monitor().ntfy_topic is None
    cli.run_pipeline("player derive", lambda m: {}, notify_errors=True)
    assert monitor().ntfy_topic == "test-topic"


# E2.6
def test_ctrl_c_is_not_turned_into_exit_1(monitor):
    def interrupted(monitor):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        cli.run_pipeline("player fetch", interrupted)


def test_the_step_receives_the_monitor_it_logs_to(monitor):
    seen = []
    cli.run_pipeline("player fetch", lambda m: seen.append(m) or {})
    assert seen == [monitor()]


# E2.7
def test_pipeline_flags_default_to_off():
    parser = argparse.ArgumentParser(parents=[cli.pipeline_flags()])
    args = parser.parse_args([])
    assert (args.notify_errors, args.notify_success) == (False, False)
    args = parser.parse_args(["--notify-errors", "--notify-success"])
    assert (args.notify_errors, args.notify_success) == (True, True)
