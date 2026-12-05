from email.utils import formatdate
import time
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



@pytest.mark.parametrize("status_code", [408, 429, 503])
def test_groq_retries_transient_http_errors_and_honors_retry_after(monkeypatch, status_code):
    monkeypatch.delenv("YAA_LOCAL_MODEL", raising=False)
    monkeypatch.setattr(runtime, "get_groq_api_key", lambda required: "test-groq-key")
    responses = [
        SimpleNamespace(ok=False, status_code=status_code, headers={"Retry-After": "0"}),
        SimpleNamespace(
            ok=True,
            json=lambda: {"choices": [{"message": {"content": "Recovered."}}]},
        ),
    ]
    requests_made = []
    sleeps = []

    def post(url, **options):
        requests_made.append((url, options))
        return responses.pop(0)

    monkeypatch.setattr(runtime.requests, "post", post)
    monkeypatch.setattr(runtime.time, "sleep", lambda delay: sleeps.append(delay))
    engine = runtime.LocalAIRuntime(retry_count=1)
    engine._write_log = lambda _message: None

    assert engine.chat(QWEN, [], 128, 12) == "Recovered."
    assert len(requests_made) == 2
    assert requests_made[0][0] == runtime.GROQ_API_URL
    assert sleeps == [0.0]


def test_groq_does_not_retry_authentication_errors(monkeypatch):
    monkeypatch.delenv("YAA_LOCAL_MODEL", raising=False)
    monkeypatch.setattr(runtime, "get_groq_api_key", lambda required: "test-groq-key")
    requests_made = []

    def post(url, **options):
        requests_made.append(url)
        return SimpleNamespace(ok=False, status_code=401, headers={})

    monkeypatch.setattr(runtime.requests, "post", post)
    engine = runtime.LocalAIRuntime(retry_count=2)
    engine._write_log = lambda _message: None

    with pytest.raises(runtime.LocalAIError) as exc:
        engine.chat(QWEN, [], 128, 12)

    assert exc.value.code == "auth"
    assert exc.value.retryable is False
    assert requests_made == [runtime.GROQ_API_URL]


def test_local_provider_retries_temporary_http_errors_without_cloud_fallback(monkeypatch):
    monkeypatch.setenv("YAA_LOCAL_MODEL", "test-local-model")
    monkeypatch.setenv("YAA_LOCAL_PORT", "8080")
    monkeypatch.setattr(
        runtime,
        "get_groq_api_key",
        lambda **_kwargs: pytest.fail("Local inference must not request Groq credentials"),
    )
    requests_made = []
    sleeps = []

    class FakeSession:
        trust_env = True

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def post(self, url, **_options):
            requests_made.append(url)
            if len(requests_made) == 1:
                return SimpleNamespace(status_code=503, headers={"Retry-After": "0"})
            return SimpleNamespace(
                status_code=200,
                json=lambda: {"choices": [{"message": {"content": "Local recovered."}}]},
            )

    monkeypatch.setattr(runtime.requests, "Session", FakeSession)
    monkeypatch.setattr(runtime.time, "sleep", lambda delay: sleeps.append(delay))
    engine = runtime.LocalAIRuntime(retry_count=1)
    engine._write_log = lambda _message: None

    assert engine.chat(QWEN, [], 128, 12) == "Local recovered."
    assert requests_made == [
        "http://127.0.0.1:8080/v1/chat/completions",
        "http://127.0.0.1:8080/v1/chat/completions",
    ]
    assert sleeps == [0.0]
    assert engine.using_local_model



