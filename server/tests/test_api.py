import importlib
import sys
from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient


def make_client(tmp_path, monkeypatch):
    # Isolate each test from any real server database or token.
    if "server.main" in sys.modules:
        del sys.modules["server.main"]
    module = importlib.import_module("server.main")
    monkeypatch.setattr(module, "DB_PATH", tmp_path / "test.sqlite3")
    monkeypatch.setattr(module, "API_TOKEN", "test-secret")
    return module, TestClient(module.app)


def headers():
    return {"X-Agent-Token": "test-secret"}


def test_health_is_public(tmp_path, monkeypatch):
    _, client = make_client(tmp_path, monkeypatch)
    with client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["ok"] is True


def test_private_routes_require_token(tmp_path, monkeypatch):
    _, client = make_client(tmp_path, monkeypatch)
    with client:
        response = client.get("/agents")
    assert response.status_code == 401


def test_task_lifecycle_and_agent_isolation(tmp_path, monkeypatch):
    _, client = make_client(tmp_path, monkeypatch)
    with client:
        created = client.post(
            "/tasks", headers=headers(),
            json={"agent": "NOVA", "prompt": "Add a parser test"},
        )
        assert created.status_code == 200
        task_id = created.json()["id"]

        nova_tasks = client.get("/tasks?agent=NOVA", headers=headers()).json()
        os_tasks = client.get("/tasks?agent=NOVAOS", headers=headers()).json()
        assert len(nova_tasks) == 1
        assert os_tasks == []

        claimed = client.get("/worker/NOVA/next", headers=headers()).json()
        assert claimed["task"]["id"] == task_id
        assert claimed["task"]["status"] == "working"

        result = client.post(
            f"/worker/tasks/{task_id}/result", headers=headers(),
            json={"result": "Patch prepared; waiting for human review.", "needs_review": True},
        )
        assert result.status_code == 200
        assert result.json()["status"] == "needs_review"

        review = client.get("/tasks?agent=NOVA", headers=headers()).json()[0]
        assert review["status"] == "needs_review"
        assert review["result"].startswith("Patch prepared")

        decision = client.post(
            f"/tasks/{task_id}/decision", headers=headers(),
            json={"decision": "approve"},
        )
        assert decision.status_code == 200
        assert decision.json()["status"] == "approved"

        approved = client.get("/worker/NOVA/approved", headers=headers())
        assert approved.status_code == 200
        assert approved.json()["task"]["id"] == task_id
        assert approved.json()["task"]["status"] == "applying"

        applied = client.post(
            f"/worker/tasks/{task_id}/applied", headers=headers(),
            json={"result": "Patch local prêt sur nova-agent/nova-task-1.", "success": True},
        )
        assert applied.status_code == 200
        assert applied.json()["status"] == "applied_local"


def test_pause_blocks_task_claim_until_resumed(tmp_path, monkeypatch):
    _, client = make_client(tmp_path, monkeypatch)
    with client:
        task = client.post(
            "/tasks", headers=headers(),
            json={"agent": "NOVAOS", "prompt": "Inspect boot log"},
        ).json()

        paused = client.post(
            "/agents/NOVAOS/control", headers=headers(),
            json={"status": "pause"},
        )
        assert paused.status_code == 200
        blocked = client.get("/worker/NOVAOS/next", headers=headers()).json()
        assert blocked["task"] is None
        assert blocked["control"] == "pause"

        client.post(
            "/agents/NOVAOS/control", headers=headers(),
            json={"status": "run"},
        )
        resumed = client.get("/worker/NOVAOS/next", headers=headers()).json()
        assert resumed["task"]["id"] == task["id"]


def test_decision_only_allowed_for_pending_review_and_retry_clears_result(tmp_path, monkeypatch):
    _, client = make_client(tmp_path, monkeypatch)
    with client:
        created = client.post(
            "/tasks", headers=headers(),
            json={"agent": "NOVA", "prompt": "Prepare a small patch"},
        ).json()
        task_id = created["id"]

        invalid = client.post(
            f"/tasks/{task_id}/decision", headers=headers(),
            json={"decision": "approve"},
        )
        assert invalid.status_code == 409

        client.get(f"/worker/NOVA/next", headers=headers())
        client.post(
            f"/worker/tasks/{task_id}/result", headers=headers(),
            json={"result": "proposal payload", "needs_review": True},
        )
        retry = client.post(
            f"/tasks/{task_id}/decision", headers=headers(),
            json={"decision": "retry"},
        )
        assert retry.status_code == 200
        task = client.get("/tasks?agent=NOVA", headers=headers()).json()[0]
        assert task["status"] == "queued"
        assert task["result"] is None


