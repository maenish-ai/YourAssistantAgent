"""Synthetic end-to-end requests. Never access the network or a real account."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json

import pytest

from yaa_lite.capabilities import (CapabilityInterface, CapabilityProvider, CostEvidence, CostState,
                                   PrivacyImpact, PublisherTrust, ReviewedOffer, SourceKind,
                                   SourceObservation, UsageGrant)
from yaa_lite.capabilities import translation as api
from yaa_lite.capabilities import delivery

NOW = datetime(2026, 12, 14, tzinfo=timezone.utc)
HOUR = timedelta(hours=1)
SECRET = 'synthetic-test-value:fx'
SLOT = api.translation_secret_name('allowance')
TEXT = 'مرحبا'
BASE = 'https://www.deepl.com/'


def review():
    grant = UsageGrant('allowance', 'deepl-free', 'translation', NOW - HOUR, NOW + HOUR, 200, 'characters')
    offer = CapabilityProvider(
        'deepl-free', 'translation', 'Translation', 'DeepL', CapabilityInterface.API,
        BASE+'docs', ('text/plain',), ('text/plain',),
        CostEvidence(CostState.VERIFIED_ZERO, BASE+'pricing', NOW-HOUR, NOW+HOUR, grant),
        privacy_url=BASE+'privacy', terms_url=BASE+'terms', privacy_impact=PrivacyImpact.PROVIDER_PROCESSING,
        account_required=True, quota_limited=True)
    trust = PublisherTrust('deepl', 'DeepL', ('www.deepl.com',))
    sources = tuple(SourceObservation('deepl', kind, BASE+path, BASE+path, (), 'text/html', 50,
                                      'a'*64, NOW-HOUR) for kind, path in [
        (SourceKind.DOCUMENTATION, 'docs'), (SourceKind.PRICING, 'pricing'),
        (SourceKind.TERMS, 'terms'), (SourceKind.PRIVACY, 'privacy')])
    return ReviewedOffer(offer, trust, sources, 0, 100, 90)


class Response:
    def __init__(self, data, status=200, mime='application/json'):
        self.data = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.status = status
        self.mime = mime

    def getheader(self, name, fallback):
        return self.mime if name == 'Content-Type' else fallback

    def read(self, size):
        return self.data[:size]

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass


class Transport:
    def __init__(self):
        self.calls = []
        self.closed = 0
        self.fetches = []
        self.before_connect = lambda: None
        self.before_response = lambda: None
        self.usage = Response({'character_count': 12, 'character_limit': 24})
        self.output = Response({'translations': [{'detected_source_language': 'AR', 'text': 'Hello',
                                                  'billed_characters': len(TEXT)}]})

    def fetch(self, url, publisher, kind, *, now, is_current):
        assert is_current()
        self.fetches.append(url)
        return replace(next(src for src in review().sources if src.kind == kind), retrieved_at=now)

    def __call__(self, host, timeout):
        assert host == 'api-free.deepl.com' and timeout == 10
        return self

    def set_debuglevel(self, level):
        assert level == 0

    def connect(self):
        self.before_connect()

    def request(self, method, path, *, headers, body=None):
        assert headers['Authorization'] == 'DeepL-Auth-Key ' + SECRET
        assert 'Cookie' not in headers
        self.calls.append((method, path, body))

    def getresponse(self):
        self.before_response()
        return self.usage if self.calls[-1][0] == 'GET' else self.output

    def close(self):
        self.closed += 1


@pytest.fixture
def setup(goal_bound_context, monkeypatch):
    db, _, _, ctx = goal_bound_context
    db._memory_security.save_secret(SLOT, SECRET)
    network = Transport()
    monkeypatch.setattr(api, 'HTTPSConnection', network)
    translator = api.DeepLFreeTranslator(db, review(), clock=lambda: NOW, fetcher=network)
    args = dict(session_id=ctx['session_id'], request_id='request-1', text=TEXT, source='AR',
                target='EN-US', confirm=lambda _: True, is_current=lambda: True)
    return db, network, translator, args


def test_exact_approval_and_single_submission(setup):
    db, network, translator, args = setup
    prompts = []
    args['confirm'] = lambda prompt: prompts.append(prompt) or True
    result = translator.translate(**args)
    assert result.state == 'received' and result.text == 'Hello'
    assert result.sha256 == sha256(b'Hello').hexdigest() and result.characters == len(TEXT)
    assert 'Hello' not in repr(result)
    assert prompts[0].text == TEXT and TEXT not in repr(prompts)
    assert prompts[0].destination == 'api-free.deepl.com'
    assert len(network.fetches) == 4
    assert network.calls[0] == ('GET', '/v2/usage', None)
    assert network.calls[1][:2] == ('POST', '/v2/translate')
    assert json.loads(network.calls[1][2]) == dict(text=[TEXT], source_lang='AR', target_lang='EN-US',
                                                   show_billed_characters=True)
    assert translator.translate(**args).state == 'duplicate'
    assert len(network.calls) == network.closed == 2
    assert db.recent_messages('hammer', 30, session_id=args['session_id']) == []


@pytest.mark.parametrize('change', ['denied', 'truthy', 'private', 'revoked', 'language', 'oversize', 'session'])
def test_no_disclosure_before_approval(setup, change):
    db, network, translator, args = setup
    if change in ('denied', 'truthy'):
        args['confirm'] = lambda _: 1 if change == 'truthy' else False
    elif change == 'private':
        db.update_session(args['session_id'], is_private=True)
    elif change == 'revoked':
        db.update_session(args['session_id'], memory_enabled=False)
    elif change == 'language':
        args['source'] = 'auto'
    elif change == 'oversize':
        args['text'] = 'a' * 5001
    else:
        args['session_id'] = True
    assert translator.translate(**args).text is None
    assert not network.fetches and not network.calls


@pytest.mark.parametrize('usage', [
    {'character_count': 1, 'character_limit': 2}, {'character_count': False, 'character_limit': 100},
    {'character_count': -1, 'character_limit': 200}, {'character_count': 100},
    {'character_count': 3, 'character_limit': 200, 'api_key_character_limit': 200},
])
def test_no_post_for_unsupported_or_depleted_usage(setup, usage):
    _, network, translator, args = setup
    network.usage = Response(usage)
    assert translator.translate(**args).text is None
    assert network.calls == [('GET', '/v2/usage', None)]


@pytest.mark.parametrize('bad', [
    Response({}, 302), Response({}, 429), Response(b'{}', mime='text/html'),
    Response(b'x'*65537), Response(b'{"translations":[],"translations":[]}'),
    Response({'translations': []}), Response({'translations': [{}]}),
    Response({'translations': [{'text': SECRET, 'detected_source_language': 'AR', 'billed_characters': 5}]}),
    Response({'translations': [{'text': 'other', 'detected_source_language': 'AR', 'billed_characters': 6}]}),
])
def test_no_replay_after_bad_response(setup, bad):
    _, network, translator, args = setup
    network.output = bad
    assert translator.translate(**args) == api.TranslationResult('unverified')
    assert translator.translate(**args).state == 'duplicate'
    assert len(network.calls) == network.closed == 2


def test_timeout_does_not_replay(setup):
    _, network, translator, args = setup

    def fail():
        if len(network.calls) == 2:
            raise TimeoutError('private details')

    network.before_response = fail
    assert translator.translate(**args) == api.TranslationResult('unverified')
    assert translator.translate(**args).state == 'duplicate'
    assert len(network.calls) == 2


def test_cancel_during_tls_handshake(setup):
    _, network, translator, args = setup
    active = [True]
    args['is_current'] = lambda: active[0]
    network.before_connect = lambda: active.__setitem__(0, not network.calls)
    assert translator.translate(**args).text is None
    assert len(network.calls) == 1 and network.closed == 2


def test_rotation_before_submission(setup):
    db, network, translator, args = setup
    network.before_response = lambda: db._memory_security.save_secret(SLOT, 'new-synthetic-value:fx')
    assert translator.translate(**args).text is None
    assert len(network.calls) == 1


def test_wrong_publisher_or_paid_offer_refused():
    original = review()
    for invalid in (replace(original, publisher=replace(original.publisher, official_domains=('example.test',))),
                    replace(original, provider=replace(original.provider, payment_card_required=True))):
        with pytest.raises(ValueError):
            api.DeepLFreeTranslator(None, invalid, clock=lambda: NOW)


def test_key_removed_at_second_handshake_stops_post(setup):
    db, network, translator, args = setup

    def revoke():
        if network.calls:
            db._memory_security.delete_secret(SLOT)

    network.before_connect = revoke
    assert translator.translate(**args).text is None
    assert len(network.calls) == 1 and network.closed == 2


def test_revocation_after_send_suppresses_delivery(setup):
    _, network, translator, args = setup
    args['is_current'] = lambda: len(network.calls) < 2
    assert translator.translate(**args) == api.TranslationResult('unverified')
    assert len(network.calls) == 2
    args['is_current'] = lambda: True
    assert translator.translate(**args).state == 'duplicate'
    assert len(network.calls) == 2


def test_approval_reentrancy_and_no_shared_secret_fallback(setup):
    db, network, translator, args = setup
    db._memory_security.delete_secret(SLOT)
    db._memory_security.save_secret('another-service', SECRET)

    def approve(_):
        assert translator.translate(**args).state == 'busy'
        return True

    args['confirm'] = approve
    assert translator.translate(**args).text is None
    assert not network.calls and not network.fetches


def test_english_to_arabic_plain_text_only(setup):
    _, network, translator, args = setup
    args.update(text='Hello', source='EN', target='AR')
    network.output = Response({'translations': [{'text': TEXT, 'detected_source_language': 'EN',
                                                  'billed_characters': 5}]})
    result = translator.translate(**args)
    assert result.text == TEXT and result.sha256 == sha256(TEXT.encode()).hexdigest()


def test_modified_source_prevents_authenticated_requests(setup):
    _, network, translator, args = setup
    original = network.fetch
    network.fetch = lambda *a, **kw: replace(original(*a, **kw), content_sha256='b'*64)
    assert translator.translate(**args).state == 'review_required'
    assert not network.calls


@pytest.mark.parametrize('action', ['receive', 'export_revoke', 'decline', 'tamper', 'switch', 'revoke', 'cancel'])
def test_local_dialog_handling(setup, action, monkeypatch, tmp_path):
    import tkinter as tk
    import threading
    import time
    from yaa_lite.ui.translation import TranslationDialog

    db, network, translator, args = setup
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip('Tk display unavailable')
    root.session_id = args['session_id']
    root.db = db
    root.t = lambda ar, en: en
    done = threading.Event()
    resume = threading.Event()
    try:
        dialog = TranslationDialog(root, translator)
        dialog.content.insert('1.0', TEXT)
        dialog.action.invoke()
        assert dialog.action.cget('text') == 'Approve and send'
        assert 'api-free.deepl.com' in dialog.status.cget('text')
        assert not network.calls and not network.fetches
        if action == 'decline':
            dialog.destroy()
            assert dialog.cancelled.is_set() and not network.calls
            return
        if action == 'tamper':
            dialog.content.configure(state='normal')
            dialog.content.insert('end', '!')
            dialog.action.invoke()
            assert not dialog.winfo_exists() and not network.calls
            return

        def pause():
            if len(network.calls) == 1:
                done.set()
                resume.wait(timeout=5)

        network.before_response = pause
        dialog.action.invoke()
        dialog._advance()
        assert done.wait(timeout=5)
        if action == 'switch':
            root.session_id = db.create_session('hammer')
            dialog._poll()
        elif action == 'cancel':
            dialog.destroy()
        elif action == 'revoke':
            db.update_session(root.session_id, memory_enabled=False)
        resume.set()
        end = time.monotonic() + 6
        while time.monotonic() < end:
            root.update()
            if not dialog.winfo_exists() and network.closed >= 1:
                break
            if dialog.winfo_exists() and 'SHA-256' in dialog.status.cget('text'):
                break
            time.sleep(.02)
        if action in ('receive', 'export_revoke'):
            assert dialog.content.get('1.0', 'end-1c') == 'Hello'
            folder = tmp_path / 'exports'
            folder.mkdir()
            if action == 'export_revoke':
                def revoke(**kwargs):
                    db.update_session(root.session_id, memory_enabled=False)
                    return str(folder)
                monkeypatch.setattr('tkinter.filedialog.askdirectory', revoke)
                dialog.export.invoke()
                assert not list(folder.iterdir()) and not dialog.winfo_exists()
                assert len(network.calls) == 2
                return
            monkeypatch.setattr('tkinter.filedialog.askdirectory', lambda **kw: '')
            dialog.export.invoke()
            assert not list(folder.iterdir())
            monkeypatch.setattr('tkinter.filedialog.askdirectory', lambda **kw: str(folder))
            dialog.export.invoke()
            dialog.export.invoke()
            saved, = folder.iterdir()
            assert saved.read_bytes() == b'Hello'
            assert saved.name in dialog.status.cget('text')
            assert len(network.calls) == 2
            db.update_session(root.session_id, memory_enabled=False)
            dialog._monitor_result()
            assert not dialog.winfo_exists()
        else:
            assert not dialog.winfo_exists()
            assert len(network.calls) == 1
        assert db.recent_messages('hammer', 30, session_id=args['session_id']) == []
    finally:
        resume.set()
        root.destroy()


@pytest.mark.parametrize('case', ['new', 'existing', 'wrong_key', 'private', 'reunlock', 'denied'])
def test_grant_provisioning_is_local_and_create_only(setup, case):
    db, network, translator, args = setup
    security = db._memory_security
    generation = security.unlock_generation
    sid = args['session_id']
    if case != 'existing':
        security.delete_secret(SLOT)
        assert translator.needs_credential()
    if case == 'private':
        db.update_session(sid, is_private=True)
    if case == 'reunlock':
        security.unlock_with_password('synthetic goal store password')
    candidate = 'synthetic-alternative:fx' if case != 'wrong_key' else 'incorrect'
    assert translator.provision(candidate, session_id=sid, security=security,
                                generation=generation, confirmed=case != 'denied') is (case == 'new')
    expected = {'new': candidate, 'existing': SECRET}.get(case)
    assert security.load_secret(SLOT) == expected
    assert not network.calls and not network.fetches


@pytest.mark.parametrize('save', [False, True])
def test_local_credential_dialog_masks_and_never_calls_provider(setup, save):
    import tkinter as tk
    from yaa_lite.ui.translation import CredentialDialog
    db, network, translator, args = setup
    db._memory_security.delete_secret(SLOT)
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip('Tk display unavailable')
    try:
        root.db = db
        root.session_id = args['session_id']
        root.t = lambda ar, en: en
        root.status = tk.Label(root)
        dialog = CredentialDialog(root, translator)
        assert dialog.entry.cget('show') == '*'
        dialog.entry.insert(0, SECRET)
        if save:
            dialog.save.invoke()
        else:
            dialog.destroy()
        assert db._memory_security.load_secret(SLOT) == (SECRET if save else None)
        assert SECRET not in root.status.cget('text')
        assert not network.calls and not network.fetches
    finally:
        root.destroy()


@pytest.mark.parametrize('case', ['success', 'revoked', 'corrupt', 'unverified', 'collision', 'disk'])
def test_translation_delivery(tmp_path, monkeypatch, case):
    text = 'ترجمة\r\nHello 🌍'
    result = api.TranslationResult('received', text, 5, sha256(text.encode()).hexdigest())
    checks = iter([True, case != 'revoked'])
    if case == 'success':
        saved = api.save_translation(result, tmp_path, current=lambda: next(checks))
        assert saved.suffix == '.txt' and saved.read_bytes() == text.encode()
        assert list(tmp_path.iterdir()) == [saved]
        return
    if case == 'corrupt':
        result = replace(result, text='changed')
    if case == 'unverified':
        result = replace(result, state='unverified')
    if case == 'collision':
        token = delivery.uuid4()
        monkeypatch.setattr(delivery, "uuid4", lambda: token)
        existing = tmp_path / f'translation-{token.hex}.txt'
        existing.write_bytes(b'original')
    if case == 'disk':
        def fail(fd):
            raise OSError('disk full')
        monkeypatch.setattr(delivery.os, 'fsync', fail)
    with pytest.raises((ValueError, OSError)):
        api.save_translation(result, tmp_path, current=lambda: next(checks))
    assert [p.read_bytes() for p in tmp_path.iterdir()] == ([b'original'] if case == 'collision' else [])
