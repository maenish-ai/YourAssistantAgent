import threading

from yaa_lite.remote import desktop_agent, desktop_intent


class FakeDesktop:
    def __init__(self):
        self.cancel = threading.Event()
        self.opened = []

    def open_url(self, url):
        self.opened.append(url)
        return {"ok": True, "result": "opened"}


def test_unresolved_mutation_filters_mutating_tools_and_rejects_model_proposal(monkeypatch):
    desktop = FakeDesktop()
    monkeypatch.setattr(desktop_intent, "inventory_plan", lambda instruction: None)
    monkeypatch.setattr(desktop_intent, "direct_task", lambda instruction: None)
    monkeypatch.setattr(desktop_agent, "_observe", lambda desktop: {"window": "test", "elements": []})
    captured = {}

    class Runtime:
        def native_turn(self, profile, messages, *, tools, max_tokens, timeout):
            captured["tool_names"] = {item["function"]["name"] for item in tools}
            return {"tool_calls": [{
                "name": "create_folder",
                "arguments": {"parent": "", "name": "unexpected"},
            }], "content": ""}

    outcomes = []
    result = desktop_agent.run_desktop_task(
        Runtime(), desktop, "create a folder", lambda message: None,
        files=object(), allow_mutations=False,
        mutation_block_reason="Unresolved prior action.",
        report_outcome=outcomes.append,
    )

    assert "create_folder" not in captured["tool_names"]
    assert "copy_file" not in captured["tool_names"]
    assert "list_windows" in captured["tool_names"]
    assert "Unresolved prior action." in result
    assert desktop.opened == []
    assert outcomes == ["failed"]


def test_unresolved_mutation_blocks_direct_desktop_action(monkeypatch):
    desktop = FakeDesktop()
    monkeypatch.setattr(desktop_intent, "inventory_plan", lambda instruction: None)
    monkeypatch.setattr(desktop_intent, "direct_task", lambda instruction: ("open_url", {"url": "https://example.com"}))
    outcomes = []

    class Runtime:
        def native_turn(self, *args, **kwargs):
            raise AssertionError("direct action must be blocked before model dispatch")

    result = desktop_agent.run_desktop_task(
        Runtime(), desktop, "open a website", lambda message: None,
        allow_mutations=False,
        mutation_block_reason="Unresolved prior action.",
        report_outcome=outcomes.append,
    )

    assert "Unresolved prior action." in result
    assert desktop.opened == []
    assert outcomes == ["failed"]


def test_direct_navigation_survives_interruption_without_duplicate_dispatch(tmp_path):
    from yaa_lite.storage.db import ChatDB

    path = tmp_path / 'ledger.db'
    db = ChatDB(path)
    session = db.create_session('hammer')
    run = db.start_desktop_run(session)
    desktop = FakeDesktop()

    def interrupted(url):
        desktop.opened.append(url)
        raise desktop_agent.AmbiguousDesktopAction('lost confirmation')

    desktop.open_url = interrupted
    states = []
    desktop_agent.run_desktop_task(
        None, desktop, 'افتح GitHub', lambda _: None, report_outcome=states.append,
        checkpoint=lambda *args: db.checkpoint_desktop_step(run, *args))
    reopened = ChatDB(path)
    assert reopened.unresolved_desktop_mutation(session) == {
        'run_id': run, 'step': 1, 'tool': 'open_url', 'state': 'unknown'}
    assert states == ['unverified']
    desktop_agent.run_desktop_task(
        None, desktop, 'افتح GitHub', lambda _: None, report_outcome=states.append,
        checkpoint=lambda *args: reopened.checkpoint_desktop_step(run, *args))
    assert states == ['unverified', 'failed']
    assert desktop.opened == ['https://github.com/']


def test_direct_navigation_records_return_and_honors_late_cancellation():
    for cancel, terminal in [(False, 'returned'), (True, 'skipped')]:
        desktop = FakeDesktop()
        calls = []

        def record(*args):
            calls.append(args)
            if cancel:
                desktop.cancel.set()
            return True

        desktop_agent.run_desktop_task(None, desktop, 'افتح GitHub', lambda _: None, checkpoint=record)
        assert calls == [(1, 'open_url', 'pending'), (1, 'open_url', terminal)]
        assert len(desktop.opened) == int(not cancel)


def test_model_cannot_dispatch_if_pending_checkpoint_refused(monkeypatch):
    desktop = FakeDesktop()
    monkeypatch.setattr(desktop_intent, 'inventory_plan', lambda _: None)
    monkeypatch.setattr(desktop_intent, 'direct_task', lambda _: None)
    monkeypatch.setattr(desktop_agent, '_observe', lambda _: {'window': 'test', 'elements': []})

    class Runtime:
        def native_turn(self, *args, **kwargs):
            return {'tool_calls': [{'name': 'open_url', 'arguments': {'url': 'https://example.com'}}]}

    states = []
    desktop_agent.run_desktop_task(
        Runtime(), desktop, 'open site', lambda _: None, max_steps=1,
        checkpoint=lambda *_: False, report_outcome=states.append)
    assert not desktop.opened and states == ['failed']


def test_direct_navigation_does_not_replay_after_abrupt_exit(tmp_path):
    from yaa_lite.storage.db import ChatDB

    path = tmp_path / 'ledger.db'
    db = ChatDB(path)
    session = db.create_session('hammer')
    run = db.start_desktop_run(session)
    desktop = FakeDesktop()

    def interrupt(url):
        desktop.opened.append(url)
        raise SystemExit

    desktop.open_url = interrupt
    import pytest
    with pytest.raises(SystemExit):
        desktop_agent.run_desktop_task(
            None, desktop, 'افتح GitHub', lambda _: None,
            checkpoint=lambda *args: db.checkpoint_desktop_step(run, *args))
    reopened = ChatDB(path)
    retry = reopened.start_desktop_run(session)
    assert reopened.unresolved_desktop_mutation(session)['state'] == 'pending'
    desktop_agent.run_desktop_task(
        None, desktop, 'افتح GitHub', lambda _: None,
        checkpoint=lambda *args: reopened.checkpoint_desktop_step(retry, *args))
    assert desktop.opened == ['https://github.com/']
