"""Test the shipped controller patch stack in a fresh interpreter."""
import os
from pathlib import Path
import subprocess
import sys


def test_bootstrapped_local_branch(tmp_path):
    script = r'''
import sys
from pathlib import Path
from types import SimpleNamespace
from yaa_lite.bootstrap import configure_application
configure_application()
from yaa_lite.agent.facebook_service import FacebookService
from yaa_lite.agent.orchestrator import SmartAgentController
from yaa_lite.agent.task_contract import goal_contract_for_steps
from yaa_lite.ai.engine import ChatEngine
from yaa_lite.config import Settings
from yaa_lite.review_voice_v270 import execute_reviewed_local_branch, execute_reviewed_action, pending_signature
from yaa_lite.security.manager import SecurityManager
from yaa_lite.storage import branch_receipt_store as store
from yaa_lite.storage.db import ChatDB

root = Path(sys.argv[1])
security = SecurityManager(root / 'security')
security.setup('synthetic local branch test password')
db = ChatDB(root / 'chat.sqlite3', memory_security=security)
settings = Settings()
facebook = FacebookService(db, settings)
calls = []
def forbidden(*args, **kwargs):
    raise AssertionError('The branch may not use live Facebook or model routing')
facebook.verify_session = forbidden
facebook.open_manual_login = forbidden
facebook._make_fb = forbidden
facebook.status_text = lambda: calls.append('cached') or 'private cached status'
backup = SimpleNamespace(status=lambda: SimpleNamespace(connected=False, last_backup='', account='', last_sync=''))
controller = SmartAgentController(db, settings, ChatEngine(SimpleNamespace(native_turn=forbidden)), facebook, backup)

def stage(first, second='list_tasks'):
    sid = db.create_session('hammer')
    raw = {'steps': [dict(id='a', tool=first, arguments={}, depends_on=[]),
                     dict(id='b', tool=second, arguments={}, depends_on=['a'],
                          when={'step_outcome': {'step_id': 'a', 'equals': 'returned'}})]}
    goal = goal_contract_for_steps('Local status', ('b',))
    p = store.stage_branch_preview(db, raw, session_id=sid, goal=goal)
    sig = pending_signature(db.get_pending_action(sid))
    assert p and sig
    return sid, raw, goal, p, sig

def execute(sid, sig, current=lambda: True):
    return execute_reviewed_local_branch(controller, sid, sig, is_current=current)

try:
    sid, raw, goal, p, sig = stage('facebook_status')
    assert not execute_reviewed_action(controller, sid, sig).ok
    assert execute(sid, sig, lambda: False).state == 'not_approved'
    assert execute(sid, '0'*64).state == 'not_approved'
    assert calls == []
    result = execute(sid, sig)
    assert result.state == 'done' and len(result.evidence) == 1 and calls == ['cached']
    assert 'private cached status' not in repr(result)
    assert execute(sid, sig).state == 'not_approved'
    assert store.read_branch_finalization(db, raw, session_id=sid, run_id=result.run_id,
        approved_sha256=p['plan_sha256'], approved_goal_sha256=p['goal_sha256'], goal=goal)[0] == 'done'

    # A genuine implementation error must stop execution, not select a rejected branch.
    sid, raw, goal, p, sig = stage('app_status')
    def failed_backup():
        raise OSError('private backup error')
    backup.status = failed_backup
    result = execute(sid, sig)
    assert result.state == 'unverified' and not result.evidence
    assert 'private backup error' not in repr(result)
    prefix, state = store.read_branch_run(db, raw, session_id=sid, run_id=result.run_id,
        approved_sha256=p['plan_sha256'], approved_goal_sha256=p['goal_sha256'], goal=goal)
    assert state == 'unverified' and prefix[-1].state == 'unknown' and len(prefix) == 2

    # The registry and branch runner cannot dispatch concurrently in this process.
    sid, raw, goal, p, sig = stage('facebook_status', 'backup_status')
    backup.status = lambda: SimpleNamespace(connected=False, last_backup='', account='', last_sync='')
    def check_exclusion():
        other = controller.tools.execute('list_tasks', {})
        assert not other.ok and other.text.startswith('BUSY:')
        return 'cached'
    facebook.status_text = check_exclusion
    assert execute(sid, sig).state == 'done'

    # Replacing the registered implementation is not a way to acquire read authority.
    sid, raw, goal, p, sig = stage('facebook_status')
    controller.tools.tools['facebook_status'] = SimpleNamespace(forward=forbidden)
    assert execute(sid, sig).state == 'unverified'
finally:
    facebook.shutdown()
    db.close()
'''
    root = Path(__file__).resolve().parents[1]
    env = dict(os.environ, PYTHONPATH=str(root / 'src'))
    completed = subprocess.run([sys.executable, '-c', script, str(tmp_path)],
                               env=env, cwd=root, capture_output=True, text=True, timeout=45)
    assert completed.returncode == 0, completed.stdout + completed.stderr
