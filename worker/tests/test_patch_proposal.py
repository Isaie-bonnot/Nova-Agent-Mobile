import json
import pytest
from worker.patch_proposal import validate_proposal


def payload():
    return {
        "summary": "Ajoute un contrôle simple.",
        "files": [{
            "path": "src/example.py",
            "diff": "--- a/src/example.py\n+++ b/src/example.py\n@@ -1 +1,2 @@\n-old\n+new",
            "reason": "Met à jour l'exemple.",
        }],
        "tests": ["pytest"],
        "risks": [],
    }


def test_valid_patch_is_returned_for_review_only():
    result = validate_proposal(json.dumps(payload()))
    assert result["status"] == "needs_human_review"
    assert result["applied"] is False
    assert result["files"][0]["path"] == "src/example.py"


@pytest.mark.parametrize("path", [
    "../outside.py", "/etc/passwd", ".env", ".env.production",
    "secrets/token.txt", "config/private.key", "config.json", "settings.yaml", "src/passwords.md",
])
def test_unsafe_paths_are_rejected(path):
    item = payload()
    item["files"][0]["path"] = path
    item["files"][0]["diff"] = f"--- a/{path}\n+++ b/{path}\n@@ -1 +1 @@\n-a\n+b"
    with pytest.raises(ValueError, match="Chemin"):
        validate_proposal(json.dumps(item))


def test_mismatched_diff_header_is_rejected():
    item = payload()
    item["files"][0]["diff"] = "--- a/other.py\n+++ b/other.py\n@@ -1 +1 @@\n-a\n+b"
    with pytest.raises(ValueError, match="En-têtes"):
        validate_proposal(json.dumps(item))


def test_markdown_fenced_json_is_rejected():
    with pytest.raises(ValueError, match="JSON brut"):
        validate_proposal(chr(96) * 3 + "json\n{}\n" + chr(96) * 3)


def test_too_many_files_are_rejected():
    item = payload()
    item["files"] = item["files"] * 9
    with pytest.raises(ValueError, match="8 fichiers"):
        validate_proposal(json.dumps(item))
