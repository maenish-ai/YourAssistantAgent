from pathlib import Path

from yaa_lite.agent.facebook_service import FacebookService
from yaa_lite.agent.orchestrator import SmartAgentController
from yaa_lite.agent.tools import ToolExecution, ToolRegistry
from yaa_lite.ai.engine import ChatEngine
from yaa_lite.ai.profiles import HAMMER
from yaa_lite.config import Settings
from yaa_lite.storage.db import ChatDB


class FakeRuntime:
    def __init__(self, decisions):
        self.decisions=list(decisions)
        self.chat_calls=[]
    def tool_call(self,*a,**k):
        return self.decisions.pop(0)
    def chat(self,profile,messages,max_tokens,timeout,status=None):
        self.chat_calls.append(messages)
        return "تمت العملية."


def make_controller(tmp_path, decisions):
    db=ChatDB(tmp_path/"assistant.sqlite3")
    db.upsert_groups([
        {"name":"خلدة وأم السماق","url":"https://facebook.com/groups/1"},
        {"name":"سكان خلدة","url":"https://facebook.com/groups/2"},
        {"name":"صويلح اليوم","url":"https://facebook.com/groups/3"},
    ])
    settings=Settings(smart_agent_enabled=True,confirm_external_actions=True,default_source_page="https://www.facebook.com/source-page")
    facebook=FacebookService(db,settings)
    runtime=FakeRuntime(decisions)
    controller=SmartAgentController(db,settings,ChatEngine(runtime),facebook)
    return db,controller,facebook,runtime


def test_greeting_is_decided_by_hammer_not_a_keyword_router(tmp_path):
    db,controller,facebook,runtime=make_controller(tmp_path,[{"name":"respond","arguments":{"message":"أنا تمام 😄"},"content":""}])
    sid=db.create_session("hammer")
    reply=controller.handle(HAMMER,[],"كيف حالك؟",sid,128,10)
    assert "تمام" in reply.text and reply.used_model and not reply.used_tools
    facebook.shutdown()


def test_hammer_selects_facebook_planner_then_app_previews(tmp_path):
    decision={"name":"prepare_facebook_campaign","arguments":{"instruction":"غداً الساعة 8 مساء شارك آخر منشور على جميع المجموعات التي يوجد في اسمها كلمة خلدة"},"content":""}
    db,controller,facebook,runtime=make_controller(tmp_path,[decision])
    sid=db.create_session("hammer")
    reply=controller.handle(HAMMER,[],decision["arguments"]["instruction"],sid,128,10)
    assert "2" in reply.text
    pending=db.get_pending_action(sid)
    assert pending and pending["tool_name"]=="save_facebook_share_rule"
    assert pending["arguments"]["group_keyword"]=="خلدة"
    facebook.shutdown()


def test_approval_gate_is_deterministic_and_executes_allowlisted_tool(tmp_path):
    decision={"name":"prepare_facebook_campaign","arguments":{"instruction":"غداً الساعة 8 مساء شارك آخر منشور على المجموعات التي في اسمها خلدة"},"content":""}
    db,controller,facebook,runtime=make_controller(tmp_path,[decision])
    sid=db.create_session("hammer")
    controller.handle(HAMMER,[],decision["arguments"]["instruction"],sid,128,10)
    approved=controller.handle(HAMMER,[],"نعم",sid,128,10)
    assert db.get_pending_action(sid) is None
    assert len(db.list_rules())==1
    assert approved.used_tools
    facebook.shutdown()


def test_tool_registry_is_allowlisted_and_smolagents_contract_is_kept(tmp_path):
    db,controller,facebook,runtime=make_controller(tmp_path,[])
    tools=ToolRegistry(db,facebook)
    assert "save_facebook_share_rule" in tools.tools
    assert "discover_facebook_groups" in tools.tools
    root=Path(__file__).resolve().parents[1]
    contract=(root/"src"/"yaa_lite"/"agent"/"smol_contract.py").read_text(encoding="utf-8")
    assert "huggingface/smolagents" in contract
    assert (root/"licenses"/"Apache-2.0-smolagents.txt").exists()
    facebook.shutdown()


