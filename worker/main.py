"""Small polling worker for one Nova Agent project.

This process only transports tasks/results. It deliberately does not execute
shell commands or edit repositories yet; those capabilities require a separate,
reviewed executor with an explicit allowlist.
"""
import argparse
import os
import time
import requests
from ai_client import generate_plan
from repo_context import load_repository_context


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent", choices=("NOVA", "NOVAOS"), required=True)
    parser.add_argument("--server", default=os.getenv("NOVA_AGENT_URL", "http://127.0.0.1:8787"))
    args = parser.parse_args()
    token = os.getenv("NOVA_AGENT_TOKEN")
    if not token:
        raise SystemExit("Set NOVA_AGENT_TOKEN before starting the worker.")

    session = requests.Session()
    session.headers.update({"X-Agent-Token": token})
    base = args.server.rstrip("/")
    print(f"[{args.agent}] worker connected to {base}")

    while True:
        try:
            hb = session.post(f"{base}/worker/{args.agent}/heartbeat",
                              json={"status": "idle"}, timeout=10)
            hb.raise_for_status()
            state = hb.json()
            if state["control"] in ("pause", "stop"):
                # Keep the process alive so Resume can reactivate it.
                time.sleep(3)
                continue

            response = session.get(f"{base}/worker/{args.agent}/next", timeout=10)
            response.raise_for_status()
            task = response.json().get("task")
            if task is None:
                time.sleep(2)
                continue

            # AI can analyze and plan, but cannot access or modify repositories.
            try:
                repository_context = load_repository_context(args.agent)\n                message = generate_plan(args.agent, task["prompt"], repository_context)
            except Exception as exc:
                message = (
                    f"Échec de l'analyse IA ({type(exc).__name__}). "
                    "Vérifie la configuration du fournisseur et réessaie. "
                    "Aucun fichier du dépôt n'a été modifié."
                )
            result = session.post(
                f"{base}/worker/tasks/{task['id']}/result",
                json={"result": message, "needs_review": True},
                timeout=15,
            )
            result.raise_for_status()
            print(f"[{args.agent}] task #{task['id']} received and queued for review")
        except requests.RequestException as exc:
            print(f"[{args.agent}] connection error: {exc}")
            time.sleep(5)


if __name__ == "__main__":
    main()
