"""vm.py, the production orchestrator: which steps run, in which order, with which flags, and
what a failure does. Expectations from docs/VM_DEPLOYMENT.md and docs/player/commands.md.

No step ever runs: subprocess.run is replaced for the whole module (autouse), so a test can
never start a real upload.
"""

import subprocess
from dataclasses import dataclass, field

import pytest
import vm

BATTLELOGS = ["uv", "run", "player", "fetch", "--battlelogs"]
SNAPSHOTS = ["uv", "run", "player", "fetch", "--snapshots"]
DERIVE = ["uv", "run", "player", "derive"]
UPLOAD_BATTLELOGS = ["uv", "run", "player", "upload", "--battlelogs", "--execute"]
UPLOAD_SNAPSHOTS = ["uv", "run", "player", "upload", "--snapshots", "--execute"]
UPLOAD_ARTIFACTS = ["uv", "run", "player", "upload", "--artifacts", "--execute"]
REFERENCE_FETCH = ["uv", "run", "reference", "fetch"]
REFERENCE_DERIVE = ["uv", "run", "reference", "derive"]
REFERENCE_UPLOAD = ["uv", "run", "reference", "upload", "--execute"]


@dataclass
class Steps:
    """The commands vm.py started. A command whose words include `fail` exits with 1."""

    run: list[list[str]] = field(default_factory=list)
    fail: list[str] | None = None
    timeout_for: list[str] | None = None

    def __call__(self, cmd: list[str], timeout: int) -> subprocess.CompletedProcess:
        self.run.append(list(cmd))
        if self.timeout_for and cmd[: len(self.timeout_for)] == self.timeout_for:
            raise subprocess.TimeoutExpired(cmd, timeout)
        failed = self.fail is not None and cmd[: len(self.fail)] == self.fail
        return subprocess.CompletedProcess(cmd, 1 if failed else 0)

    def without_flags(self) -> list[list[str]]:
        return [[word for word in cmd if word not in FLAGS] for cmd in self.run]


FLAGS = {"--notify-errors", "--notify-success", "-v", "--remote-fallback"}


@dataclass
class FakeMonitor:
    calls: list[tuple] = field(default_factory=list)

    def log_info(self, message):
        self.calls.append(("info", message))

    def log_warning(self, message):
        self.calls.append(("warning", message))

    def log_error(self, message, exc=None):
        self.calls.append(("error", message))

    def notify_warning(self, title, message):
        self.calls.append(("notify_warning", title, message))

    def notify_success(self, stats):
        self.calls.append(("notify_success", stats))

    def send_ntfy(self, title, message, priority="default", tags=None):
        self.calls.append(("ntfy", title, message, priority))

    def of(self, kind: str) -> list[tuple]:
        return [call for call in self.calls if call[0] == kind]


@pytest.fixture(autouse=True)
def steps(monkeypatch: pytest.MonkeyPatch) -> Steps:
    fake = Steps()
    monkeypatch.setattr(vm.subprocess, "run", fake)
    return fake


@pytest.fixture
def monitor(monkeypatch: pytest.MonkeyPatch) -> FakeMonitor:
    fake = FakeMonitor()
    monkeypatch.setattr(vm, "PipelineMonitor", lambda **kwargs: fake)
    return fake


@pytest.fixture
def r2(monkeypatch: pytest.MonkeyPatch) -> dict:
    """R2 answers unless `r2["down"]` is set. Counts the checks."""
    state = {"down": False, "checks": 0}

    def check_connection():
        state["checks"] += 1
        if state["down"]:
            raise ConnectionError("no route to R2")

    monkeypatch.setattr(vm.storage, "check_connection", check_connection)
    return state


def run_vm(monkeypatch: pytest.MonkeyPatch, *flags: str) -> int:
    monkeypatch.setattr("sys.argv", ["vm.py", *flags])
    return vm.main()


DAILY = ["--battlelogs", "--snapshots", "--reference", "--upload-r2", "--notify-errors"]


# --- Which steps run ---


def test_daily_run_starts_every_step_in_order(monkeypatch, steps, monitor, r2):
    assert run_vm(monkeypatch, *DAILY) == 0
    assert steps.run == [
        [*BATTLELOGS, "--remote-fallback", "--notify-errors"],
        [*UPLOAD_BATTLELOGS, "--notify-errors"],
        [*SNAPSHOTS, "--notify-errors"],
        [*UPLOAD_SNAPSHOTS, "--notify-errors"],
        [*DERIVE, "--notify-errors"],
        [*UPLOAD_ARTIFACTS, "--notify-errors"],
        [*REFERENCE_FETCH, "--notify-errors"],
        [*REFERENCE_DERIVE, "--notify-errors"],
        [*REFERENCE_UPLOAD, "--notify-errors"],
    ]


def test_verbose_and_notify_success_are_passed_on(monkeypatch, steps, monitor, r2):
    run_vm(monkeypatch, "--battlelogs", "--reference", "--upload-r2", "-v", "--notify-success")
    assert steps.run[0] == [*BATTLELOGS, "--remote-fallback", "-v"]
    assert steps.run[-1] == [*REFERENCE_UPLOAD, "-v", "--notify-success"]


