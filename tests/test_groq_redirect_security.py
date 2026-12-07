from types import SimpleNamespace

import pytest

from yaa_lite.ai import runtime


@pytest.mark.parametrize("status_code", [301, 302, 303, 307, 308])
def test_groq_provider_refuses_redirects_without_following_or_logging_credentials(monkeypatch, status_code):
    monkeypatch.setattr(runtime, "get_groq_api_key", lambda required=False: "synthetic-secret-token")
    requests_made = []
    logs = []

    def post(url, **options):
        requests_made.append((url, options))
        return SimpleNamespace(
            status_code=status_code,
            ok=True,
            headers={"Location": "https://redirect-target.invalid/steal"},
        )

    monkeypatch.setattr(runtime.requests, "post", post)
    provider = runtime._GroqProvider()
    with pytest.raises(runtime.LocalAIError) as exc:
        provider.post({"model": runtime.GROQ_MODEL, "messages": []}, 12, None, logs.append)

    assert exc.value.code == "provider_redirect"
    assert len(requests_made) == 1
    url, options = requests_made[0]
    assert url == runtime.GROQ_API_URL
    assert options["allow_redirects"] is False
    assert options["headers"]["Authorization"] == "Bearer synthetic-secret-token"
    assert "synthetic-secret-token" not in " ".join(logs)
    assert "redirect-target.invalid" not in " ".join(logs)
