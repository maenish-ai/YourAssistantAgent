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
