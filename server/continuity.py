"""Persistent, per-agent continuity records for Nova Agent.

Imported conversation parsing is deliberately implemented separately: this module
stores reviewed memories and decisions without assuming a particular export format.
"""
from __future__ import annotations

import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Header, HTTPException, Query
from pydantic import BaseModel, Field, field_validator

AGENTS = ("NOVA", "NOVAOS")
DB_PATH = Path(os.getenv("NOVA_AGENT_DB", Path(__file__).resolve().parent / "nova_agent.sqlite3"))
router = APIRouter(prefix="/continuity", tags=["continuity"])


def set_database_path(path: Path):
    """Use the main API database so all server data shares one configured file."""
    global DB_PATH
    DB_PATH = Path(path)


@contextmanager
def _connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def init_continuity_db():
    with _connect() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS continuity_memories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            agent TEXT NOT NULL CHECK(agent IN ('NOVA','NOVAOS')),
            category TEXT NOT NULL,
            content TEXT NOT NULL,
            source_ref TEXT,
            created_at REAL NOT NULL,
            updated_at REAL NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_continuity_memories_agent
            ON continuity_memories(agent, id DESC);
        CREATE TABLE IF NOT EXISTS continuity_decisions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            agent TEXT NOT NULL CHECK(agent IN ('NOVA','NOVAOS')),
            title TEXT NOT NULL,
            rationale TEXT NOT NULL,
            source_ref TEXT,
            created_at REAL NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_continuity_decisions_agent
            ON continuity_decisions(agent, id DESC);
        CREATE TABLE IF NOT EXISTS continuity_sources (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            agent TEXT NOT NULL CHECK(agent IN ('NOVA','NOVAOS')),
            source_type TEXT NOT NULL,
            source_conversation_id TEXT NOT NULL,
            title TEXT NOT NULL DEFAULT '',
            content_hash TEXT NOT NULL,
            imported_at REAL NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            UNIQUE(agent, source_type, source_conversation_id)
        );
        """)
        conn.commit()


def _authorize(token: str | None):
    expected = os.getenv("NOVA_AGENT_TOKEN", "")
    if not expected:
        raise HTTPException(503, "Serveur non configuré : définis NOVA_AGENT_TOKEN.")
    if not token or token != expected:
        raise HTTPException(401, "Jeton invalide.")


def _agent(agent: str):
    if agent not in AGENTS:
        raise HTTPException(404, "Agent inconnu.")


class MemoryCreate(BaseModel):
    agent: Literal["NOVA", "NOVAOS"]
    category: Literal["project", "working", "style", "constraint", "progress"]
    content: str = Field(min_length=1, max_length=6000)
    source_ref: str | None = Field(default=None, max_length=200)

    @field_validator("content")
    @classmethod
    def non_blank(cls, value: str):
        value = value.strip()
        if not value:
            raise ValueError("La mémoire ne peut pas être vide.")
        return value


class DecisionCreate(BaseModel):
    agent: Literal["NOVA", "NOVAOS"]
    title: str = Field(min_length=1, max_length=300)
    rationale: str = Field(min_length=1, max_length=4000)
    source_ref: str | None = Field(default=None, max_length=200)

    @field_validator("title", "rationale")
    @classmethod
    def non_blank(cls, value: str):
        value = value.strip()
        if not value:
            raise ValueError("Ce champ ne peut pas être vide.")
        return value


@router.get("/memories")
def list_memories(
    agent: Literal["NOVA", "NOVAOS"],
    category: str | None = Query(default=None, max_length=30),
    x_agent_token: str | None = Header(default=None),
):
    _authorize(x_agent_token)
    _agent(agent)
    with _connect() as conn:
        if category:
            rows = conn.execute(
                "SELECT * FROM continuity_memories WHERE agent=? AND category=? ORDER BY id DESC LIMIT 500",
                (agent, category),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM continuity_memories WHERE agent=? ORDER BY id DESC LIMIT 500",
                (agent,),
            ).fetchall()
    return [dict(row) for row in rows]


@router.post("/memories")
def create_memory(payload: MemoryCreate, x_agent_token: str | None = Header(default=None)):
    _authorize(x_agent_token)
    now = time.time()
    with _connect() as conn:
        cur = conn.execute(
            """INSERT INTO continuity_memories(agent,category,content,source_ref,created_at,updated_at)
               VALUES(?,?,?,?,?,?)""",
            (payload.agent, payload.category, payload.content, payload.source_ref, now, now),
        )
        row = conn.execute(
            "SELECT * FROM continuity_memories WHERE id=?", (cur.lastrowid,)
        ).fetchone()
        conn.commit()
    return dict(row)


@router.get("/decisions")
def list_decisions(
    agent: Literal["NOVA", "NOVAOS"],
    x_agent_token: str | None = Header(default=None),
):
    _authorize(x_agent_token)
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM continuity_decisions WHERE agent=? ORDER BY id DESC LIMIT 500",
            (agent,),
        ).fetchall()
    return [dict(row) for row in rows]


@router.post("/decisions")
def create_decision(payload: DecisionCreate, x_agent_token: str | None = Header(default=None)):
    _authorize(x_agent_token)
    now = time.time()
    with _connect() as conn:
        cur = conn.execute(
            """INSERT INTO continuity_decisions(agent,title,rationale,source_ref,created_at)
               VALUES(?,?,?,?,?)""",
            (payload.agent, payload.title, payload.rationale, payload.source_ref, now),
        )
        row = conn.execute(
            "SELECT * FROM continuity_decisions WHERE id=?", (cur.lastrowid,)
        ).fetchone()
        conn.commit()
    return dict(row)


@router.get("/sources")
def list_sources(
    agent: Literal["NOVA", "NOVAOS"],
    x_agent_token: str | None = Header(default=None),
):
    _authorize(x_agent_token)
    with _connect() as conn:
        rows = conn.execute(
            "SELECT id,agent,source_type,source_conversation_id,title,content_hash,imported_at,status "
            "FROM continuity_sources WHERE agent=? ORDER BY id DESC LIMIT 200",
            (agent,),
        ).fetchall()
    return [dict(row) for row in rows]
