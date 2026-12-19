import importlib
import os
import sys

from fastapi.testclient import TestClient


def make_client(tmp_path, monkeypatch):
    monkeypatch.setenv("NOVA_AGENT_TOKEN", "continuity-test-token")
    if "server.continuity" in sys.modules:
        del sys.modules["server.continuity"]
    module = importlib.import_module("server.continuity")
    monkeypatch.setattr(module, "DB_PATH", tmp_path / "continuity.sqlite3")
    module.init_continuity_db()
    app = __import__("fastapi").FastAPI()
    app.include_router(module.router)
    return module, TestClient(app)


def headers():
    return {"X-Agent-Token": "continuity-test-token"}


def test_memory_is_persisted_and_isolated_by_agent(tmp_path, monkeypatch):
    _, client = make_client(tmp_path, monkeypatch)
    with client:
        created = client.post("/continuity/memories", headers=headers(), json={
            "agent": "NOVA", "category": "project",
            "content": "NOVA keeps its own compiler architecture."
        })
        assert created.status_code == 200
        assert created.json()["agent"] == "NOVA"
        assert len(client.get("/continuity/memories?agent=NOVA", headers=headers()).json()) == 1
        assert client.get("/continuity/memories?agent=NOVAOS", headers=headers()).json() == []


def test_decision_keeps_source_reference(tmp_path, monkeypatch):
    _, client = make_client(tmp_path, monkeypatch)
    with client:
        response = client.post("/continuity/decisions", headers=headers(), json={
            "agent": "NOVAOS", "title": "Keep kernel modules separate",
            "rationale": "Preserve the existing architecture.",
            "source_ref": "conversation:abc/message:42"
        })
        assert response.status_code == 200
        assert response.json()["source_ref"] == "conversation:abc/message:42"
        assert client.get("/continuity/decisions?agent=NOVAOS", headers=headers()).json()[0]["title"] == "Keep kernel modules separate"


def test_invalid_agent_is_rejected_by_schema(tmp_path, monkeypatch):
    _, client = make_client(tmp_path, monkeypatch)
    with client:
        response = client.get("/continuity/memories?agent=OTHER", headers=headers())
    assert response.status_code == 422


def test_private_continuity_routes_require_token(tmp_path, monkeypatch):
    _, client = make_client(tmp_path, monkeypatch)
    with client:
        response = client.get("/continuity/memories?agent=NOVA")
    assert response.status_code == 401


def test_blank_memory_is_rejected(tmp_path, monkeypatch):
    _, client = make_client(tmp_path, monkeypatch)
    with client:
        response = client.post("/continuity/memories", headers=headers(), json={
            "agent": "NOVA", "category": "working", "content": "   "
        })
    assert response.status_code == 422