def test_reviewed_read_workflow_executes_only_after_approval_and_continues_on_read_error(tmp_path, monkeypatch):
    decision = {"name": "prepare_read_workflow", "arguments": {"steps": [
        {"id": "app", "tool": "app_status", "arguments": {}},
        {"id": "groups", "tool": "count_facebook_groups", "arguments": {"keyword": "خلدة"}},
        {"id": "tasks", "tool": "list_tasks", "arguments": {}},
    ]}}
    db, controller, facebook, runtime = make_controller(tmp_path, [decision])
    session = db.create_session("hammer")
    calls = []
    def execute(name, arguments):
        calls.append((name, arguments))
        if name == "count_facebook_groups":
            return ToolExecution(False, "simulated unavailable")
        return ToolExecution(True, name + " result")
    monkeypatch.setattr(controller.tools, "execute", execute)
    try:
        preview = controller.handle(HAMMER, [], "افحص حالة التطبيق والمجموعات والمهام", session, 128, 10)
        pending = db.get_pending_action(session)
        assert preview.used_tools and "خطة القراءة" in preview.text
        assert pending["tool_name"] == "run_read_workflow"
        assert "\\n".join(["app", "groups", "tasks"]) not in preview.text
        assert not calls
        approved = controller.handle(HAMMER, [], "نعم", session, 128, 10)
        assert [name for name, _ in calls] == ["app_status", "count_facebook_groups", "list_tasks"]
        assert calls[1][1] == {"keyword": "خلدة"}
        assert db.get_pending_action(session) is None
        assert approved.used_tools and "تعذرت القراءة" in approved.detail
        assert "simulated unavailable" in approved.detail
        assert all("simulated unavailable" not in row.get("detail", "") for row in db.recent_activity())
    finally:
        facebook.shutdown()


def test_read_workflow_can_be_cancelled_without_running_any_tool(tmp_path, monkeypatch):
    decision = {"name": "prepare_read_workflow", "arguments": {"steps": [
        {"id": "backup", "tool": "backup_status", "arguments": {}},
    ]}}
    db, controller, facebook, _ = make_controller(tmp_path, [decision])
    session = db.create_session("hammer")
    calls = []
    monkeypatch.setattr(controller.tools, "execute", lambda *args: calls.append(args))
    try:
        controller.handle(HAMMER, [], "افحص النسخ الاحتياطي", session, 128, 10)
        cancelled = controller.handle(HAMMER, [], "لا", session, 128, 10)
        assert not calls and db.get_pending_action(session) is None
        assert "ألغيت" in cancelled.text
    finally:
        facebook.shutdown()

def test_app_read_workflow_run_persists_only_step_states_and_allows_exact_single_continuation(tmp_path):
    db = ChatDB(tmp_path / "assistant.sqlite3")
    session = db.create_session("hammer")
    from yaa_lite.agent.read_workflow import validate_read_workflow, remaining_read_workflow, decode_read_workflow
    steps = validate_read_workflow({"steps": [
        {"id": "a", "tool": "app_status", "arguments": {}},
        {"id": "b", "tool": "count_facebook_groups", "arguments": {"keyword": "خلدة"}},
        {"id": "c", "tool": "list_tasks", "arguments": {}, "depends_on": ["b"]},
    ]})
    run_id = db.start_app_read_workflow_run(session, steps)
    assert run_id is not None
    db.checkpoint_desktop_step(run_id, 1, "app_status", "pending")
    db.checkpoint_desktop_step(run_id, 1, "app_status", "returned")
    db.checkpoint_desktop_step(run_id, 2, "count_facebook_groups", "pending")
    db.checkpoint_desktop_step(run_id, 2, "count_facebook_groups", "rejected")
    db.finish_desktop_run(run_id, "failed")
    run = db.get_desktop_run(session, run_id)
    assert run["kind"] == "app_read_workflow" and run["state"] == "failed"
    assert all("content" not in row for row in run["steps"])
    remaining = remaining_read_workflow(decode_read_workflow(run["graph_json"]), run["steps"])
    assert [row["id"] for row in remaining] == ["b", "c"]
    continuation = db.start_app_read_workflow_run(session, remaining, source_run_id=run_id)
    assert continuation is not None
    assert db.get_desktop_run(session, continuation)["source_run_id"] == run_id
    assert db.get_desktop_run(session, run_id)["continuation_id"] == continuation
    assert db.start_app_read_workflow_run(session, remaining, source_run_id=run_id) is None


