import json

import pytest

from yaa_lite.agent.read_branch_plan import branch_plan_sha256
from yaa_lite.agent.read_branch_payload import _aad, open_branch_receipts, seal_branch_receipts
from yaa_lite.agent.read_branch_receipt import next_branch_receipt
from yaa_lite.security.manager import SecurityManager


@pytest.fixture(scope="module")
def security(tmp_path_factory):
    manager = SecurityManager(tmp_path_factory.mktemp("branch-payload-security"))
    manager.setup("synthetic branch receipt test passphrase")
    return manager


def context():
    raw = {"steps": [{"id": "check", "tool": "app_status", "arguments": {}, "depends_on": []}]}
    return raw, dict(session_id=7, run_id=3, approved_sha256=branch_plan_sha256(raw))


def test_authenticated_roundtrip(security):
    raw, ctx = context()
    receipt = next_branch_receipt(raw, run_id=3, approved_sha256=ctx["approved_sha256"], receipts=(), state="pending")
    for receipts in ((), (receipt,)):
        payload = seal_branch_receipts(security, raw, **ctx, receipts=receipts)
        assert open_branch_receipts(security, raw, **ctx, payload=payload) == receipts
        assert payload.startswith(b"YAA2")
        assert ctx["approved_sha256"].encode() not in payload


@pytest.mark.parametrize("change", ["session", "run", "plan", "ciphertext", "size", "type"])
def test_wrong_binding_rejected(security, change):
    raw, ctx = context()
    payload = seal_branch_receipts(security, raw, **ctx, receipts=())
    if change == "session":
        ctx["session_id"] = 8
    elif change == "run":
        ctx["run_id"] = 4
    elif change == "plan":
        raw["steps"][0]["tool"] = "list_tasks"
        ctx["approved_sha256"] = branch_plan_sha256(raw)
    elif change == "ciphertext":
        payload = payload[:-1] + bytes([payload[-1] ^ 1])
    elif change == "size":
        payload = b"x" * 17000
    else:
        payload = bytearray(payload)
    with pytest.raises(ValueError):
        open_branch_receipts(security, raw, **ctx, payload=payload)


@pytest.mark.parametrize("change", ["duplicate", "extra", "version", "sources", "legacy", "whitespace", "deep"])
def test_authenticated_but_malformed_payload_rejected(security, change):
    raw, ctx = context()
    record = {"version": 1, "plan_sha256": ctx["approved_sha256"], "receipts": []}
    if change == "extra":
        record["private_text"] = "not permitted"
    elif change == "version":
        record["version"] = True
    elif change == "sources":
        record["receipts"] = [{"sources": "not an array"}]
    elif change == "legacy":
        record["receipts"] = [{"state": "skipped"}]
    encoded = json.dumps(record, sort_keys=True, separators=(",", ":")).encode()
    if change == "duplicate":
        encoded = b'{"version":1,' + encoded[1:]
    elif change == "whitespace":
        encoded += b" "
    elif change == "deep":
        encoded = b"[" * 2000 + b"]" * 2000
    payload = security.encrypt(encoded, _aad(7, 3))
    with pytest.raises(ValueError):
        open_branch_receipts(security, raw, **ctx, payload=payload)


def test_bool_identity_rejected(security):
    raw, ctx = context()
    ctx["session_id"] = True
    with pytest.raises(ValueError):
        seal_branch_receipts(security, raw, **ctx, receipts=())
