import threading
import time
from types import SimpleNamespace

import pytest


def test_desktop_review_click_is_local_and_single_use(goal_bound_context, monkeypatch):
    import tkinter as tk
    from yaa_lite.bootstrap import configure_application
    configure_application()
    from yaa_lite.config import Settings
    from yaa_lite.agent.facebook_service import FacebookService
    from yaa_lite.storage import branch_receipt_store as store
    from yaa_lite.ui.app import App
    from yaa_lite.ui.chat_window import ChatWindow
    from yaa_lite.review_voice_v270 import pending_signature

    db, plan, preview, args = goal_bound_context
    sid = args['session_id']
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip('Tk display unavailable')
    App._styles(root)
    settings = Settings(interface_language='en')
    facebook = FacebookService(db, settings)
    def forbidden(*a, **k):
        pytest.fail('Reviewed read must not go through chat/model')
    chat = ChatWindow(root, settings, sid, facebook, SimpleNamespace(native_turn=forbidden))
    chat.pack()
    monkeypatch.setattr(chat, 'prefill_and_send', forbidden)
    try:
        chat._v300_refresh_approval()
        assert chat._v300_branch_ready
        assert 'local read only' in chat._v270_review_text.cget('text')
        old = pending_signature(db.get_pending_action(sid))
        assert store.stage_branch_preview(db, plan, session_id=sid, goal=args['goal'])
        chat._v270_approve_button.invoke()
        assert chat._v300_branch_cancel is None
        assert pending_signature(db.get_pending_action(sid)) != old
        chat._v300_next_approval_check = 0
        chat._v300_refresh_approval()
        before = db.recent_messages('hammer', 60, session_id=sid)
        chat._v270_approve_button.invoke()
        assert chat._v300_branch_cancel is not None
        chat._v270_approve()
        end = time.monotonic() + 10
        while chat._v300_branch_cancel is not None and time.monotonic() < end:
            root.update()
            time.sleep(.02)
        assert chat._v300_branch_cancel is None
        assert 'criteria verified' in chat.status.cget('text')
        chat._v300_history_button.invoke()
        assert 'met all criteria' in chat.status.cget('text')
        assert 'Private goal' not in chat.status.cget('text')
        assert db.recent_messages('hammer', 60, session_id=sid) == before
        assert db.get_pending_action(sid) is None
        assert db.get_desktop_run(sid)['state'] == 'done'
        assert store.stage_branch_preview(db, plan, session_id=sid)
        chat._v300_next_approval_check = 0
        chat._v300_refresh_approval()
        assert not chat._v300_branch_ready
        assert chat._v270_approve_button.cget('state') == 'disabled'
    finally:
        chat.destroy()
        root.destroy()
        facebook.shutdown()


def test_desktop_stop_during_read_prevents_next_dispatch(goal_bound_context, monkeypatch):
    import tkinter as tk
    from yaa_lite.bootstrap import configure_application
    configure_application()
    from yaa_lite.config import Settings
    from yaa_lite.agent.facebook_service import FacebookService
    from yaa_lite.agent.task_contract import goal_contract_for_steps
    from yaa_lite.storage import branch_receipt_store as store
    from yaa_lite.ui.app import App
    from yaa_lite.ui.chat_window import ChatWindow

    db, _, _, args = goal_bound_context
    sid = args['session_id']
    plan = {'steps': [dict(id='a', tool='facebook_status', arguments={}, depends_on=[]),
                     dict(id='b', tool='facebook_status', arguments={}, depends_on=['a'],
                          when={'step_outcome': {'step_id': 'a', 'equals': 'returned'}})]}
    goal = goal_contract_for_steps('Read twice', ('b',))
    preview = store.stage_branch_preview(db, plan, session_id=sid, goal=goal)
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip('Tk display unavailable')
    App._styles(root)
    settings = Settings(interface_language='en')
    facebook = FacebookService(db, settings)
    started, release = threading.Event(), threading.Event()
    calls = []
    def read():
        calls.append('read')
        started.set()
        assert release.wait(5)
        return 'private read text'
    monkeypatch.setattr(facebook, 'status_text', read)
    chat = ChatWindow(root, settings, sid, facebook, SimpleNamespace())
    chat.pack()
    try:
        chat._v300_refresh_approval()
        chat._v270_approve_button.invoke()
        assert started.wait(5)
        chat._v300_stop()
        assert chat.busy and chat._v300_branch_cancel.is_set()
        chat._v270_approve()
        release.set()
        end = time.monotonic() + 10
        while chat._v300_branch_cancel is not None and time.monotonic() < end:
            root.update()
            time.sleep(.02)
        assert chat._v300_branch_cancel is None and calls == ['read']
        assert 'unverified' in chat.status.cget('text')
        run = db.get_desktop_run(sid)
        assert store.read_branch_run(db, plan, session_id=sid, run_id=run['id'],
            approved_sha256=preview['plan_sha256'], goal=goal,
            approved_goal_sha256=preview['goal_sha256'])[1] == 'pending'
        assert 'private read text' not in chat.chat.get('1.0', 'end')
    finally:
        release.set()
        chat.destroy()
        root.destroy()
        facebook.shutdown()