def test_app_read_workflow_continuation_rejects_changed_plan_private_session_and_completed_run(tmp_path):
    db = ChatDB(tmp_path / "assistant.sqlite3")
    session = db.create_session("hammer")
    from yaa_lite.agent.read_workflow import validate_read_workflow
    steps = validate_read_workflow({"steps": [{"id": "a", "tool": "app_status", "arguments": {}}]})
    run_id = db.start_app_read_workflow_run(session, steps)
    db.finish_desktop_run(run_id, "done")
    assert db.start_app_read_workflow_run(session, steps, source_run_id=run_id) is None
    private = db.create_session("hammer")
    db.update_session(private, is_private=True)
    assert db.start_app_read_workflow_run(private, steps) is None


def test_approved_read_workflow_persists_failure_and_resumes_only_unfinished_steps(tmp_path, monkeypatch):
    decision = {"name": "prepare_read_workflow", "arguments": {"steps": [
        {"id": "app", "tool": "app_status", "arguments": {}},
        {"id": "tasks", "tool": "list_tasks", "arguments": {}},
    ]}}
    db, controller, facebook, _ = make_controller(tmp_path, [decision])
    session = db.create_session("hammer")
    calls = []
    def execute(name, arguments):
        calls.append(name)
        if name == "list_tasks" and calls.count(name) == 1:
            return ToolExecution(False, "temporary read failure")
        return ToolExecution(True, name + " result")
    monkeypatch.setattr(controller.tools, "execute", execute)
    try:
        preview = controller.handle(HAMMER, [], "افحص حالة التطبيق والمهام", session, 128, 10)
        assert "خطة القراءة" in preview.text and not calls
        approved = controller.execute_approved_read_workflow(session, db.get_pending_action(session)["arguments"])
        assert calls == ["app_status", "list_tasks"]
        assert "سجل خطة القراءة" in approved.text
        first = db.get_desktop_run(session)
        assert first["state"] == "failed"
        assert [row["state"] for row in first["steps"]] == ["returned", "rejected"]
        from yaa_lite.agent.read_workflow import decode_read_workflow, remaining_read_workflow
        remaining = remaining_read_workflow(decode_read_workflow(first["graph_json"]), first["steps"])
        db.set_pending_action(session, "run_read_workflow",
                              {"steps": list(remaining), "source_run_id": first["id"]}, "resume")
        resumed = controller.execute_approved_read_workflow(session, db.get_pending_action(session)["arguments"])
        assert calls == ["app_status", "list_tasks", "list_tasks"]
        second = db.get_desktop_run(session)
        assert second["state"] == "done" and second["source_run_id"] == first["id"]
        assert "temporary read failure" in approved.text and resumed.ok
    finally:
        facebook.shutdown()

