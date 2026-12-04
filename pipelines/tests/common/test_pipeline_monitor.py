"""PipelineMonitor: what reaches data/pipeline.log, the terminal and ntfy.

Expectations from docs/VM_DEPLOYMENT.md (ntfy Notifications) and the CLAUDE.md error
pattern: notifications are how a failed run is noticed, so their content is tested, and a
notification that cannot be sent never raises (it runs inside error handlers).
"""

import re

import pytest
import requests

from common import pipeline_monitor
from common.pipeline_monitor import PipelineMonitor


@pytest.fixture
def posts(monkeypatch) -> list[dict]:
    """Every ntfy request, instead of sending it."""
    sent = []

    def post(url, data, headers, timeout):
        sent.append({"url": url, "body": data.decode("utf-8"), "headers": headers})
        assert timeout, "without a timeout, an unreachable ntfy hangs the pipeline"

    monkeypatch.setattr(pipeline_monitor.requests, "post", post)
    return sent


@pytest.fixture
def make_monitor(tmp_path):
    """A fresh monitor per test: the class is a singleton, reset before and after."""
    PipelineMonitor._instance = None
    made = []

    def make(**kwargs) -> PipelineMonitor:
        kwargs.setdefault("log_file", tmp_path / "pipeline.log")
        made.append(PipelineMonitor(**kwargs))
        return made[-1]

    yield make
    for monitor in made:
        for handler in monitor.logger.handlers:
            handler.close()
    PipelineMonitor._instance = None


def log_text(monitor: PipelineMonitor) -> str:
    return monitor.log_file.read_text(encoding="utf-8")


def test_no_topic_sends_nothing(make_monitor, posts):
    monitor = make_monitor()
    monitor.send_ntfy("title", "message")
    assert posts == []


def test_default_server_is_ntfy_sh(make_monitor, posts):
    make_monitor(ntfy_topic="topic").send_ntfy("Title", "body")
    assert posts[0]["url"] == "https://ntfy.sh/topic"
    assert posts[0]["headers"]["Priority"] == "default"


def test_send_posts_title_priority_and_tags_to_the_topic(make_monitor, posts):
    monitor = make_monitor(ntfy_topic="topic", ntfy_server="https://ntfy.example/")
    monitor.send_ntfy("Title", "body é", priority="high", tags=["warning", "x"])
    assert posts == [
        {
            "url": "https://ntfy.example/topic",
            "body": "body é",
            "headers": {"Title": "Title", "Priority": "high", "Tags": "warning,x"},
        }
    ]


def test_send_without_tags_sends_no_tags_header(make_monitor, posts):
    make_monitor(ntfy_topic="topic").send_ntfy("Title", "body")
    assert "Tags" not in posts[0]["headers"]


def test_unreachable_ntfy_is_logged_not_raised(make_monitor, monkeypatch):
    def fail(*args, **kwargs):
        raise requests.ConnectionError("ntfy down")

    monkeypatch.setattr(pipeline_monitor.requests, "post", fail)
    monitor = make_monitor(ntfy_topic="topic")
    monitor.send_ntfy("title", "message")
    assert "Failed to send ntfy notification: ntfy down" in log_text(monitor)


def test_failure_names_the_stage_and_the_error(make_monitor, posts):
    monitor = make_monitor(ntfy_topic="topic")
    monitor.notify_failure("derive", ValueError("bad input"))
    [post] = posts
    assert post["headers"] == {
        "Title": "Pipeline Failed: derive",
        "Priority": "high",
        "Tags": "warning,x",
    }
    assert re.fullmatch(
        r"Stage: derive\nError: bad input\nTime: \d{4}/\d\d/\d\d \d\d:\d\d:\d\d", post["body"]
    )
    log = log_text(monitor)
    assert "Pipeline failure in derive: bad input" in log
    assert "ValueError: bad input" in log


def test_warning_is_logged_and_sent(make_monitor, posts, capsys):
    monitor = make_monitor(ntfy_topic="topic")
    monitor.notify_warning("R2 Unreachable", "Script: vm.py")
    [post] = posts
    assert post["body"] == "Script: vm.py"
    assert post["headers"] == {"Title": "R2 Unreachable", "Priority": "default", "Tags": "warning"}
    line = r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d{3} \[WARNING\] R2 Unreachable: Script: vm.py"
    assert re.fullmatch(line, log_text(monitor).strip())
    assert re.fullmatch(line, capsys.readouterr().err.strip())


def test_success_lists_one_stat_per_line(make_monitor, posts):
    monitor = make_monitor(ntfy_topic="topic")
    monitor.notify_success({"Script": "reference fetch", "files": 3})
    [post] = posts
    assert post["headers"] == {
        "Title": "Pipeline Completed",
        "Priority": "low",
        "Tags": "white_check_mark",
    }
    assert post["body"] == "Script: reference fetch\nfiles: 3"
    assert "Pipeline completed successfully: {'Script': 'reference fetch', 'files': 3}" in (
        log_text(monitor)
    )


def test_validation_that_holds_does_nothing(make_monitor, posts):
    make_monitor(ntfy_topic="topic").validate_or_abort(True, "never", "derive")
    assert posts == []


def test_failed_validation_notifies_then_raises(make_monitor, posts):
    monitor = make_monitor(ntfy_topic="topic")
    with pytest.raises(RuntimeError, match="no battles"):
        monitor.validate_or_abort(False, "no battles", "derive")
    assert posts[0]["headers"]["Title"] == "Pipeline Failed: derive"
    assert "Error: no battles\n" in posts[0]["body"]


def test_error_log_has_the_traceback_of_the_given_exception(make_monitor):
    """Not the exception being handled: validate_or_abort logs before raising, and a caller
    may log one error while handling another."""
    monitor = make_monitor()
    try:
        raise KeyError("being handled")
    except KeyError:
        monitor.log_error("failed", ValueError("the one to log"))
    log = log_text(monitor)
    assert "ValueError: the one to log" in log
    assert "being handled" not in log


def test_info_goes_to_the_file_only(make_monitor, capsys):
    monitor = make_monitor()
    monitor.log_info("quiet")
    assert "[INFO] quiet" in log_text(monitor)
    assert "quiet" not in capsys.readouterr().err


def test_log_folder_is_created(make_monitor, tmp_path):
    """A fresh clone has no data/ folder."""
    monitor = make_monitor(log_file=tmp_path / "data" / "logs" / "pipeline.log")
    monitor.log_info("first")
    assert "first" in log_text(monitor)


def test_second_construction_returns_the_first_monitor(make_monitor):
    first = make_monitor(ntfy_topic="first")
    assert make_monitor(ntfy_topic="second") is first
    assert first.ntfy_topic == "first"