def test_openai_compatible_provider_uses_encrypted_key_and_validated_endpoint(monkeypatch, tmp_path):
    from yaa_lite.security.manager import SecurityManager

    security = SecurityManager(tmp_path)
    security.setup("synthetic password", "every_launch")
    security.save_secret("ai-provider-custom", "synthetic-api-key")
    requests_made = []

    def post(url, **options):
        requests_made.append((url, options))
        return SimpleNamespace(ok=True, json=lambda: {"choices": [{"message": {"content": "Hello from custom."}}]})

    monkeypatch.setattr(runtime.requests, "post", post)
    engine = runtime.LocalAIRuntime(
        retry_count=0, security=security, provider_id="openai_compatible",
        provider_model="test-model", provider_base_url="https://api.example.test/v1",
    )
    assert engine.chat(QWEN, [], 128, 12) == "Hello from custom."
    url, options = requests_made[0]
    assert url == "https://api.example.test/v1/chat/completions"
    assert options["headers"]["Authorization"] == "Bearer synthetic-api-key"
    assert options["json"]["model"] == "test-model"
    assert "synthetic-api-key" not in str(engine.__dict__)


@pytest.mark.parametrize("url", [
    "http://example.com/v1", "https://user:pass@example.com/v1",
    "https://example.com/v1?token=secret", "https://example.com/v1#fragment",
    "file:///etc/passwd", "//example.com/v1",
])
def test_openai_compatible_provider_rejects_unsafe_urls(url):
    with pytest.raises(runtime.LocalAIError) as exc:
        runtime._validated_compatible_endpoint(url)
    assert exc.value.code == "provider_configuration"


def test_openai_compatible_provider_allows_loopback_http_only():
    assert runtime._validated_compatible_endpoint("http://127.0.0.1:8080/v1") == "http://127.0.0.1:8080/v1/chat/completions"


def test_runtime_provider_reconfiguration_keeps_existing_groq_default(monkeypatch):
    monkeypatch.delenv("YAA_LOCAL_MODEL", raising=False)
    monkeypatch.setattr(runtime, "get_groq_api_key", lambda required=False: "synthetic-key")
    engine = runtime.LocalAIRuntime(retry_count=0)
    assert engine._provider.name == "GroqCloud"
    assert engine.loaded_profile == runtime.GROQ_MODEL



def test_openai_compatible_startup_probe_does_not_require_groq_credentials(monkeypatch, tmp_path):
    from yaa_lite.security.manager import SecurityManager

    security = SecurityManager(tmp_path)
    security.setup("synthetic password", "every_launch")
    security.save_secret("ai-provider-custom", "synthetic-api-key")
    requests_made = []

    def post(url, **options):
        requests_made.append((url, options))
        return SimpleNamespace(
            ok=True,
            json=lambda: {"choices": [{"message": {"content": "ready"}}]},
        )

    monkeypatch.setattr(runtime, "get_groq_api_key",
                        lambda **_kwargs: pytest.fail("Custom provider must not request Groq credentials"))
    monkeypatch.setattr(runtime.requests, "post", post)
    engine = runtime.LocalAIRuntime(
        retry_count=0, security=security, provider_id="openai_compatible",
        provider_model="test-model", provider_base_url="https://api.example.test/v1",
    )

    assert engine.loaded_profile is None
    engine.ensure_started(QWEN)
    assert engine.loaded_profile == "test-model"
    assert requests_made[0][0] == "https://api.example.test/v1/chat/completions"



def test_openai_compatible_missing_secret_fails_closed_without_groq_fallback(monkeypatch, tmp_path):
    from yaa_lite.security.manager import SecurityManager

    security = SecurityManager(tmp_path)
    security.setup("synthetic password", "every_launch")
    monkeypatch.setattr(runtime, "get_groq_api_key",
                        lambda **_kwargs: pytest.fail("Custom provider must not fall back to Groq"))
    engine = runtime.LocalAIRuntime(
        retry_count=0, security=security, provider_id="openai_compatible",
        provider_model="test-model", provider_base_url="https://api.example.test/v1",
    )

    with pytest.raises(runtime.LocalAIError) as exc:
        engine.chat(QWEN, [], 128, 12)
    assert exc.value.code == "missing_key"