def test_missing_read_recovery_requires_exact_confirmation(goal_bound_context, monkeypatch):
    import tkinter as tk
    from yaa_lite.bootstrap import configure_application
    configure_application()
    from yaa_lite.config import Settings
    from yaa_lite.agent.facebook_service import FacebookService
    from yaa_lite.storage import branch_receipt_store as store
    from yaa_lite.ui.app import App
    from yaa_lite.ui.chat_window import ChatWindow
    from yaa_lite import text_first_v300

    db, plan, preview, args = goal_bound_context
    sid = args['session_id']
    run, _ = store.claim_branch_preview(db, preview_id=preview['preview_id'], **args)
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip('Tk display unavailable')
    App._styles(root)
    settings = Settings(interface_language='en')
    facebook = FacebookService(db, settings)
    def forbidden(*a, **k):
        pytest.fail('Recovery must not call tools or model')
    chat = ChatWindow(root, settings, sid, facebook, SimpleNamespace(native_turn=forbidden))
    chat.pack()
    try:
        monkeypatch.setattr(text_first_v300.messagebox, 'askyesno', lambda *a, **k: False)
        chat._v300_recovery_button.invoke()  # Declining present-payload retirement leaves it intact.
        assert db.get_desktop_run(sid, run)['state'] == 'running'
        with db._lock, db._connect() as con:
            con.execute('DELETE FROM desktop_run_payloads WHERE run_id=?', (run,))
        monkeypatch.setattr(text_first_v300.messagebox, 'askyesno', lambda *a, **k: False)
        chat._v300_recovery_button.invoke()
        assert db.get_desktop_run(sid, run)['state'] == 'running'
        def changed(*a, **k):
            with db._lock, db._connect() as con:
                con.execute("UPDATE desktop_run_steps SET state='unknown' WHERE run_id=? AND step=1", (run,))
            return True
        monkeypatch.setattr(text_first_v300.messagebox, 'askyesno', changed)
        chat._v300_recovery_button.invoke()
        assert db.get_desktop_run(sid, run)['state'] == 'running'
        assert 'changed' in chat.status.cget('text')
        monkeypatch.setattr(text_first_v300.messagebox, 'askyesno', lambda *a, **k: True)
        chat._v300_recovery_button.invoke()
        assert db.get_desktop_run(sid, run)['state'] == 'stopped'
        assert 'results unknown' in chat.status.cget('text')
        assert store.stage_branch_preview(db, plan, session_id=sid, goal=args['goal'])
        assert db.recent_messages('hammer', 60, session_id=sid) == []
    finally:
        chat.destroy()
        root.destroy()
        facebook.shutdown()


@pytest.mark.parametrize('damaged', [False, True, 'states'])
def test_interrupted_read_recovery_requires_confirmation(goal_bound_context, monkeypatch, damaged):
    import tkinter as tk
    from yaa_lite.bootstrap import configure_application
    configure_application()
    from yaa_lite.config import Settings
    from yaa_lite.agent.facebook_service import FacebookService
    from yaa_lite.storage import branch_receipt_store as store
    from yaa_lite.ui.app import App
    from yaa_lite.ui.chat_window import ChatWindow
    from yaa_lite import text_first_v300

    db, plan, preview, args = goal_bound_context
    sid = args['session_id']
    run, _ = store.claim_branch_preview(db, preview_id=preview['preview_id'], **args)
    ctx = dict(args, run_id=run)
    assert store.append_branch_receipt(db, plan, **ctx, expected_tail=None, step_id='a', state='pending')
    if damaged == 'states':
        with db._lock, db._connect() as con:
            con.execute("UPDATE desktop_run_steps SET state='returned' WHERE run_id=? AND step=1", (run,))
    elif damaged:
        with db._lock, db._connect() as con:
            con.execute('UPDATE desktop_run_payloads SET payload=? WHERE run_id=?', (b'YAA2'+bytes(64), run))
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip('Tk display unavailable')
    App._styles(root)
    settings = Settings(interface_language='en')
    facebook = FacebookService(db, settings)
    def forbidden(*a, **k):
        pytest.fail('Recovery must not call tools or model')
    chat = ChatWindow(root, settings, sid, facebook, SimpleNamespace(native_turn=forbidden))
    chat.pack()
    try:
        prompts = []
        monkeypatch.setattr(text_first_v300.messagebox, 'askyesno',
                            lambda title, message, **kwargs: prompts.append(message) or False)
        chat._v300_recovery_button.invoke()
        assert len(prompts) == 1
        assert ('disagree' in prompts[0]) == (damaged == 'states')
        if damaged:
            assert store.review_quarantine(db, session_id=sid)
        else:
            assert store.read_branch_run(db, plan, **ctx)[1] == 'pending'
        monkeypatch.setattr(text_first_v300.messagebox, 'askyesno', lambda *a, **k: True)
        chat._v300_recovery_button.invoke()
        assert db.get_desktop_run(sid, run)['state'] == 'stopped'
        assert 'results unknown' in chat.status.cget('text')
        assert store.read_branch_run(db, plan, **ctx) is None
        assert db.recent_messages('hammer', 60, session_id=sid) == []
    finally:
        chat.destroy()
        root.destroy()
        facebook.shutdown()


