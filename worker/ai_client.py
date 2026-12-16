"""Minimal OpenAI-compatible AI adapter for Nova Agent planning.

No API key is stored in the repository. This adapter only requests a plan;
it does not execute tools, shell commands, or modify project files.
"""
import os
import requests


SYSTEM_PROMPT = """Tu es un agent de développement logiciel du projet {agent}.
Analyse la demande et propose un plan concret, prudent et vérifiable.
Réponds en français avec : objectif, fichiers probablement concernés,
étapes, tests à lancer et risques. Ne prétends jamais avoir modifié des
fichiers ou exécuté des tests. Tu n'as aucun accès au dépôt ni au terminal.
Si la demande manque de contexte, indique précisément ce qui manque."""


def generate_plan(agent: str, prompt: str) -> str:
    base_url = os.getenv("NOVA_AI_BASE_URL", "").rstrip("/")
    api_key = os.getenv("NOVA_AI_API_KEY", "")
    model = os.getenv("NOVA_AI_MODEL", "")
    if not base_url or not api_key or not model:
        return (
            "Agent IA non configuré. Définis NOVA_AI_BASE_URL, "
            "NOVA_AI_API_KEY et NOVA_AI_MODEL sur le PC serveur. "
            "Aucun appel IA n'a été effectué et aucun fichier n'a été modifié."
        )

    response = requests.post(
        f"{base_url}/chat/completions",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={
            "model": model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT.format(agent=agent)},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2,
        },
        timeout=90,
    )
    response.raise_for_status()
    payload = response.json()
    try:
        content = payload["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError("Réponse IA incompatible avec l'API Chat Completions.") from exc
    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("Le fournisseur IA a renvoyé une réponse vide.")
    return content.strip()
