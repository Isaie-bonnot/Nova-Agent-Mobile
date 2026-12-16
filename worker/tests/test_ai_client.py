import pytest

from worker.ai_client import generate_plan


def test_missing_provider_configuration_returns_clear_message(monkeypatch):
    for name in ("NOVA_AI_BASE_URL", "NOVA_AI_API_KEY", "NOVA_AI_MODEL"):
        monkeypatch.delenv(name, raising=False)

    message = generate_plan("NOVA", "Ajoute un test")

    assert "Agent IA non configuré" in message
    assert "aucun appel ia" in message.lower()


def test_openai_compatible_provider_returns_plan(monkeypatch):
    monkeypatch.setenv("NOVA_AI_BASE_URL", "https://provider.example/v1/")
    monkeypatch.setenv("NOVA_AI_API_KEY", "test-secret")
    monkeypatch.setenv("NOVA_AI_MODEL", "test-model")

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": "Plan de test"}}]}

    captured = {}

    def fake_post(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return FakeResponse()

    monkeypatch.setattr("worker.ai_client.requests.post", fake_post)
    result = generate_plan("NOVAOS", "Vérifie le démarrage UEFI")

    assert result == "Plan de test"
    assert captured["url"] == "https://provider.example/v1/chat/completions"
    assert captured["headers"]["Authorization"] == "Bearer test-secret"
    assert "NOVAOS" in captured["json"]["messages"][0]["content"]


def test_invalid_provider_payload_is_rejected(monkeypatch):
    monkeypatch.setenv("NOVA_AI_BASE_URL", "https://provider.example/v1")
    monkeypatch.setenv("NOVA_AI_API_KEY", "test-secret")
    monkeypatch.setenv("NOVA_AI_MODEL", "test-model")

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"unexpected": True}

    monkeypatch.setattr("worker.ai_client.requests.post", lambda *a, **k: FakeResponse())
    with pytest.raises(RuntimeError, match="incompatible"):
        generate_plan("NOVA", "Test")