def test_closing_chat_cancels_local_read_before_new_chat(goal_bound_context, monkeypatch):
    import tkinter as tk
    from yaa_lite.bootstrap import configure_application
    configure_application()
    from yaa_lite.config import Settings
    from yaa_lite.agent.facebook_service import FacebookService
    from yaa_lite.agent.task_contract import goal_contract_for_steps
    from yaa_lite.storage import branch_receipt_store as store
    from yaa_lite.ui.app import App
    from yaa_lite.ui.chat_window import ChatWindow

    db, _, _, args = goal_bound_context
    sid = args['session_id']
    other = db.create_session('hammer')
    plan = {'steps': [dict(id='a', tool='facebook_status', arguments={}, depends_on=[]),
                     dict(id='b', tool='facebook_status', arguments={}, depends_on=['a'],
                          when={'step_outcome': {'step_id': 'a', 'equals': 'returned'}})]}
    goal = goal_contract_for_steps('Read twice', ('b',))
    preview = store.stage_branch_preview(db, plan, session_id=sid, goal=goal)
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip('Tk display unavailable')
    App._styles(root)
    settings = Settings(interface_language='en')
    facebook = FacebookService(db, settings)
    started, release = threading.Event(), threading.Event()
    calls = []
    def read():
        calls.append('read')
        started.set()
        assert release.wait(5)
        return 'private read text'
    monkeypatch.setattr(facebook, 'status_text', read)
    chat = ChatWindow(root, settings, sid, facebook, SimpleNamespace())
    chat.pack()
    replacement = None
    try:
        chat._v300_refresh_approval()
        chat._v270_approve_button.invoke()
        assert started.wait(5)
        cancel = chat._v300_branch_cancel
        chat.destroy()  # Same lifecycle as App._clear_content during session switching.
        assert cancel.is_set()
        release.set()
        _, finished_sid, _, result, _ = chat._v300_branch_result.get(timeout=10)
        assert finished_sid == sid and result.state == 'unverified' and calls == ['read']
        replacement = ChatWindow(root, settings, other, facebook, SimpleNamespace())
        replacement.pack()
        root.update()
        assert replacement._v300_branch_cancel is None
        assert 'criteria verified' not in replacement.status.cget('text')
        assert 'private read text' not in replacement.chat.get('1.0', 'end')
        assert db.recent_messages('hammer', 60, session_id=other) == []
        assert db.get_desktop_run(other) is None
        assert store.read_branch_run(db, plan, session_id=sid, run_id=result.run_id,
            approved_sha256=preview['plan_sha256'], goal=goal,
            approved_goal_sha256=preview['goal_sha256'])[1] == 'pending'
    finally:
        release.set()
        if replacement is not None:
            replacement.destroy()
        if chat.winfo_exists():
            chat.destroy()
        root.destroy()
        facebook.shutdown()


def test_revocation_before_poll_suppresses_terminal_success(goal_bound_context):
    import tkinter as tk
    from yaa_lite.bootstrap import configure_application
    configure_application()
    from yaa_lite.config import Settings
    from yaa_lite.agent.facebook_service import FacebookService
    from yaa_lite.ui.app import App
    from yaa_lite.ui.chat_window import ChatWindow

    db, _, _, args = goal_bound_context
    sid = args['session_id']
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip('Tk display unavailable')
    App._styles(root)
    facebook = FacebookService(db, Settings(interface_language='en'))
    chat = ChatWindow(root, Settings(interface_language='en'), sid, facebook, SimpleNamespace())
    chat.pack()
    try:
        chat._v300_refresh_approval()
        chat._v270_approve_button.invoke()
        # Do not pump Tk until the worker has finalized and consent is revoked.
        packet = chat._v300_branch_result.get(timeout=10)
        assert packet[3].state == 'done'
        db.update_session(sid, memory_enabled=False)
        db.update_session(sid, memory_enabled=True)
        chat._v300_branch_result.put(packet)
        chat._poll_results()
        assert chat._v300_branch_cancel is None
        assert 'unverified' in chat.status.cget('text')
        assert db.recent_messages('hammer', 60, session_id=sid) == []
    finally:
        chat.destroy()
        root.destroy()
        facebook.shutdown()
