"""Polling worker for one Nova Agent project.

The worker requests structured patch proposals and sends them for human review.
It never applies patches, writes project files, or executes commands.
"""
import argparse
import os
import time

import requests

from ai_client import generate_patch_proposal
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

            response = session.get(f"{base}/worker/{args.agent}/next", timeout=10)
            response.raise_for_status()
            task = response.json().get("task")
            if task is None:
                time.sleep(2)
                continue

            try:
                repository_context = load_repository_context(args.agent)
                message = generate_patch_proposal(args.agent, task["prompt"], repository_context)
            except Exception as exc:
                message = (
                    f"Proposition impossible ({type(exc).__name__}) : {exc}\n"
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