def test_anthropic_adapter_omits_removed_sampling_parameters(monkeypatch):
    requests_made = []

    def post(url, **options):
        requests_made.append((url, options))
        return SimpleNamespace(ok=True, json=lambda: {
            "content": [{"type": "text", "text": "ready"}],
            "stop_reason": "end_turn",
        })

    monkeypatch.setattr(runtime.requests, "post", post)
    provider = runtime._AnthropicProvider("claude-test-model", "synthetic-anthropic-key")
    provider.post({
        "messages": [{"role": "user", "content": "Reply ready."}],
        "max_completion_tokens": 128,
        # These are accepted by the shared OpenAI-shaped runtime payload, but
        # must never leak into the Anthropic 2026-10-21 Messages API body.
        "temperature": 0.15,
        "top_p": 0.8,
        "top_k": 40,
    }, timeout=12, status=None, write_log=lambda _message: None)

    assert len(requests_made) == 1
    url, options = requests_made[0]
    assert url == "https://api.anthropic.com/v1/messages"
    body = options["json"]
    assert not {"temperature", "top_p", "top_k"}.intersection(body)


def test_anthropic_provider_maps_native_tool_use_and_tool_results(monkeypatch, tmp_path):
    from yaa_lite.security.manager import SecurityManager

    security = SecurityManager(tmp_path)
    security.setup("synthetic password", "every_launch")
    security.save_secret("ai-provider-anthropic", "synthetic-anthropic-key")
    responses = [
        SimpleNamespace(ok=True, json=lambda: {
            "content": [
                {"type": "text", "text": "I will check."},
                {"type": "tool_use", "id": "toolu_123", "name": "list_windows", "input": {}},
            ],
            "stop_reason": "tool_use",
        }),
        SimpleNamespace(ok=True, json=lambda: {
            "content": [{"type": "text", "text": "Two windows found."}],
            "stop_reason": "end_turn",
        }),
    ]
    requests_made = []

    def post(url, **options):
        requests_made.append((url, options))
        return responses.pop(0)

    monkeypatch.setattr(runtime, "get_groq_api_key",
                        lambda **_kwargs: pytest.fail("Anthropic must not request Groq credentials"))
    monkeypatch.setattr(runtime.requests, "post", post)
    engine = runtime.LocalAIRuntime(
        retry_count=0, security=security, provider_id="anthropic",
        provider_model="claude-test-model",
    )
    tools = [{
        "type": "function",
        "function": {
            "name": "list_windows",
            "description": "List open windows",
            "parameters": {"type": "object", "properties": {}},
        },
    }]

    first = engine.native_turn(QWEN, [{"role": "user", "content": "List open windows."}],
                               tools, 1024, 12)
    assert first["content"] == "I will check."
    assert first["tool_calls"][0]["id"] == "toolu_123"
    assert first["tool_calls"][0]["function"]["name"] == "list_windows"
    assert first["tool_calls"][0]["arguments"] == {}

    second_messages = [
        {"role": "user", "content": "List open windows."},
        {"role": "assistant", "content": first["content"], "tool_calls": first["tool_calls"]},
        {"role": "tool", "tool_call_id": "toolu_123", "name": "list_windows", "content": "[]"},
    ]
    second = engine.native_turn(QWEN, second_messages, tools, 1024, 12)
    assert second["content"] == "Two windows found."
    assert second["tool_calls"] == []

    url, options = requests_made[0]
    assert url == "https://api.anthropic.com/v1/messages"
    assert options["headers"]["Authorization"] == "Bearer synthetic-anthropic-key"
    assert options["headers"]["anthropic-version"] == "2026-10-21"
    body = options["json"]
    assert body["model"] == "claude-test-model"
    assert body["system"] == QWEN.system_prompt
    assert body["tools"][0]["input_schema"] == {"type": "object", "properties": {}}
    assert body["tool_choice"] == {"type": "auto"}
    assert not {"temperature", "top_p", "top_k"}.intersection(body)

    second_body = requests_made[1][1]["json"]
    assert not {"temperature", "top_p", "top_k"}.intersection(second_body)
    assert second_body["messages"][1]["content"][1] == {
        "type": "tool_use", "id": "toolu_123", "name": "list_windows", "input": {},
    }
    assert second_body["messages"][2]["content"][0] == {
        "type": "tool_result", "tool_use_id": "toolu_123", "content": "[]",
    }


