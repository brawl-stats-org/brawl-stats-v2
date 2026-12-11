import pytest


class FakeMonitor:
    """Records what a pipeline stage reports; `validate_or_abort` raises like the real one."""

    def __init__(self):
        self.calls: list[tuple] = []

    def log_info(self, message):
        self.calls.append(("info", message))

    def log_warning(self, message):
        self.calls.append(("log warning", message))

    def log_error(self, message, exc=None):
        self.calls.append(("error", message))

    def notify_warning(self, title, message):
        self.calls.append(("warning", title, message))

    def validate_or_abort(self, condition, error_message, stage):
        self.calls.append(("validate", condition, error_message, stage))
        if not condition:
            raise RuntimeError(error_message)


@pytest.fixture
def monitor() -> FakeMonitor:
    return FakeMonitor()
