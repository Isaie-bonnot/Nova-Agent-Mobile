from pathlib import Path

import pytest

from worker.repo_context import REPOSITORIES, load_repository_context, _clone_or_validate


def test_only_two_known_projects_are_allowed(tmp_path):
    with pytest.raises(ValueError, match="inconnu"):
        load_repository_context("OTHER", str(tmp_path))


def test_repository_map_is_fixed_and_separate():
    assert REPOSITORIES["NOVA"].endswith("/NOVA.git")
    assert REPOSITORIES["NOVAOS"].endswith("/NovaOS.git")
    assert REPOSITORIES["NOVA"] != REPOSITORIES["NOVAOS"]


def test_existing_non_git_workspace_is_not_overwritten(tmp_path):
    target = tmp_path / "nova"
    target.mkdir()
    important = target / "important.txt"
    important.write_text("keep", encoding="utf-8")
    with pytest.raises(RuntimeError, match="n'est pas un dépôt Git"):
        _clone_or_validate("NOVA", tmp_path)
    assert important.read_text(encoding="utf-8") == "keep"
