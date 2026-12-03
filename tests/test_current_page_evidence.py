from threading import Event
from types import SimpleNamespace

import pytest

from yaa_lite.remote.desktop_agent import run_desktop_task


@pytest.mark.parametrize(("payload", "expected", "step"), [
    ({"ok": True, "url": "https://example.test", "text": "مرحباً"}, "done", "returned"),
    ({"ok": True, "url": "https://example.test", "text": "  "}, "unverified", "returned"),
    ({"ok": True, "url": "https://example.test", "text": {"private": "false evidence"}}, "failed", "rejected"),
    ({"ok": True, "url": "https://user@example.test", "text": "false evidence"}, "failed", "rejected"),
])
def test_read_current_page_reconciles_typed_browser_evidence(payload, expected, step):
    desktop = SimpleNamespace(cancel=Event())
    bridge = SimpleNamespace(connected=True, execute=lambda *_args, **_kwargs: payload)
    states = []
    checkpoints = []
    message = run_desktop_task(None, desktop, "اقرألي هالصفحة", lambda _: None, browser_bridge=bridge,
                               report_outcome=states.append, checkpoint=lambda *entry: checkpoints.append(entry))
    assert states == [expected]
    assert checkpoints == [(1, "read_web_page", "pending"), (1, "read_web_page", step)]
    assert ("مرحباً" in message) == (expected == "done")
    assert "false evidence" not in message


@pytest.mark.parametrize("stop_before_request", [True, False])
def test_cancelled_current_page_read_never_returns_late_content(stop_before_request):
    desktop = SimpleNamespace(cancel=Event())
    requests = []
    states = []
    checkpoints = []

    def read(*_args, **_kwargs):
        requests.append(True)
        desktop.cancel.set()
        return {"ok": True, "url": "https://example.test", "text": "private late result"}

    def record(*entry):
        checkpoints.append(entry)
        if stop_before_request and entry[-1] == "pending":
            desktop.cancel.set()

    bridge = SimpleNamespace(connected=True, execute=read)
    message = run_desktop_task(None, desktop, "اقرألي هالصفحة", lambda _: None, browser_bridge=bridge,
                               report_outcome=states.append, checkpoint=record)
    assert states == ["stopped"]
    assert checkpoints[-1][-1] == ("skipped" if stop_before_request else "unknown")
    assert requests == ([] if stop_before_request else [True])
    assert "private late result" not in message
