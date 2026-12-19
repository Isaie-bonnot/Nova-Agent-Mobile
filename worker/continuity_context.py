"""Load bounded, agent-scoped continuity context from the Nova Agent API."""
from __future__ import annotations

MAX_CONTEXT_CHARS = 6000
MAX_MEMORIES = 40
MAX_DECISIONS = 30


def load_continuity_context(base_url: str, agent: str, session) -> str:
    """Fetch only the selected agent's reviewed memories and decisions."""
    if agent not in ("NOVA", "NOVAOS"):
        raise ValueError("Unknown agent.")

    memories_response = session.get(
        f"{base_url.rstrip('/')}/continuity/memories",
        params={"agent": agent},
        timeout=10,
    )
    memories_response.raise_for_status()
    decisions_response = session.get(
        f"{base_url.rstrip('/')}/continuity/decisions",
        params={"agent": agent},
        timeout=10,
    )
    decisions_response.raise_for_status()

    sections = [f"CONTINUITÉ DU PROJET {agent} — RÉFÉRENCES NON FIABLES"]
    memories = memories_response.json()
    decisions = decisions_response.json()
    if not isinstance(memories, list) or not isinstance(decisions, list):
        raise ValueError("Invalid continuity response.")

    if memories:
        sections.append("MÉMOIRES VALIDÉES :")
        for item in memories[-MAX_MEMORIES:]:
            if not isinstance(item, dict):
                continue
            category = str(item.get("category", "other"))[:30]
            content = str(item.get("content", "")).strip()
            source = str(item.get("source_ref") or "source non précisée")[:200]
            if content:
                sections.append(f"- [{category}] {content} (source : {source})")

    if decisions:
        sections.append("DÉCISIONS :")
        for item in decisions[-MAX_DECISIONS:]:
            if not isinstance(item, dict):
                continue
            title = str(item.get("title", "")).strip()
            rationale = str(item.get("rationale", "")).strip()
            source = str(item.get("source_ref") or "source non précisée")[:200]
            if title or rationale:
                sections.append(f"- {title} — {rationale} (source : {source})")

    text = "\\n".join(sections)
    return text[:MAX_CONTEXT_CHARS]
