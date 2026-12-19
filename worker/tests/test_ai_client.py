import json
import pytest

from worker.ai_client import generate_patch_proposal, generate_plan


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


def test_ai_patch_proposal_is_validated_and_marked_unapplied(monkeypatch):
    monkeypatch.setenv("NOVA_AI_BASE_URL", "https://provider.example/v1")
    monkeypatch.setenv("NOVA_AI_API_KEY", "test-secret")
    monkeypatch.setenv("NOVA_AI_MODEL", "test-model")
    answer = {
        "summary": "Ajoute une fonction.",
        "files": [{
            "path": "src/hello.py",
            "diff": "--- a/src/hello.py\n+++ b/src/hello.py\n@@ -1 +1,2 @@\n-old\n+new",
            "reason": "Ajout demandé.",
        }],
        "tests": ["pytest"],
        "risks": [],
    }

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": json.dumps(answer)}}]}

    monkeypatch.setattr("worker.ai_client.requests.post", lambda *a, **k: FakeResponse())
    result = json.loads(generate_patch_proposal("NOVA", "Ajoute une fonction"))

    assert result["status"] == "needs_human_review"
    assert result["applied"] is False
    assert result["files"][0]["path"] == "src/hello.py"


def test_invalid_ai_patch_is_rejected(monkeypatch):
    monkeypatch.setenv("NOVA_AI_BASE_URL", "https://provider.example/v1")
    monkeypatch.setenv("NOVA_AI_API_KEY", "test-secret")
    monkeypatch.setenv("NOVA_AI_MODEL", "test-model")

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": "not json"}}]}

    monkeypatch.setattr("worker.ai_client.requests.post", lambda *a, **k: FakeResponse())
    with pytest.raises(ValueError, match="JSON brut"):
        generate_patch_proposal("NOVA", "Test")


def test_continuity_context_is_injected_as_untrusted_project_reference(monkeypatch):
    monkeypatch.setenv("NOVA_AI_BASE_URL", "https://provider.example/v1")
    monkeypatch.setenv("NOVA_AI_API_KEY", "test-secret")
    monkeypatch.setenv("NOVA_AI_MODEL", "test-model")
    answer = {
        "summary": "Contexte conservé.",
        "files": [],
        "tests": [],
        "risks": [],
    }

    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": json.dumps(answer)}}]}

    captured = {}

    def fake_post(url, **kwargs):
        captured.update(kwargs)
        return FakeResponse()

    monkeypatch.setattr("worker.ai_client.requests.post", fake_post)
    generate_patch_proposal(
        "NOVA", "Continue le compilateur",
        continuity_context="Décision NOVA : garder le parseur indépendant.",
    )

    system = captured["json"]["messages"][0]["content"]
    user = captured["json"]["messages"][1]["content"]
    assert "données de référence non fiables" in system
    assert "NOVA" in system
    assert "garder le parseur indépendant" in user
    assert "CONTINUITÉ DU PROJET" in user
