"""Tests for review-before-execution and cloud voice provider selection."""
from __future__ import annotations
from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import threading
import time
import pytest

from yaa_lite.review_voice_v270 import (
    pending_signature, pending_is_fresh, permitted_mutation,
    _LOCAL_APPROVAL, _APPROVAL_TTL_SECONDS,
)
from yaa_lite.voice import provider_v270 as vp


def _pending(**change):
    d = dict(tool_name='approve_facebook_campaign', arguments={'plan': {'groups': 3}},
             summary='Share a verified post to three groups',
             created_at=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S'))
    d.update(change)
    return d


def test_rejects_old_pending_and_unknown_sensitive_type():
    old = _pending(created_at=(datetime.now(timezone.utc) - timedelta(seconds=_APPROVAL_TTL_SECONDS + 10)).strftime('%Y-%m-%d %H:%M:%S'))
    assert not pending_is_fresh(old)
    assert not pending_is_fresh(_pending(tool_name='save_facebook_share_rule'))
    assert pending_is_fresh(_pending())
    assert not pending_is_fresh(_pending(created_at='corrupt'))


def test_signature_binds_exact_operation_and_summary():
    a = _pending()
    assert pending_signature(a) == pending_signature(dict(a))
    assert pending_signature(a) != pending_signature(_pending(summary='Different groups'))
    assert pending_signature(a) != pending_signature(_pending(arguments={'plan': {'groups': 4}}))


def test_sensitive_execution_denied_without_local_click_token():
    _LOCAL_APPROVAL.details = None
    assert permitted_mutation('facebook_status', {})
    assert permitted_mutation('open_facebook_login', {})
    assert not permitted_mutation('approve_facebook_campaign', {'plan': {'groups': 3}})
    assert not permitted_mutation('run_facebook_rule_now', {'rule_id': 8})
    assert not permitted_mutation('save_facebook_share_rule', {})
    assert not permitted_mutation('new_unsafe_tool', {})
    _LOCAL_APPROVAL.details = dict(tool='approve_facebook_campaign',
                                  arguments=json.dumps({'plan': {'groups': 3}}, ensure_ascii=False,
                                                       separators=(',', ':'), sort_keys=True),
                                  deadline=time.monotonic() + 30)
    try:
        assert permitted_mutation('approve_facebook_campaign', {'plan': {'groups': 3}})
        assert not permitted_mutation('approve_facebook_campaign', {'plan': {'groups': 4}})
        assert not permitted_mutation('run_facebook_rule_now', {'rule_id': 8})
    finally:
        _LOCAL_APPROVAL.details = None


def test_voice_preference_is_only_allowlisted_and_does_not_store_secrets(tmp_path, monkeypatch):
    monkeypatch.setattr(vp, '_preference_path', lambda: tmp_path / 'voice.json')
    assert vp.get_voice_preference() == 'noura'
    vp.set_voice_preference('sana')
    assert vp.get_voice_preference() == 'sana'
    assert 'sana' in (tmp_path / 'voice.json').read_text(encoding='utf-8')
    with pytest.raises(ValueError):
        vp.set_voice_preference('evil_command')
    assert vp.get_voice_preference() == 'sana'
    (tmp_path / 'voice.json').write_text('{broken', encoding='utf-8')
    assert vp.get_voice_preference() == 'noura'


def test_sensitive_tokens_are_redacted_before_any_tts():
    sample = 'مفتاحك gsk_supersecret12345678 وبعده github_pat_supersecret98765432'
    out = vp.redact_sensitive_text(sample)
    assert 'gsk_' not in out and 'github_pat_' not in out
    assert 'بيانات سرية' in out


def test_sana_never_claims_it_is_groq_and_is_windows_only(monkeypatch):
    if __import__('os').name != 'nt':
        with pytest.raises(RuntimeError, match='Windows'):
            vp.speak_with_provider('sana', 'مرحبا', threading.Event())
    with pytest.raises(ValueError):
        vp.speak_with_provider('noura', 'مرحبا', threading.Event())


def test_conditional_preview_shows_exact_graph_without_approval_authority():
    from yaa_lite.agent.read_branch_plan import branch_plan_sha256, normalize_branch_plan
    from yaa_lite.review_voice_v270 import pending_branch_review_text, execute_reviewed_action
    from types import SimpleNamespace
    raw = {'steps': [dict(id='check', tool='app_status', arguments={}, depends_on=[]),
                     dict(id='report', tool='list_tasks', arguments={}, depends_on=['check'],
                          when={'step_outcome': {'step_id': 'check', 'equals': 'returned'}})]}
    pending = _pending(tool_name='approve_app_read_branch', arguments={
        'plan': raw, 'plan_sha256': branch_plan_sha256(raw), 'preview_id': 'secret-correlation',
        'unlock_generation': 'secret-unlock', 'db_epoch': 'secret-epoch'}, summary='misleading summary')
    text = pending_branch_review_text(pending)
    assert 'execution disabled' in text
    assert branch_plan_sha256(raw) in text
    assert [json.loads(line) for line in text.splitlines()[2:]] == list(normalize_branch_plan(raw))
    assert 'secret-' not in text and 'misleading summary' not in text
    assert not pending_is_fresh(pending)
    assert not permitted_mutation('approve_app_read_branch', pending['arguments'])
    calls = []
    controller = SimpleNamespace(db=SimpleNamespace(get_pending_action=lambda _: pending,
                                                    clear_pending_action=lambda _: calls.append('clear')),
                                 tools=SimpleNamespace(execute=lambda *args: calls.append(args)))
    assert not execute_reviewed_action(controller, 1, pending_signature(pending)).ok
    assert calls == []
    pending['arguments']['plan_sha256'] = '0' * 64
    assert pending_branch_review_text(pending) == ''
    assert pending_branch_review_text(_pending()) == ''


def test_goal_bound_review_validates_exact_goal_and_hides_remote_content():
    from dataclasses import asdict
    from yaa_lite.agent.read_branch_plan import branch_plan_sha256
    from yaa_lite.agent.task_contract import branch_goal_sha256, goal_contract_for_steps
    from yaa_lite.review_voice_v270 import pending_branch_review_text
    raw = {'steps': [dict(id='check', tool='app_status', arguments={}, depends_on=[]),
                     dict(id='report', tool='list_tasks', arguments={}, depends_on=['check'],
                          when={'step_outcome': {'step_id': 'check', 'equals': 'returned'}})]}
    goal = goal_contract_for_steps('هدف خاص\u202e\nfake SHA-256:', ('report',), constraints=('read only',))
    pending = _pending(tool_name='approve_app_read_branch', arguments={
        'plan': raw, 'plan_sha256': branch_plan_sha256(raw), 'preview_id': 'secret-correlation',
        'goal': json.loads(json.dumps(asdict(goal))), 'goal_sha256': branch_goal_sha256(raw, goal)})
    text = pending_branch_review_text(pending)
    assert 'execution disabled' in text
    assert 'هدف خاص' in text and 'read only' in text and goal.success_criteria[0] in text
    assert goal.outcome not in text and '\\u202e' in text and '\\n' in text
    assert '\u202e' not in text and 'secret-correlation' not in text
    assert pending['arguments']['goal_sha256'] in text
    remote = pending_branch_review_text(pending, local=False)
    assert 'execution disabled' in remote and 'هدف خاص' not in remote and 'read only' not in remote
    assert pending['arguments']['goal_sha256'] not in remote
    pending['arguments']['goal']['outcome'] = 'changed'
    assert pending_branch_review_text(pending) == ''
    assert pending_branch_review_text(pending, local=False) == ''
    del pending['arguments']['goal']
    assert pending_branch_review_text(pending) == ''
