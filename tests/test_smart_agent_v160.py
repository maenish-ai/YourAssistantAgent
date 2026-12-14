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
        {"id": "facebook", "tool": "facebook_status", "arguments": {}},
        {"id": "tasks", "tool": "list_tasks", "arguments": {}, "depends_on": ["app"]},
    ]}}
    db, controller, facebook, runtime = make_controller(tmp_path, [decision])
    session = db.create_session("hammer")
    calls = []
    def execute(name, arguments):
        calls.append((name, arguments))
        if name == "facebook_status":
            return ToolExecution(False, "simulated unavailable")
        return ToolExecution(True, name + " result")
    monkeypatch.setattr(controller.tools, "execute", execute)
    try:
        preview = controller.handle(HAMMER, [], "افحص حالة التطبيق وFacebook والمهام", session, 128, 10)
        pending = db.get_pending_action(session)
        assert preview.used_tools and "خطة القراءة" in preview.text
        assert pending["tool_name"] == "run_read_workflow"
        assert "بعد نجاح: app" in preview.text
        assert "\\n".join(["app", "groups", "tasks"]) not in preview.text
        assert not calls
        approved = controller.handle(HAMMER, [], "نعم", session, 128, 10)
        assert [name for name, _ in calls] == ["app_status", "facebook_status", "list_tasks"]
        assert calls[1][1] == {}
        assert db.get_pending_action(session) is None
        assert approved.used_tools and "تعذرت القراءة" in approved.detail
        assert "simulated unavailable" in approved.detail
        assert all("simulated unavailable" not in row.get("detail", "") for row in db.recent_activity())
    finally:
        facebook.shutdown()


def test_read_workflow_runtime_uses_typed_contract_before_and_after_execution(tmp_path, monkeypatch):
    from yaa_lite.agent.task_contract import task_contract_from_desktop_run, goal_contract_for_steps

    decision = {"name": "prepare_read_workflow", "arguments": {"steps": [
        {"id": "status", "tool": "app_status", "arguments": {}},
        {"id": "backup", "tool": "backup_status", "arguments": {}, "depends_on": ["status"]},
    ]}}
    db, controller, facebook, _ = make_controller(tmp_path, [decision])
    session = db.create_session("hammer")
    calls = []
    original = controller._read_workflow_contract

    def record_contract(plan):
        calls.append(plan)
        return original(plan)

    monkeypatch.setattr(controller, "_read_workflow_contract", record_contract)
    monkeypatch.setattr(controller.tools, "execute", lambda name, args: ToolExecution(True, name))
    try:
        preview = controller.handle(HAMMER, [], "افحص حالة التطبيق والنسخ الاحتياطي", session, 128, 10)
        assert preview.used_tools and controller._read_workflow_contract is record_contract
        approved = controller.handle(HAMMER, [], "نعم", session, 128, 10)
        run = db.latest_desktop_run(session)
        assert approved.used_tools and run["state"] == "done"
        assert len(calls) >= 2
        goal = goal_contract_for_steps(
            "Complete the approved read-only workflow",
            ("status", "backup"),
            constraints=(
                "read-only observations only",
                "read results remain transient and opaque",
                "interrupted reads require fresh owner approval",
            ),
        )
        contract = task_contract_from_desktop_run(goal, run)
        assert all(step.action_kind.value == "read" for step in contract.steps)
        assert [receipt.state.value for receipt in contract.receipts] == ["returned", "returned"]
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
        assert [row["state"] for row in finished["steps"]] == ["returned", "returned"]
        assert db.get_pending_action(session) is None
    finally:
        facebook.shutdown()


def test_activity_log_never_persists_raw_prompts_arguments_or_tool_results(tmp_path, monkeypatch):
    secret_prompt = "PRIVATE_USER_PROMPT_4f29"
    secret_argument = "PRIVATE_ARGUMENT_7c31"
    secret_reply = "PRIVATE_MODEL_REPLY_8a52"
    secret_result = "PRIVATE_TOOL_RESULT_2d16"
    decisions = [
        {"name": "respond", "arguments": {"message": secret_reply}, "content": ""},
        {"name": "app_status", "arguments": {"token": secret_argument}, "content": ""},
    ]
    db, controller, facebook, _ = make_controller(tmp_path, decisions)
    session = db.create_session("hammer")
    monkeypatch.setattr(controller.tools, "execute", lambda *args: ToolExecution(True, secret_result))
    try:
        controller.handle(HAMMER, [], secret_prompt, session, 128, 10)
        controller.handle(HAMMER, [], "inspect status", session, 128, 10)
        activity_text = repr(db.recent_activity())
        for secret in (secret_prompt, secret_argument, secret_reply, secret_result):
            assert secret not in activity_text
    finally:
        facebook.shutdown()


