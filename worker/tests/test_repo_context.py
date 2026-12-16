from worker.repo_context import (
    REPOSITORIES,
    _clone_or_validate,
    _is_safe_text_path,
    load_repository_context,
)


def test_only_two_known_projects_are_allowed(tmp_path):
    import pytest
    with pytest.raises(ValueError, match="inconnu"):
        load_repository_context("OTHER", str(tmp_path))


def test_repository_map_is_fixed_and_separate():
    assert REPOSITORIES["NOVA"].endswith("/NOVA.git")
    assert REPOSITORIES["NOVAOS"].endswith("/NovaOS.git")
    assert REPOSITORIES["NOVA"] != REPOSITORIES["NOVAOS"]


def test_existing_non_git_workspace_is_not_overwritten(tmp_path):
    import pytest
    target = tmp_path / "nova"
    target.mkdir()
    important = target / "important.txt"
    important.write_text("keep", encoding="utf-8")
    with pytest.raises(RuntimeError, match="n'est pas un dépôt Git"):
        _clone_or_validate("NOVA", tmp_path)
    assert important.read_text(encoding="utf-8") == "keep"


def test_sensitive_paths_are_excluded():
    blocked = [
        ".env", ".env.production", "config.json", "settings.toml",
        "secrets/api_token.txt", "credentials/passwords.md",
        "certificates/server.pem", "keys/private.key", "id_rsa",
    ]
    assert all(not _is_safe_text_path(path) for path in blocked)


def test_normal_source_and_docs_are_allowed():
    allowed = ["README.md", "src/main.py", "docs/architecture.md", "src/core.nova"]
    assert all(_is_safe_text_path(path) for path in allowed)