def test_without_upload_r2_nothing_is_uploaded_but_r2_is_still_checked(
    monkeypatch, steps, monitor, r2
):
    """Battlelog collection reads today's file from R2 when it is missing locally."""
    assert run_vm(monkeypatch, "--battlelogs", "--snapshots", "--reference") == 0
    assert r2["checks"] == 1
    assert steps.without_flags() == [
        BATTLELOGS,
        SNAPSHOTS,
        DERIVE,
        REFERENCE_FETCH,
        REFERENCE_DERIVE,
    ]
    assert "--remote-fallback" in steps.run[0]


def test_a_run_needs_at_least_one_mode(monkeypatch, steps, monitor, r2):
    assert run_vm(monkeypatch, "--upload-r2") == 1
    assert steps.run == []


# --- R2 down: local-only ---


def test_r2_down_collects_without_fallback_and_uploads_nothing(monkeypatch, steps, monitor, r2):
    r2["down"] = True
    assert run_vm(monkeypatch, *DAILY) == 0
    assert steps.without_flags() == [
        BATTLELOGS,
        SNAPSHOTS,
        DERIVE,
        REFERENCE_FETCH,
        REFERENCE_DERIVE,
    ]
    assert "--remote-fallback" not in steps.run[0]
    [warning] = monitor.of("notify_warning")
    assert warning[1] == "R2 Unreachable"
    assert warning[2].startswith("Script: vm.py\n")
    assert "no route to R2" in warning[2]


def test_r2_down_is_checked_once_and_logged_without_notify_errors(monkeypatch, monitor, r2):
    r2["down"] = True
    run_vm(monkeypatch, "--battlelogs", "--reference", "--upload-r2")
    assert r2["checks"] == 1
    assert monitor.of("notify_warning") == []
    [warning] = monitor.of("warning")
    assert "R2 unreachable, running local-only" in warning[1]


def test_reference_alone_checks_r2_too(monkeypatch, steps, monitor, r2):
    r2["down"] = True
    assert run_vm(monkeypatch, "--reference", "--upload-r2") == 0
    assert steps.without_flags() == [REFERENCE_FETCH, REFERENCE_DERIVE]


# --- Failures ---


@pytest.mark.parametrize("failing", [BATTLELOGS, SNAPSHOTS, DERIVE])
def test_a_failed_fetch_or_derive_stops_collection_but_not_reference(
    monkeypatch, steps, monitor, r2, failing
):
    steps.fail = failing
    assert run_vm(monkeypatch, *DAILY) == 1
    ran = steps.without_flags()
    assert ran[ran.index(failing) + 1 :] == [REFERENCE_FETCH, REFERENCE_DERIVE, REFERENCE_UPLOAD]


@pytest.mark.parametrize("failing", [UPLOAD_BATTLELOGS, UPLOAD_SNAPSHOTS, UPLOAD_ARTIFACTS])
def test_a_failed_upload_is_logged_and_the_run_goes_on(monkeypatch, steps, monitor, r2, failing):
    steps.fail = failing
    assert run_vm(monkeypatch, *DAILY) == 0
    assert len(steps.run) == 9
    assert any("upload failed" in call[1] for call in monitor.of("error"))


def test_a_failed_reference_step_stops_reference_and_fails_the_run(monkeypatch, steps, monitor, r2):
    steps.fail = REFERENCE_FETCH
    assert run_vm(monkeypatch, "--battlelogs", "--reference", "--upload-r2") == 1
    assert steps.without_flags()[-1] == REFERENCE_FETCH


def test_a_step_that_times_out_is_a_failed_step(monkeypatch, steps, monitor, r2):
    steps.timeout_for = BATTLELOGS
    assert run_vm(monkeypatch, "--battlelogs") == 1
    assert ("error", "Battlelog collection timed out after 600s") in monitor.calls


def test_a_failed_step_logs_its_exit_code(monkeypatch, steps, monitor, r2):
    steps.fail = DERIVE
    run_vm(monkeypatch, "--battlelogs")
    assert ("error", "Artifact generation failed with exit code 1") in monitor.calls


def test_an_orchestration_error_sends_vm_pipeline_failed(monkeypatch, monitor, r2):
    def broken(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(vm, "run_command", broken)
    assert run_vm(monkeypatch, "--battlelogs", "--notify-errors") == 1
    assert monitor.of("ntfy") == [
        ("ntfy", "VM Pipeline Failed", "Script: vm.py\nError: boom", "high")
    ]


# --- Success notification ---


def test_success_notification_lists_what_was_collected(monkeypatch, monitor, r2):
    run_vm(monkeypatch, "--battlelogs", "--snapshots", "--notify-success")
    [(_, stats)] = monitor.of("notify_success")
    assert stats["Collected"] == "battlelogs, snapshots"
    assert stats["Duration"].endswith("s")


def test_no_success_notification_unless_asked(monkeypatch, monitor, r2):
    run_vm(monkeypatch, "--battlelogs", "--snapshots")
    assert monitor.of("notify_success") == []