def test_anthropic_startup_probe_uses_encrypted_key_without_groq(monkeypatch, tmp_path):
    from yaa_lite.security.manager import SecurityManager

    security = SecurityManager(tmp_path)
    security.setup("synthetic password", "every_launch")
    security.save_secret("ai-provider-anthropic", "synthetic-anthropic-key")
    requests_made = []

    def post(url, **options):
        requests_made.append((url, options))
        return SimpleNamespace(ok=True, json=lambda: {
            "content": [{"type": "text", "text": "ready"}],
            "stop_reason": "end_turn",
        })

    monkeypatch.setattr(runtime, "get_groq_api_key",
                        lambda **_kwargs: pytest.fail("Anthropic startup must not request Groq credentials"))
    monkeypatch.setattr(runtime.requests, "post", post)
    engine = runtime.LocalAIRuntime(
        retry_count=0, security=security, provider_id="anthropic",
        provider_model="claude-test-model",
    )
    assert engine.loaded_profile is None
    engine.ensure_started(QWEN)
    assert engine.loaded_profile == "claude-test-model"
    assert requests_made[0][0] == "https://api.anthropic.com/v1/messages"


def test_runtime_reconfigure_refreshes_encrypted_provider_key(monkeypatch, tmp_path):
    from yaa_lite.security.manager import SecurityManager

    security = SecurityManager(tmp_path)
    security.setup("synthetic password", "every_launch")
    security.save_secret("ai-provider-custom", "first-synthetic-key")
    engine = runtime.LocalAIRuntime(
        retry_count=0, security=security, provider_id="openai_compatible",
        provider_model="test-model", provider_base_url="https://api.example.test/v1",
    )
    assert engine._provider.api_key == "first-synthetic-key"

    security.save_secret("ai-provider-custom", "second-synthetic-key")
    engine.reconfigure(
        3072, 2, retry_count=0, provider_id="openai_compatible",
        provider_model="test-model", provider_base_url="https://api.example.test/v1",
        refresh_provider=True,
    )
    assert engine._provider.api_key == "second-synthetic-key"



def test_runtime_can_switch_from_groq_to_anthropic(monkeypatch, tmp_path):
    from yaa_lite.security.manager import SecurityManager

    security = SecurityManager(tmp_path)
    security.setup("synthetic password", "every_launch")
    security.save_secret("ai-provider-anthropic", "synthetic-anthropic-key")
    monkeypatch.setattr(runtime, "get_groq_api_key", lambda required=False: "synthetic-groq-key")
    engine = runtime.LocalAIRuntime(retry_count=0, security=security, provider_id="groq")
    assert engine.provider_id == "groq"

    engine.reconfigure(
        3072, 2, retry_count=0, provider_id="anthropic",
        provider_model="claude-test-model", refresh_provider=True,
    )
    assert engine.provider_id == "anthropic"
    assert engine._provider.name == "Anthropic Claude"
    assert engine._provider.api_key == "synthetic-anthropic-key"


@pytest.mark.parametrize("http_date", [False, True])
def test_groq_does_not_retry_before_long_provider_cooldown(monkeypatch, http_date):
    header = formatdate(time.time() + 120, usegmt=True) if http_date else "60"
    monkeypatch.delenv("YAA_LOCAL_MODEL", raising=False)
    monkeypatch.setattr(runtime, "get_groq_api_key", lambda required: "test-key")
    requests_made = []

    def post(url, **options):
        requests_made.append(url)
        return SimpleNamespace(ok=False, status_code=429, headers={"Retry-After": header})

    monkeypatch.setattr(runtime.requests, "post", post)
    monkeypatch.setattr(runtime.time, "sleep", lambda delay: pytest.fail("Long cooldown was slept or shortened"))
    engine = runtime.LocalAIRuntime(retry_count=2)
    engine._write_log = lambda _message: None
    with pytest.raises(runtime.LocalAIError) as exc:
        engine.chat(QWEN, [], 128, 12)

    assert exc.value.code == "rate_limit"
    assert exc.value.retry_after >= 60
    assert requests_made == [runtime.GROQ_API_URL]