def test_app_read_workflow_run_persists_only_step_states_and_allows_exact_single_continuation(tmp_path):
    db = ChatDB(tmp_path / "assistant.sqlite3")
    session = db.create_session("hammer")
    from yaa_lite.agent.read_workflow import validate_read_workflow, remaining_read_workflow, decode_read_workflow
    steps = validate_read_workflow({"steps": [
        {"id": "a", "tool": "app_status", "arguments": {}},
        {"id": "b", "tool": "count_facebook_groups", "arguments": {"keyword": "خلدة"}},
        {"id": "c", "tool": "list_tasks", "arguments": {}, "depends_on": ["b"]},
    ]})
    run_id = db.start_app_read_workflow_run(session, steps)
    assert run_id is not None
    db.checkpoint_desktop_step(run_id, 1, "app_status", "pending")
    db.checkpoint_desktop_step(run_id, 1, "app_status", "returned")
    db.checkpoint_desktop_step(run_id, 2, "count_facebook_groups", "pending")
    db.checkpoint_desktop_step(run_id, 2, "count_facebook_groups", "rejected")
    db.finish_desktop_run(run_id, "failed")
    run = db.get_desktop_run(session, run_id)
    assert run["kind"] == "app_read_workflow" and run["state"] == "failed"
    assert all("content" not in row for row in run["steps"])
    remaining = remaining_read_workflow(decode_read_workflow(run["graph_json"]), run["steps"])
    assert [row["id"] for row in remaining] == ["b", "c"]
    continuation = db.start_app_read_workflow_run(session, remaining, source_run_id=run_id)
    assert continuation is not None
    assert db.get_desktop_run(session, continuation)["source_run_id"] == run_id
    assert db.get_desktop_run(session, run_id)["continuation_id"] == continuation
    assert db.start_app_read_workflow_run(session, remaining, source_run_id=run_id) is None


def test_app_read_workflow_continuation_rejects_changed_plan_private_session_and_completed_run(tmp_path):
    db = ChatDB(tmp_path / "assistant.sqlite3")
    session = db.create_session("hammer")
    from yaa_lite.agent.read_workflow import validate_read_workflow
    steps = validate_read_workflow({"steps": [{"id": "a", "tool": "app_status", "arguments": {}}]})
    run_id = db.start_app_read_workflow_run(session, steps)
    db.finish_desktop_run(run_id, "done")
    assert db.start_app_read_workflow_run(session, steps, source_run_id=run_id) is None
    private = db.create_session("hammer")
    db.update_session(private, is_private=True)
    assert db.start_app_read_workflow_run(private, steps) is None

def test_interrupted_read_workflow_reapproval_skips_completed_step_and_retries_pending(tmp_path, monkeypatch):
    decision = {"name": "prepare_read_workflow", "arguments": {"steps": [
        {"id": "app", "tool": "app_status", "arguments": {}},
        {"id": "tasks", "tool": "list_tasks", "arguments": {}},
    ]}}
    db, controller, facebook, _ = make_controller(tmp_path, [decision])
    session = db.create_session("hammer")
    calls = []
    interrupted = {"done": False}
    def execute(name, arguments):
        calls.append(name)
        if name == "list_tasks" and not interrupted["done"]:
            interrupted["done"] = True
            raise KeyboardInterrupt()
        return ToolExecution(True, name + " result")
    monkeypatch.setattr(controller.tools, "execute", execute)
    try:
        preview = controller.handle(HAMMER, [], "افحص حالة التطبيق والمهام", session, 128, 10)
        assert preview.used_tools
        try:
            controller.handle(HAMMER, [], "نعم", session, 128, 10)
            assert False, "simulated interruption should escape the request"
        except KeyboardInterrupt:
            pass
        interrupted_run = db.latest_desktop_run(session)
        assert interrupted_run["kind"] == "app_read_workflow"
        assert interrupted_run["state"] == "running"
        assert [row["state"] for row in interrupted_run["steps"]] == ["returned", "pending"]
        assert db.get_pending_action(session) is not None
        resumed = controller.handle(HAMMER, [], "نعم", session, 128, 10)
        assert resumed.used_tools
        assert calls == ["app_status", "list_tasks", "list_tasks"]
        finished = db.latest_desktop_run(session)
        assert finished["state"] == "done"
        assert [row["state"] for row in finished["steps"]] == ["returned"]
        source = db.get_desktop_run(session, interrupted_run["id"])
        assert source["continuation_id"] == finished["id"]
        assert [row["state"] for row in source["steps"]] == ["returned", "pending"]
        assert db.get_pending_action(session) is None
    finally:
        facebook.shutdown()
