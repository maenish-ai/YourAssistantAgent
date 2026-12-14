"""Terminal UI status must still have valid authenticated evidence at display time."""
import pytest

from yaa_lite.agent.read_branch_runner import run_reviewed_branch
from yaa_lite.agent.tools import ToolExecution
from yaa_lite.review_voice_v270 import pending_signature, verified_local_branch_display_state


@pytest.mark.parametrize('change', ['none', 'revoke', 'private', 'reunlock', 'ciphertext', 'projection', 'state', 'wrong_session'])
def test_display_rechecks_terminal_evidence(goal_bound_context, change):
    db, _, _, args = goal_bound_context
    sid = args['session_id']
    security = db._memory_security
    pending = db.get_pending_action(sid)
    generation = security.unlock_generation
    result = run_reviewed_branch(db, session_id=sid, expected_signature=pending_signature(pending),
        execute=lambda *a: ToolExecution(True, 'private result'), is_current=lambda: True)
    assert result.state == 'done'
    assert verified_local_branch_display_state(db, sid, pending, result, generation) == 'done'
    if change == 'revoke':
        db.update_session(sid, memory_enabled=False)
        db.update_session(sid, memory_enabled=True)
    elif change == 'private':
        db.update_session(sid, is_private=True)
    elif change == 'reunlock':
        security.unlock_with_password('synthetic goal store password')
    elif change == 'wrong_session':
        sid = db.create_session('hammer')
    elif change != 'none':
        with db._lock, db._connect() as con:
            if change == 'ciphertext':
                con.execute('UPDATE desktop_run_payloads SET payload=? WHERE run_id=?', (b'corrupt', result.run_id))
            elif change == 'projection':
                con.execute("UPDATE desktop_run_steps SET state='unknown' WHERE run_id=? AND step=1", (result.run_id,))
            else:
                con.execute("UPDATE desktop_runs SET state='failed' WHERE id=?", (result.run_id,))
    assert verified_local_branch_display_state(db, sid, pending, result, generation) == ('done' if change == 'none' else 'unverified')
