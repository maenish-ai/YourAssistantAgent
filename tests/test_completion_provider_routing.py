from types import SimpleNamespace

import pytest

from yaa_lite.ai import runtime
from yaa_lite.ai.profiles import QWEN


def test_model_provider_is_bound_per_runtime_and_preserves_groq_payload(monkeypatch):
    monkeypatch.delenv("YAA_LOCAL_MODEL", raising=False)
    monkeypatch.setattr(runtime, "get_groq_api_key", lambda required: "test-groq-key")
    requests = []
    cloud = runtime.LocalAIRuntime(retry_count=0)

    def post(url, **options):
        requests.append((url, options))
        return SimpleNamespace(ok=True, json=lambda: {"choices": [{"message": {"content": "Hello."}}]})

    monkeypatch.setattr(runtime.requests, "post", post)
    monkeypatch.setenv("YAA_LOCAL_MODEL", "next-runtime-model")
    monkeypatch.setenv("YAA_LOCAL_PORT", "invalid-port")
    local = runtime.LocalAIRuntime(retry_count=0)
    assert cloud.chat(QWEN, [], 128, 12) == "Hello."
    assert cloud.loaded_profile == runtime.GROQ_MODEL
    assert requests[0][0] == runtime.GROQ_API_URL
    assert requests[0][1]["json"]["model"] == runtime.GROQ_MODEL
    assert requests[0][1]["headers"]["Authorization"] == "Bearer test-groq-key"

    with pytest.raises(runtime.LocalAIError) as exc:
        local.chat(QWEN, [], 128, 12)
    assert exc.value.code == "local_configuration"
    assert local.loaded_profile is None
    assert len(requests) == 1


def test_local_provider_does_not_query_groq_credentials_on_failure(monkeypatch):
    monkeypatch.setenv("YAA_LOCAL_MODEL", "my-local-model")
    monkeypatch.setenv("YAA_LOCAL_PORT", "invalid-port")
    monkeypatch.setattr(runtime, "get_groq_api_key", lambda **_: pytest.fail("Cloud credentials requested"))
    monkeypatch.setattr(runtime.requests, "post", lambda *_a, **_kw: pytest.fail("Cloud request attempted"))
    engine = runtime.LocalAIRuntime(retry_count=2)

    with pytest.raises(runtime.LocalAIError) as exc:
        engine.native_turn(QWEN, [], None, 512, 12)
    assert exc.value.code == "local_configuration"
    assert engine.using_local_model
