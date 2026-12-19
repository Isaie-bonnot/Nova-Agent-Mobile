from __future__ import annotations

import os
import sqlite3
import time
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Header, HTTPException, Query
from pydantic import BaseModel, Field, field_validator

from server.continuity import (
    init_continuity_db,
    router as continuity_router,
    set_database_path as set_continuity_database_path,
)

APP_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.getenv("NOVA_AGENT_DB", APP_DIR / "nova_agent.sqlite3"))
API_TOKEN = os.getenv("NOVA_AGENT_TOKEN", "")
AGENTS = ("NOVA", "NOVAOS")

@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    set_continuity_database_path(DB_PATH)
    init_continuity_db()
    yield


app = FastAPI(title="Nova Agent API", version="0.2.0", lifespan=lifespan)
app.include_router(continuity_router)


@contextmanager
def db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS agents (
            id TEXT PRIMARY KEY, status TEXT NOT NULL DEFAULT 'offline',
            control TEXT NOT NULL DEFAULT 'run', last_seen REAL
        );
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT, agent TEXT NOT NULL,
            prompt TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'queued',
            result TEXT, created_at REAL NOT NULL, updated_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT, agent TEXT NOT NULL,
            role TEXT NOT NULL, content TEXT NOT NULL, created_at REAL NOT NULL
        );
        """)
        for agent in AGENTS:
            c.execute("INSERT OR IGNORE INTO agents(id,status,control) VALUES(?,?,?)",
                      (agent, "offline", "run"))


def authorize(x_agent_token: str | None):
    if not API_TOKEN:
        raise HTTPException(503, "Serveur non configuré : définis NOVA_AGENT_TOKEN.")
    if not x_agent_token or x_agent_token != API_TOKEN:
        raise HTTPException(401, "Jeton invalide.")


def valid_agent(agent: str):
    if agent not in AGENTS:
        raise HTTPException(404, "Agent inconnu.")


class TaskCreate(BaseModel):
    agent: Literal["NOVA", "NOVAOS"]
    prompt: str = Field(min_length=1, max_length=8000)

    @field_validator("prompt")
    @classmethod
    def prompt_must_contain_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("La consigne ne peut pas être vide.")
        return value


class Control(BaseModel):
    status: Literal["run", "pause", "stop"]


class Decision(BaseModel):
    decision: Literal["approve", "reject", "retry"]


class WorkerHeartbeat(BaseModel):
    status: Literal["idle", "working", "paused", "offline"] = "idle"


class WorkerResult(BaseModel):
    result: str = Field(min_length=1, max_length=20000)
    needs_review: bool = True


class ApplyResult(BaseModel):
    result: str = Field(min_length=1, max_length=12000)
    success: bool


@app.get("/health")
def health():
    return {"ok": True, "service": "Nova Agent API", "version": "0.2.0"}


@app.get("/agents")
def get_agents(x_agent_token: str | None = Header(default=None)):
    authorize(x_agent_token)
    with db() as c:
        return [dict(r) for r in c.execute("SELECT * FROM agents ORDER BY id")]


@app.get("/messages/{agent}")
def get_messages(agent: str, x_agent_token: str | None = Header(default=None)):
    authorize(x_agent_token)
    valid_agent(agent)
    with db() as c:
        rows = c.execute(
            "SELECT id,role,content,created_at FROM messages WHERE agent=? ORDER BY id DESC LIMIT 200",
            (agent,)).fetchall()
    return [dict(r) for r in reversed(rows)]


@app.get("/tasks")
def get_tasks(agent: Literal["NOVA", "NOVAOS"] | None = Query(default=None),
              x_agent_token: str | None = Header(default=None)):
    authorize(x_agent_token)
    with db() as c:
        if agent:
            rows = c.execute("SELECT * FROM tasks WHERE agent=? ORDER BY id DESC LIMIT 100",
                             (agent,)).fetchall()
        else:
            rows = c.execute("SELECT * FROM tasks ORDER BY id DESC LIMIT 100").fetchall()
    return [dict(r) for r in rows]


@app.post("/tasks")
def create_task(payload: TaskCreate, x_agent_token: str | None = Header(default=None)):
    authorize(x_agent_token)
    now = time.time()
    with db() as c:
        cur = c.execute("INSERT INTO tasks(agent,prompt,status,created_at,updated_at) VALUES(?,?,?,?,?)",
                        (payload.agent, payload.prompt.strip(), "queued", now, now))
        task_id = cur.lastrowid
        c.execute("INSERT INTO messages(agent,role,content,created_at) VALUES(?,?,?,?)",
                  (payload.agent, "user", payload.prompt.strip(), now))
    return {"id": task_id, "agent": payload.agent, "status": "queued"}


@app.post("/agents/{agent}/control")
def control_agent(agent: str, payload: Control,
                  x_agent_token: str | None = Header(default=None)):
    authorize(x_agent_token)
    valid_agent(agent)
    with db() as c:
        c.execute("UPDATE agents SET control=? WHERE id=?", (payload.status, agent))
        c.execute("INSERT INTO messages(agent,role,content,created_at) VALUES(?,?,?,?)",
                  (agent, "system", f"Commande de contrôle : {payload.status}", time.time()))
    return {"agent": agent, "control": payload.status}


@app.post("/tasks/{task_id}/decision")
def decide_task(task_id: int, payload: Decision,
                x_agent_token: str | None = Header(default=None)):
    authorize(x_agent_token)
    with db() as c:
        task = c.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        if not task:
            raise HTTPException(404, "Tâche introuvable.")
        if task["status"] != "needs_review":
            raise HTTPException(409, "Cette tâche n'attend pas de décision.")
        status = {"approve": "approved", "reject": "rejected", "retry": "queued"}[payload.decision]
        result = task["result"] if payload.decision != "retry" else None
        changed = c.execute(
            "UPDATE tasks SET status=?,result=?,updated_at=? WHERE id=? AND status='needs_review'",
            (status, result, time.time(), task_id),
        ).rowcount
        if not changed:
            raise HTTPException(409, "La tâche a déjà reçu une décision.")
        c.execute("INSERT INTO messages(agent,role,content,created_at) VALUES(?,?,?,?)",
                  (task["agent"], "system", f"Tâche #{task_id} : {payload.decision}", time.time()))
    return {"id": task_id, "status": status}


@app.post("/worker/{agent}/heartbeat")
def worker_heartbeat(agent: str, payload: WorkerHeartbeat,
                     x_agent_token: str | None = Header(default=None)):
    authorize(x_agent_token)
    valid_agent(agent)
    with db() as c:
        control = c.execute("SELECT control FROM agents WHERE id=?", (agent,)).fetchone()["control"]
        status = "paused" if control == "pause" else payload.status
        if control == "stop":
            status = "offline"
        c.execute("UPDATE agents SET status=?,last_seen=? WHERE id=?",
                  (status, time.time(), agent))
    return {"agent": agent, "status": status, "control": control}


@app.get("/worker/{agent}/next")
def worker_next(agent: str, x_agent_token: str | None = Header(default=None)):
    authorize(x_agent_token)
    valid_agent(agent)
    with db() as c:
        state = c.execute("SELECT control FROM agents WHERE id=?", (agent,)).fetchone()
        if state["control"] != "run":
            return {"task": None, "control": state["control"]}
        now = time.time()
        # Claim in one SQL statement so concurrent workers cannot receive
        # the same queued task. Re-check control inside the statement too.
        task = c.execute(
            """
            UPDATE tasks
            SET status='working', updated_at=?
            WHERE id=(
                SELECT t.id FROM tasks AS t
                JOIN agents AS a ON a.id=t.agent
                WHERE t.agent=? AND t.status='queued' AND a.control='run'
                ORDER BY t.id LIMIT 1
            )
            AND status='queued'
            RETURNING *
            """,
            (now, agent),
        ).fetchone()
        if not task:
            return {"task": None, "control": "run"}
        c.execute("UPDATE agents SET status='working',last_seen=? WHERE id=?", (now, agent))
        return {"task": dict(task), "control": "run"}


@app.get("/worker/{agent}/approved")
def worker_approved(agent: str, x_agent_token: str | None = Header(default=None)):
    """Atomically claim one task explicitly approved by a human."""
    authorize(x_agent_token)
    valid_agent(agent)
    with db() as c:
        state = c.execute("SELECT control FROM agents WHERE id=?", (agent,)).fetchone()
        if state["control"] != "run":
            return {"task": None, "control": state["control"]}
        now = time.time()
        # Claim and transition in one statement: two workers must never
        # receive the same human-approved patch.
        task = c.execute(
            """
            UPDATE tasks
            SET status='applying', updated_at=?
            WHERE id=(
                SELECT t.id FROM tasks AS t
                JOIN agents AS a ON a.id=t.agent
                WHERE t.agent=? AND t.status='approved' AND a.control='run'
                ORDER BY t.id LIMIT 1
            )
            AND status='approved'
            RETURNING *
            """,
            (now, agent),
        ).fetchone()
        if not task:
            return {"task": None, "control": "run"}
        return {"task": dict(task), "control": "run"}


@app.post("/worker/tasks/{task_id}/applied")
def worker_apply_result(task_id: int, payload: ApplyResult,
                        x_agent_token: str | None = Header(default=None)):
    authorize(x_agent_token)
    with db() as c:
        task = c.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        if not task:
            raise HTTPException(404, "Tâche introuvable.")
        if task["status"] != "applying":
            raise HTTPException(409, "La tâche n'est pas en cours d'application.")
        status = "applied_local" if payload.success else "apply_failed"
        now = time.time()
        changed = c.execute(
            "UPDATE tasks SET status=?,result=?,updated_at=? WHERE id=? AND status='applying'",
            (status, payload.result, now, task_id),
        ).rowcount
        if not changed:
            raise HTTPException(409, "La tâche a déjà reçu un résultat d'application.")
        c.execute("UPDATE agents SET status='idle',last_seen=? WHERE id=?",
                  (now, task["agent"]))
        c.execute("INSERT INTO messages(agent,role,content,created_at) VALUES(?,?,?,?)",
                  (task["agent"], "assistant", payload.result, now))
    return {"id": task_id, "status": status}


@app.post("/worker/tasks/{task_id}/result")
def worker_result(task_id: int, payload: WorkerResult,
                  x_agent_token: str | None = Header(default=None)):
    authorize(x_agent_token)
    with db() as c:
        task = c.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        if not task:
            raise HTTPException(404, "Tâche introuvable.")
        if task["status"] != "working":
            raise HTTPException(409, "La tâche n'est plus en cours de traitement.")
        status = "needs_review" if payload.needs_review else "completed"
        now = time.time()
        changed = c.execute(
            "UPDATE tasks SET status=?,result=?,updated_at=? WHERE id=? AND status='working'",
            (status, payload.result, now, task_id),
        ).rowcount
        if not changed:
            raise HTTPException(409, "Un autre worker a déjà transmis le résultat.")
        c.execute("UPDATE agents SET status='idle',last_seen=? WHERE id=?",
                  (now, task["agent"]))
        c.execute("INSERT INTO messages(agent,role,content,created_at) VALUES(?,?,?,?)",
                  (task["agent"], "assistant", payload.result, now))
    return {"id": task_id, "status": status}
