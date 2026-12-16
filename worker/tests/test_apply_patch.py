import subprocess
from pathlib import Path

import pytest

from worker.apply_patch import apply_proposal_in_worktree


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True, capture_output=True, text=True,
    )
    return result.stdout.strip()


def make_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "source"
    repo.mkdir()
    git(repo, "init", "-b", "main")
    git(repo, "config", "user.email", "test@example.invalid")
    git(repo, "config", "user.name", "Nova Agent Tests")
    (repo / "src").mkdir()
    (repo / "src" / "example.py").write_text("value = 1\n", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-m", "initial")
    return repo


def proposal(diff: str) -> str:
    import json
    return json.dumps({
        "summary": "Change a test value.",
        "files": [{
            "path": "src/example.py",
            "diff": diff,
            "reason": "Test isolated patch application.",
        }],
        "tests": [],
        "risks": [],
    })


def test_approved_patch_is_applied_only_in_separate_worktree(tmp_path):
    repo = make_repo(tmp_path)
    diff = (
        "--- a/src/example.py\n+++ b/src/example.py\n"
        "@@ -1 +1 @@\n-value = 1\n+value = 2\n"
    )

    result = apply_proposal_in_worktree(
        repo, "NOVA", 42, proposal(diff), tmp_path / "worktrees"
    )

    assert result["branch"] == "nova-agent/nova-task-42"
    assert result["pushed"] is False
    assert result["main_modified"] is False
    assert (Path(result["worktree"]) / "src/example.py").read_text() == "value = 2\n"
    assert (repo / "src/example.py").read_text() == "value = 1\n"
    assert git(repo, "branch", "--show-current") == "main"


def test_invalid_or_multi_file_diff_is_rejected_and_worktree_cleaned(tmp_path):
    repo = make_repo(tmp_path)
    diff = (
        "--- a/src/example.py\n+++ b/src/example.py\n"
        "@@ -1 +1 @@\n-value = 1\n+value = 2\n"
        "--- a/other.py\n+++ b/other.py\n@@ -0,0 +1 @@\n+oops\n"
    )
    with pytest.raises(Exception):
        apply_proposal_in_worktree(
            repo, "NOVA", 43, proposal(diff), tmp_path / "worktrees"
        )
    assert git(repo, "branch", "--show-current") == "main"
    assert not (tmp_path / "worktrees" / "nova" / "task-43").exists()
    assert "nova-agent/nova-task-43" not in git(repo, "branch", "--list")


def test_patch_cannot_write_through_repository_symlink(tmp_path):
    repo = make_repo(tmp_path)
    outside = tmp_path / "outside.py"
    outside.write_text("value = 1\n", encoding="utf-8")
    (repo / "src" / "link.py").symlink_to(outside)
    git(repo, "add", "src/link.py")
    git(repo, "commit", "-m", "add symlink fixture")
    diff = (
        "--- a/src/link.py\n+++ b/src/link.py\n"
        "@@ -1 +1 @@\n-value = 1\n+value = 9\n"
    )
    raw = proposal(diff).replace("src/example.py", "src/link.py")
    with pytest.raises(ValueError, match="lien symbolique"):
        apply_proposal_in_worktree(repo, "NOVA", 44, raw, tmp_path / "worktrees")
    assert outside.read_text(encoding="utf-8") == "value = 1\n"
    assert git(repo, "branch", "--show-current") == "main"
