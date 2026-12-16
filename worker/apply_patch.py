"""Apply a human-approved patch only in a dedicated local Git worktree.

No upstream push, main-branch change, or shell command execution occurs here.
"""
import json
import os
import subprocess
from pathlib import Path

try:
    from .repo_context import REPOSITORIES, _clone_or_validate
    from .patch_proposal import validate_proposal
except ImportError:
    from repo_context import REPOSITORIES, _clone_or_validate
    from patch_proposal import validate_proposal


def _git(repo: Path, *args: str, input_text: str | None = None) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        input=input_text, check=True, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=60,
    )
    return result.stdout.strip()


def _reject_symlink_path(root: Path, relative_path: str) -> None:
    """Refuse any existing symlink component to prevent writes outside the worktree."""
    current = root.resolve()
    for part in Path(relative_path).parts:
        current = current / part
        if current.is_symlink():
            raise ValueError(f"Chemin contenant un lien symbolique refusé : {relative_path}")
    try:
        current.resolve(strict=False).relative_to(root.resolve())
    except ValueError as exc:
        raise ValueError(f"Chemin sortant du worktree refusé : {relative_path}") from exc


def apply_proposal_in_worktree(
    repo: Path, agent: str, task_id: int, raw_proposal: str,
    worktree_root: Path,
) -> dict:
    if agent not in REPOSITORIES or task_id < 1:
        raise ValueError("Agent ou identifiant de tâche invalide.")
    proposal = validate_proposal(raw_proposal)
    if not proposal["files"]:
        raise ValueError("La proposition ne contient aucun patch à appliquer.")

    status = _git(repo, "status", "--porcelain")
    if status:
        raise RuntimeError("Dépôt de référence modifié : application refusée.")
    current_branch = _git(repo, "branch", "--show-current")
    if current_branch not in ("main", "master"):
        raise RuntimeError("Le dépôt de référence doit être sur main ou master.")

    branch_name = f"nova-agent/{agent.lower()}-task-{task_id}"
    target = (worktree_root / agent.lower() / f"task-{task_id}").resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        raise RuntimeError("Un espace de travail existe déjà pour cette tâche.")

    _git(repo, "worktree", "add", "-b", branch_name, str(target), "HEAD")
    try:
        for item in proposal["files"]:
            _reject_symlink_path(target, item["path"])
            diff = item["diff"]
            # Git itself parses the unified diff. Ensure it contains exactly
            # one file and that its parsed path matches the validated path.
            numstat = _git(target, "apply", "--numstat", input_text=diff)
            rows = [line.split("\t", 2) for line in numstat.splitlines() if line]
            if len(rows) != 1 or len(rows[0]) != 3 or rows[0][2] != item["path"]:
                raise ValueError(f"Le diff ne correspond pas à un seul fichier : {item['path']}")
            _git(target, "apply", "--check", "--whitespace=error", input_text=diff)
            _git(target, "apply", "--index", "--whitespace=error", input_text=diff)

        changed = _git(target, "diff", "--cached", "--name-only").splitlines()
        expected = sorted(item["path"] for item in proposal["files"])
        if sorted(changed) != expected:
            raise RuntimeError("La liste des fichiers modifiés ne correspond pas à la proposition.")
        return {
            "summary": proposal["summary"],
            "agent": agent,
            "task_id": task_id,
            "branch": branch_name,
            "worktree": str(target),
            "files": changed,
            "status": "applied_local",
            "pushed": False,
            "main_modified": False,
        }
    except Exception:
        # Keep the original repository untouched; remove only the failed,
        # newly-created worktree and its task branch.
        subprocess.run(
            ["git", "-C", str(repo), "worktree", "remove", "--force", str(target)],
            check=False, capture_output=True, text=True, timeout=30,
        )
        subprocess.run(
            ["git", "-C", str(repo), "branch", "-D", branch_name],
            check=False, capture_output=True, text=True, timeout=30,
        )
        raise


def apply_approved_task(agent: str, task_id: int, raw_proposal: str) -> dict:
    workspace = Path(os.getenv("NOVA_AGENT_WORKSPACE", str(Path.home() / ".nova-agent" / "workspaces"))).expanduser()
    repo = _clone_or_validate(agent, workspace)
    root = Path(os.getenv("NOVA_AGENT_APPROVED_WORKTREES", str(Path.home() / ".nova-agent" / "approved-worktrees"))).expanduser()
    return apply_proposal_in_worktree(repo, agent, task_id, raw_proposal, root)