@pytest.mark.parametrize("cooldown", [3, 60])
def test_provider_cooldown_blocks_later_requests_until_expiration(monkeypatch, cooldown):
    monkeypatch.delenv("YAA_LOCAL_MODEL", raising=False)
    monkeypatch.setattr(runtime, "get_groq_api_key", lambda required: "test-key")
    now = [100.0]
    monkeypatch.setattr(runtime.time, "monotonic", lambda: now[0])
    sent = []

    def post(url, **options):
        sent.append(url)
        if len(sent) == 1:
            return SimpleNamespace(ok=False, status_code=429, headers={"Retry-After": str(cooldown)})
        return SimpleNamespace(ok=True, json=lambda: {"choices": [{"message": {"content": "ready"}}]})

    monkeypatch.setattr(runtime.requests, "post", post)
    engine = runtime.LocalAIRuntime(retry_count=0)
    for instant in (100, 100 + cooldown - 1):
        now[0] = instant
        with pytest.raises(runtime.LocalAIError) as exc:
            engine.chat(QWEN, [], 128, 12)
        assert exc.value.code == "rate_limit"
    from yaa_lite import fast_stream_v250 as stream

    monkeypatch.setattr(stream, "_APPLIED", False)
    monkeypatch.setattr(runtime.LocalAIRuntime, "native_turn", runtime.LocalAIRuntime.native_turn)
    stream.apply_stream_v250()
    with pytest.raises(runtime.LocalAIError) as exc:
        engine.native_turn(QWEN, [], None, 128, 12, status=lambda _: None)
    assert exc.value.code == "rate_limit"
    assert sent == [runtime.GROQ_API_URL]

    now[0] = 100 + cooldown
    assert engine.chat(QWEN, [], 128, 12) == "ready"
    assert len(sent) == 2


def test_ui_progress_callback_uses_selected_non_groq_provider(monkeypatch):
    from yaa_lite import fast_stream_v250 as stream

    monkeypatch.delenv("YAA_LOCAL_MODEL", raising=False)
    monkeypatch.setattr(runtime, "get_groq_api_key", lambda required: None)
    engine = runtime.LocalAIRuntime(retry_count=0)
    sent = []

    def post(payload, timeout, status, write_log):
        sent.append(payload["model"])
        return {"choices": [{"message": {"content": "selected provider reply"}}]}

    engine._provider = SimpleNamespace(name="Selected provider", model="selected", is_local=False, post=post)
    monkeypatch.setattr(stream.requests, "post", lambda *a, **kw: pytest.fail("Groq was contacted"))
    monkeypatch.setattr(stream, "_APPLIED", False)
    monkeypatch.setattr(runtime.LocalAIRuntime, "native_turn", runtime.LocalAIRuntime.native_turn)
    stream.apply_stream_v250()

    result = engine.native_turn(QWEN, [], None, 128, 12, status=lambda _: None)
    assert result["content"] == "selected provider reply"
    assert sent == ["selected"]


