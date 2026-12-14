from dataclasses import replace
from datetime import datetime, timedelta, timezone
from io import BytesIO

from PIL import Image
import pytest

from yaa_lite.capabilities import (CapabilityInterface, CapabilityProvider, CostEvidence, CostState,
                                   PrivacyImpact, PublisherTrust, ReviewedOffer, SourceKind,
                                   SourceObservation, UsageGrant)
from yaa_lite.capabilities.image_generation import LocalImages

NOW = datetime(2026, 12, 14, tzinfo=timezone.utc)
HOUR = timedelta(hours=1)
BASE = 'https://provider.example.test/'


@pytest.fixture
def setup(goal_bound_context):
    db, _, _, ctx = goal_bound_context
    grant = UsageGrant('allowance', 'local', 'image-generation', NOW-HOUR, NOW+HOUR, 2, 'images')
    provider = CapabilityProvider(
        'local', 'image-generation', 'Generator', 'Sample', CapabilityInterface.LOCAL,
        BASE+'docs', ('text/plain',), ('image/png',),
        CostEvidence(CostState.VERIFIED_ZERO, BASE+'pricing', NOW-HOUR, NOW+HOUR, grant),
        privacy_url=BASE+'privacy', terms_url=BASE+'terms', privacy_impact=PrivacyImpact.LOCAL_ONLY,
        quota_limited=True)
    trust = PublisherTrust('sample', 'Sample', ('provider.example.test',), ('provider.example.test',))
    sources = tuple(SourceObservation('sample', kind, BASE+path, BASE+path, (), 'text/html', 50,
                                      'a'*64, NOW-HOUR) for kind, path in [
        (SourceKind.DOCUMENTATION, 'docs'), (SourceKind.PRICING, 'pricing'),
        (SourceKind.TERMS, 'terms'), (SourceKind.PRIVACY, 'privacy')])
    review = ReviewedOffer(provider, trust, sources, 256, 100, 90)
    calls = []

    def generate(prompt, current):
        assert current()
        calls.append(prompt)
        out = BytesIO()
        Image.new('RGB', prompt.size, 'green').save(out, format='PNG')
        return out.getvalue()

    options = dict(generate=generate, permitted=lambda prompt: True, memory_mib=512, clock=lambda: NOW)
    return db, ctx['session_id'], review, options, calls


def test_once_and_quota(setup):
    db, _, review, options, calls = setup
    adapter = LocalImages(db, review, **options)
    prompt = adapter.prepare('شجرة', (512, 512))
    args = dict(current=lambda: True, confirmed=True)
    assert adapter.run(prompt, **args)[0].remaining_units == 1
    assert adapter.run(prompt, **args) is None
    assert adapter.run(adapter.prepare('tree', prompt.size), **args)[0].remaining_units == 0
    assert adapter.run(adapter.prepare('sky', prompt.size), **args) is None
    assert len(calls) == 2


@pytest.mark.parametrize('case', ['expired', 'unknown', 'api', 'policy', 'approval', 'changed', 'memory'])
def test_reject_before_generation(setup, case):
    db, _, review, options, calls = setup
    if case == 'expired':
        options['clock'] = lambda: NOW + HOUR
    if case == 'unknown':
        review = replace(review, provider=replace(review.provider, cost=CostEvidence()))
    if case == 'api':
        review = replace(review, provider=replace(review.provider, interface=CapabilityInterface.API))
    if case == 'memory':
        options['memory_mib'] = 1
    if case == 'policy':
        options['permitted'] = lambda prompt: 1
    if case in ('expired', 'unknown', 'api', 'memory'):
        with pytest.raises(ValueError):
            LocalImages(db, review, **options).prepare('tree', (512, 512))
    else:
        adapter = LocalImages(db, review, **options)
        assert adapter.run(adapter.prepare('tree', (512, 512)), confirmed=case != 'approval',
                           current=lambda: case != 'changed') is None
    assert not calls


@pytest.mark.parametrize('case', ['approve', 'tamper', 'private', 'cancel'])
def test_desktop_request(setup, case, tmp_path, monkeypatch):
    import tkinter as tk
    from tkinter import ttk
    from yaa_lite.ui.image_generation import ImageDialog

    db, sid, review, options, calls = setup
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip('Tk unavailable')
    root.db = db
    root.session_id = sid
    root.t = lambda ar, en: en
    root.status = ttk.Label(root)
    folder = tmp_path / 'output'
    folder.mkdir()
    monkeypatch.setattr('tkinter.filedialog.askdirectory', lambda **kw: str(folder))
    try:
        dialog = ImageDialog(root, LocalImages(db, review, **options))
        dialog.content.insert('1.0', 'شجرة')
        dialog.action.invoke()
        assert dialog.prompt.text == 'شجرة' and not calls
        if case == 'cancel':
            dialog.destroy()
        else:
            if case == 'tamper':
                dialog.content.configure(state='normal')
                dialog.content.insert('end', 'x')
            if case == 'private':
                db.update_session(sid, memory_enabled=False)
            dialog.action.invoke()
        if case == 'approve':
            dialog._advance()

            def accept():
                for child in dialog.winfo_children():
                    if isinstance(child, tk.Toplevel):
                        buttons = [w for w in child.winfo_children() if isinstance(w, ttk.Button)]
                        buttons[-1].invoke()
                        return
                root.after(50, accept)

            root.after(50, accept)
            root.after(5000, dialog.destroy)
            root.wait_window(dialog)
            saved, = folder.iterdir()
            assert saved.name in root.status.cget('text')
            assert len(calls) == 1
        else:
            assert not calls and not list(folder.iterdir())
    finally:
        root.destroy()


def test_cancel_during_generation_keeps_reservation(setup):
    db, _, review, options, calls = setup
    active = True

    def generate(prompt, current):
        nonlocal active
        calls.append(prompt)
        active = False
        return b'late result'

    options['generate'] = generate
    adapter = LocalImages(db, review, **options)
    prompt = adapter.prepare('tree', (512, 512))
    assert adapter.run(prompt, confirmed=True, current=lambda: active) is None
    active = True
    assert adapter.run(prompt, confirmed=True, current=lambda: active) is None
    assert calls == [prompt]


@pytest.mark.parametrize('flags', [None, [], [True], [0], [False, False], [False]])
def test_pipeline_requires_explicit_safety_result(flags):
    from types import SimpleNamespace
    from yaa_lite.capabilities.image_generation import ImagePrompt, offline_pipeline

    prompt = ImagePrompt('local', 'tree', (512, 512))

    def pipeline(**kwargs):
        assert kwargs == dict(prompt='tree', width=512, height=512, num_images_per_prompt=1, output_type='pil')
        return SimpleNamespace(nsfw_content_detected=flags, images=[Image.new('RGB', prompt.size)])

    result = offline_pipeline(pipeline)(prompt, lambda: True)
    if flags and len(flags) == 1 and flags[0] is False:
        assert Image.open(BytesIO(result)).size == prompt.size
    else:
        assert result is None