def test_failed_read_workflow_retry_reuses_checkpointed_run_after_fresh_approval(tmp_path, monkeypatch):
    decision = {"name": "prepare_read_workflow", "arguments": {"steps": [
        {"id": "app", "tool": "app_status", "arguments": {}},
        {"id": "facebook", "tool": "facebook_status", "arguments": {}},
        {"id": "tasks", "tool": "list_tasks", "arguments": {}, "depends_on": ["facebook"]},
    ]}}
    db, controller, facebook, _ = make_controller(tmp_path, [decision, decision])
    session = db.create_session("hammer")
    calls = []
    facebook_attempts = {"count": 0}

    def execute(name, arguments):
        calls.append(name)
        if name == "facebook_status":
            facebook_attempts["count"] += 1
            if facebook_attempts["count"] == 1:
                return ToolExecution(False, "temporary read failure")
        return ToolExecution(True, name + " result")

    monkeypatch.setattr(controller.tools, "execute", execute)
    try:
        controller.handle(HAMMER, [], "افحص حالة التطبيق وFacebook والمهام", session, 128, 10)
        first = controller.handle(HAMMER, [], "نعم", session, 128, 10)
        failed_run = db.latest_desktop_run(session)
        assert first.used_tools and not first.detail == ""
        assert failed_run["state"] == "failed"
        assert [row["state"] for row in failed_run["steps"]] == ["returned", "rejected", "skipped"]

        # The second proposal is reviewed and approved again; only the failed
        # read and its dependent step should execute.
        controller.handle(HAMMER, [], "أعد فحص حالة التطبيق وFacebook والمهام", session, 128, 10)
        second = controller.handle(HAMMER, [], "نعم", session, 128, 10)
        resumed_run = db.latest_desktop_run(session)
        assert second.used_tools and "temporary read failure" not in second.detail
        assert calls == ["app_status", "facebook_status", "facebook_status", "list_tasks"]
        assert resumed_run["id"] == failed_run["id"]
        assert resumed_run["state"] == "done"
        assert [row["state"] for row in resumed_run["steps"]] == ["returned", "returned", "returned"]
    finally:
        facebook.shutdown()


def test_repeat_preview_and_reapproval_resume_only_unfinished_iterations(tmp_path, monkeypatch):
    decision = {"name": "prepare_read_workflow", "arguments": {"steps": [
        {"id": "poll", "tool": "app_status", "arguments": {}, "repeat": 3},
        {"id": "report", "tool": "list_tasks", "arguments": {}, "depends_on": ["poll"]},
    ]}}
    db, controller, facebook, _ = make_controller(tmp_path, [decision])
    session = db.create_session("hammer")
    calls = []
    def execute(name, args):
        calls.append(name)
        if len(calls) == 2:
            raise KeyboardInterrupt()
        return ToolExecution(True, "ok")
    monkeypatch.setattr(controller.tools, "execute", execute)
    try:
        preview = controller.handle(HAMMER, [], "افحص الحالة ثلاث مرات ثم المهام", session, 128, 10)
        assert all(key in preview.text for key in ("poll_r1", "poll_r2", "poll_r3", "report"))
        assert not calls
        pending = db.get_pending_action(session)["arguments"]["steps"]
        assert [s["id"] for s in pending] == ["poll_r1", "poll_r2", "poll_r3", "report"]
        import pytest
        with pytest.raises(KeyboardInterrupt):
            controller.handle(HAMMER, [], "نعم", session, 128, 10)
        interrupted = db.latest_desktop_run(session)
        assert [row["state"] for row in interrupted["steps"]] == ["returned", "pending", "planned", "planned"]
        controller.handle(HAMMER, [], "نعم", session, 128, 10)
        completed = db.latest_desktop_run(session)
        assert completed["id"] == interrupted["id"] and completed["state"] == "done"
        assert calls == ["app_status", "app_status", "app_status", "app_status", "list_tasks"]
        assert all(row["state"] == "returned" for row in completed["steps"])
    finally:
        facebook.shutdown()


def test_read_workflow_stops_and_marks_unverified_on_lost_checkpoint(tmp_path, monkeypatch):
    decision = {"name": "prepare_read_workflow", "arguments": {"steps": [
        {"id": "poll", "tool": "app_status", "arguments": {}, "repeat": 3},
    ]}}
    db, controller, facebook, _ = make_controller(tmp_path, [decision])
    session = db.create_session("hammer")
    calls = []
    original = db.checkpoint_desktop_step
    monkeypatch.setattr(controller.tools, "execute", lambda name, args: calls.append(name) or ToolExecution(True, "ok"))
    monkeypatch.setattr(db, "checkpoint_desktop_step", lambda run_id, ordinal, tool, state:
                        False if state == "returned" else original(run_id, ordinal, tool, state))
    try:
        controller.handle(HAMMER, [], "افحص الحالة ثلاث مرات", session, 128, 10)
        reply = controller.handle(HAMMER, [], "نعم", session, 128, 10)
        run = db.latest_desktop_run(session)
        assert calls == ["app_status"] and run["state"] == "unverified"
        assert [row["state"] for row in run["steps"]] == ["pending", "planned", "planned"]
        assert "لم أؤكد اكتمال" in reply.detail
    finally:
        facebook.shutdown()


def test_reserved_conditional_preview_never_uses_generic_approval_path(tmp_path, monkeypatch):
    db, controller, facebook, _ = make_controller(tmp_path, [])
    try:
        sid = db.create_session('hammer')
        db.set_pending_action(sid, 'approve_app_read_branch', {}, 'Conditional preview')
        calls = []
        monkeypatch.setattr(controller.tools, 'execute', lambda *args: calls.append(args))
        reply = controller.handle(HAMMER, [], 'yes', sid, 128, 10)
        assert not calls and not reply.used_tools
        assert db.get_pending_action(sid) is not None
    finally:
        facebook.shutdown()
        db.close()
