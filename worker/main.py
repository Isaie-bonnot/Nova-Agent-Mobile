"""Polling worker for one Nova Agent project.

It prepares patch proposals and applies them only after a human approval,
inside a dedicated local Git worktree. It never pushes to GitHub or executes
AI-provided commands.
"""
import argparse
import os
import time

import requests

from ai_client import generate_patch_proposal
from apply_patch import apply_approved_task
from continuity_context import load_continuity_context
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
                time.sleep(3)
                continue

            # Human-approved proposals are handled before new tasks.
            approved_response = session.get(f"{base}/worker/{args.agent}/approved", timeout=10)
            approved_response.raise_for_status()
            approved = approved_response.json().get("task")
            if approved is not None:
                try:
                    applied = apply_approved_task(args.agent, approved["id"], approved["result"])
                    message = (
                        "Patch appliqué dans un espace Git local isolé.\\n"
                        f"Branche : {applied['branch']}\\n"
                        f"Fichiers : {', '.join(applied['files'])}\\n"
                        "Aucun push GitHub effectué ; main n'a pas été modifiée.\\n"
                        f"Répertoire : {applied['worktree']}"
                    )
                    success = True
                except Exception as exc:
                    message = (
                        f"Application refusée ({type(exc).__name__}) : {exc}\\n"
                        "Aucun push GitHub effectué. Vérifie le dépôt local avant toute nouvelle tentative."
                    )
                    success = False
                result = session.post(
                    f"{base}/worker/tasks/{approved['id']}/applied",
                    json={"result": message, "success": success},
                    timeout=15,
                )
                result.raise_for_status()
                print(f"[{args.agent}] approved task #{approved['id']}: {result.json()['status']}")
                continue

            response = session.get(f"{base}/worker/{args.agent}/next", timeout=10)
            response.raise_for_status()
            task = response.json().get("task")
            if task is None:
                time.sleep(2)
                continue

            try:
                repository_context = load_repository_context(args.agent)
                continuity_context = load_continuity_context(base, args.agent, session)
                message = generate_patch_proposal(
                    args.agent, task["prompt"], repository_context, continuity_context
                )
            except Exception as exc:
                message = (
                    f"Proposition impossible ({type(exc).__name__}) : {exc}\\n"
                    "Aucun patch n'a été appliqué et aucun fichier du projet n'a été modifié."
                )
            result = session.post(
                f"{base}/worker/tasks/{task['id']}/result",
                json={"result": message, "needs_review": True},
                timeout=15,
            )
            result.raise_for_status()
            print(f"[{args.agent}] task #{task['id']} proposal sent for review")
        except requests.RequestException as exc:
            print(f"[{args.agent}] connection error: {exc}")
            time.sleep(5)


if __name__ == "__main__":
    main()
