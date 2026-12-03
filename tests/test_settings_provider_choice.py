from yaa_lite.ui.settings_view import _resolve_combo_choice


def test_localized_provider_choice_resolves_to_stable_provider_id():
    choices = {
        "ai_provider": {
            "GroqCloud": "groq",
            "OpenAI-compatible": "openai_compatible",
            "Anthropic Claude": "anthropic",
        }
    }
    assert _resolve_combo_choice(choices, "ai_provider", "Anthropic Claude") == "anthropic"
    assert _resolve_combo_choice(choices, "ai_provider", "GroqCloud") == "groq"
    assert _resolve_combo_choice(choices, "ai_provider", "local") == "local"