def test_approved_task_waits_while_paused_and_records_apply_failure(tmp_path, monkeypatch):
    _, client = make_client(tmp_path, monkeypatch)
    with client:
        created = client.post(
            "/tasks", headers=headers(),
            json={"agent": "NOVAOS", "prompt": "Prepare a safe boot patch"},
        ).json()
        task_id = created["id"]

        client.get("/worker/NOVAOS/next", headers=headers())
        client.post(
            f"/worker/tasks/{task_id}/result", headers=headers(),
            json={"result": "validated proposal", "needs_review": True},
        )
        approved = client.post(
            f"/tasks/{task_id}/decision", headers=headers(),
            json={"decision": "approve"},
        )
        assert approved.json()["status"] == "approved"

        client.post(
            "/agents/NOVAOS/control", headers=headers(),
            json={"status": "pause"},
        )
        blocked = client.get("/worker/NOVAOS/approved", headers=headers()).json()
        assert blocked["task"] is None
        assert blocked["control"] == "pause"

        client.post(
            "/agents/NOVAOS/control", headers=headers(),
            json={"status": "run"},
        )
        claimed = client.get("/worker/NOVAOS/approved", headers=headers()).json()
        assert claimed["task"]["id"] == task_id
        assert claimed["task"]["status"] == "applying"

        duplicate_claim = client.get("/worker/NOVAOS/approved", headers=headers()).json()
        assert duplicate_claim["task"] is None

        failed = client.post(
            f"/worker/tasks/{task_id}/applied", headers=headers(),
            json={"result": "Application refused: repository not clean.", "success": False},
        )
        assert failed.status_code == 200
        assert failed.json()["status"] == "apply_failed"

        current = client.get("/tasks?agent=NOVAOS", headers=headers()).json()[0]
        assert current["status"] == "apply_failed"
        assert "repository not clean" in current["result"]

        duplicate = client.post(
            f"/worker/tasks/{task_id}/applied", headers=headers(),
            json={"result": "duplicate report", "success": True},
        )
        assert duplicate.status_code == 409


def test_worker_cannot_claim_same_task_twice_or_overwrite_review_result(tmp_path, monkeypatch):
    _, client = make_client(tmp_path, monkeypatch)
    with client:
        created = client.post(
            "/tasks", headers=headers(),
            json={"agent": "NOVA", "prompt": "Prepare one proposal"},
        ).json()
        task_id = created["id"]

        first = client.get("/worker/NOVA/next", headers=headers()).json()
        assert first["task"]["id"] == task_id
        second = client.get("/worker/NOVA/next", headers=headers()).json()
        assert second["task"] is None

        submitted = client.post(
            f"/worker/tasks/{task_id}/result", headers=headers(),
            json={"result": "first proposal", "needs_review": True},
        )
        assert submitted.status_code == 200

        stale = client.post(
            f"/worker/tasks/{task_id}/result", headers=headers(),
            json={"result": "stale overwrite", "needs_review": True},
        )
        assert stale.status_code == 409
        current = client.get("/tasks?agent=NOVA", headers=headers()).json()[0]
        assert current["result"] == "first proposal"
        assert current["status"] == "needs_review"



def test_blank_prompt_is_rejected(tmp_path, monkeypatch):
    _, client = make_client(tmp_path, monkeypatch)
    with client:
        response = client.post(
            "/tasks", headers=headers(),
            json={"agent": "NOVA", "prompt": "   \n  "},
        )
    assert response.status_code == 422


def test_concurrent_workers_claim_each_stage_only_once(tmp_path, monkeypatch):
    module, client = make_client(tmp_path, monkeypatch)
    with client:
        created = client.post(
            "/tasks", headers=headers(),
            json={"agent": "NOVA", "prompt": "Prepare a concurrency-safe patch"},
        ).json()
        task_id = created["id"]

        # Call the endpoint function concurrently against the same SQLite DB.
        with ThreadPoolExecutor(max_workers=8) as pool:
            queued_claims = list(pool.map(
                lambda _: module.worker_next("NOVA", "test-secret"),
                range(8),
            ))
        successful_queued = [item["task"] for item in queued_claims if item["task"]]
        assert len(successful_queued) == 1
        assert successful_queued[0]["id"] == task_id

        result = client.post(
            f"/worker/tasks/{task_id}/result", headers=headers(),
            json={"result": "proposal", "needs_review": True},
        )
        assert result.status_code == 200
        decision = client.post(
            f"/tasks/{task_id}/decision", headers=headers(),
            json={"decision": "approve"},
        )
        assert decision.status_code == 200

        with ThreadPoolExecutor(max_workers=8) as pool:
            approved_claims = list(pool.map(
                lambda _: module.worker_approved("NOVA", "test-secret"),
                range(8),
            ))
        successful_approved = [item["task"] for item in approved_claims if item["task"]]
        assert len(successful_approved) == 1
        assert successful_approved[0]["id"] == task_id



def test_private_routes_fail_closed_without_server_token(tmp_path, monkeypatch):
    module, client = make_client(tmp_path, monkeypatch)
    monkeypatch.setattr(module, "API_TOKEN", "")
    with client:
        response = client.get("/agents")
    assert response.status_code == 503
    assert "NOVA_AGENT_TOKEN" in response.json()["detail"]