@pytest.mark.parametrize("settings_source", ["environment", "saved", "reconfigured"])
def test_explicit_local_chat_uses_only_configured_loopback_and_keeps_provider(monkeypatch, settings_source):
    monkeypatch.delenv("YAA_LOCAL_MODEL", raising=False)
    monkeypatch.setenv("YAA_LOCAL_CHAT_MODEL", "local-chat")
    monkeypatch.setenv("YAA_LOCAL_PORT", "8081")
    monkeypatch.setattr(runtime, "get_groq_api_key", lambda required: "test-key")
    monkeypatch.setattr(runtime.requests, "post", lambda *a, **kw: pytest.fail("Cloud request attempted"))
    local_settings = {}
    if settings_source != "environment":
        monkeypatch.setenv("YAA_LOCAL_CHAT_MODEL", "ignored-model")
        monkeypatch.setenv("YAA_LOCAL_PORT", "9999")
        local_settings = {"local_chat_model": "local-chat", "local_chat_port": "8081"}
    engine = runtime.LocalAIRuntime(**(local_settings if settings_source == "saved" else {}))
    if settings_source == "reconfigured":
        engine.reconfigure(engine.context_tokens, engine.threads, **local_settings)
    configured = engine._provider
    observed = []

    class Session:
        trust_env = True

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, **options):
            observed.append((url, options))
            assert self.trust_env is False
            return SimpleNamespace(status_code=200, json=lambda: {
                "choices": [{"message": {"content": "جواب محلي"}}],
            })

    monkeypatch.setattr(runtime.requests, "Session", Session)
    assert engine.chat_local(QWEN, "سؤال خاص") == "جواب محلي"
    assert engine._provider is configured
    [(url, options)] = observed
    assert url == "http://127.0.0.1:8081/v1/chat/completions"
    assert options["allow_redirects"] is False
    assert "headers" not in options
    assert options["json"]["model"] == "local-chat"
    assert "tools" not in options["json"]


@pytest.mark.parametrize("streaming", [False, True])
def test_provider_change_during_native_request_does_not_send_to_either_provider(monkeypatch, streaming):
    from yaa_lite import fast_stream_v250 as stream

    monkeypatch.delenv("YAA_LOCAL_MODEL", raising=False)
    monkeypatch.setattr(runtime, "get_groq_api_key", lambda required: "test-key")
    monkeypatch.setattr(runtime.requests, "post", lambda *a, **kw: pytest.fail("Provider was contacted"))
    engine = runtime.LocalAIRuntime()
    if streaming:
        monkeypatch.setattr(stream, "_APPLIED", False)
        monkeypatch.setattr(runtime.LocalAIRuntime, "native_turn", runtime.LocalAIRuntime.native_turn)
        stream.apply_stream_v250()

    def select_local(_):
        engine.reconfigure(engine.context_tokens, engine.threads, provider_id="local", provider_model="local-chat")

    with pytest.raises(runtime.LocalAIError) as exc:
        engine.native_turn(QWEN, [], None, 128, 12, status=select_local)
    assert exc.value.code == "provider_changed"


def test_local_chat_cooldown_does_not_block_selected_cloud_provider(monkeypatch):
    monkeypatch.delenv("YAA_LOCAL_MODEL", raising=False)
    monkeypatch.setattr(runtime, "get_groq_api_key", lambda required: "test-key")
    clock = [100.0]
    monkeypatch.setattr(runtime.time, "monotonic", lambda: clock[0])
    local_calls = []

    def local_post(provider, payload, timeout, status, log):
        local_calls.append(provider.port)
        if len(local_calls) == 1:
            raise runtime.LocalAIError("Busy", code="local_unavailable", retryable=True, retry_after=30)
        return {"choices": [{"message": {"content": "local reply"}}]}

    monkeypatch.setattr(runtime._LoopbackProvider, "post", local_post)
    monkeypatch.setattr(runtime.requests, "post", lambda *args, **kwargs: SimpleNamespace(
        ok=True, json=lambda: {"choices": [{"message": {"content": "cloud reply"}}]},
    ))
    engine = runtime.LocalAIRuntime(local_chat_model="local-model", local_chat_port="8081")

    with pytest.raises(runtime.LocalAIError):
        engine.chat_local(QWEN, "First question")
    clock[0] = 105.0
    with pytest.raises(runtime.LocalAIError) as blocked:
        engine.chat_local(QWEN, "Second question")
    assert blocked.value.retry_after == 25.0
    assert local_calls == ["8081"]
    assert engine.chat(QWEN, [], 128, 12) == "cloud reply"
    clock[0] = 130.0
    assert engine.chat_local(QWEN, "Third question") == "local reply"
    assert local_calls == ["8081", "8081"]
