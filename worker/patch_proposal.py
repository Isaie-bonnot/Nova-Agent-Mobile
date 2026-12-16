"""Validate AI-generated patch proposals without applying them."""
import json
from pathlib import PurePosixPath

ALLOWED_SUFFIXES = {".py", ".dart", ".js", ".jsx", ".ts", ".tsx", ".html", ".css", ".md", ".txt", ".json", ".toml", ".yaml", ".yml", ".xml", ".gradle", ".kt", ".java", ".c", ".h", ".cpp", ".hpp", ".rs", ".nova", ".sh", ".ps1", ".bat"}
BLOCKED_PARTS = {".git", ".github", ".ssh", ".aws", ".azure", ".config", "secrets", "credentials", "certificates", "private"}
BLOCKED_NAMES = {".env", "credentials", "secrets", "secret", "token", "tokens", "id_rsa", "id_ed25519", "authorized_keys", "known_hosts"}


def _safe_path(value: str) -> bool:
    if not isinstance(value, str) or not value or len(value) > 240 or "\\" in value:
        return False
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in ("", ".", "..") for part in path.parts):
        return False
    parts = [part.lower() for part in path.parts]
    name = path.name.lower()
    stem = path.stem.lower()
    if any(part in BLOCKED_PARTS or part.startswith(".env") for part in parts):
        return False
    if name in BLOCKED_NAMES or stem in {"config", "settings"} or name.startswith(".env"):
        return False
    if any(word in name for word in ("password", "credential", "secret", "token", "private")):
        return False
    return path.suffix.lower() in ALLOWED_SUFFIXES or name == "makefile"


def validate_proposal(raw: str) -> dict:
    if not isinstance(raw, str) or len(raw) > 50000:
        raise ValueError("Proposition IA trop volumineuse ou invalide.")
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, TypeError) as exc:
        raise ValueError("La réponse IA doit être un JSON brut valide, sans bloc Markdown.") from exc
    if not isinstance(data, dict):
        raise ValueError("La proposition doit être un objet JSON.")
    summary, files = data.get("summary"), data.get("files")
    tests, risks = data.get("tests", []), data.get("risks", [])
    if not isinstance(summary, str) or not summary.strip() or len(summary) > 1200:
        raise ValueError("Résumé de proposition absent ou trop long.")
    if not isinstance(files, list) or len(files) > 8:
        raise ValueError("La proposition doit contenir au maximum 8 fichiers.")
    if not isinstance(tests, list) or len(tests) > 20 or not all(isinstance(x, str) and len(x) <= 500 for x in tests):
        raise ValueError("Liste de tests invalide.")
    if not isinstance(risks, list) or len(risks) > 20 or not all(isinstance(x, str) and len(x) <= 500 for x in risks):
        raise ValueError("Liste de risques invalide.")
    checked, seen = [], set()
    for item in files:
        if not isinstance(item, dict):
            raise ValueError("Entrée de fichier invalide.")
        path, diff, reason = item.get("path"), item.get("diff"), item.get("reason", "")
        if not _safe_path(path):
            raise ValueError(f"Chemin de fichier refusé : {path!r}.")
        if path in seen:
            raise ValueError("Un même fichier apparaît plusieurs fois.")
        seen.add(path)
        if not isinstance(diff, str) or not diff.strip() or len(diff) > 12000:
            raise ValueError(f"Diff absent ou trop volumineux pour {path}.")
        if not isinstance(reason, str) or len(reason) > 800:
            raise ValueError(f"Raison invalide pour {path}.")
        lines = diff.splitlines()
        if len(lines) < 3 or lines[0] != f"--- a/{path}" or lines[1] != f"+++ b/{path}":
            raise ValueError(f"En-têtes de diff incohérents pour {path}.")
        lowered = diff.lower()
        forbidden_markers = ("git binary patch", "diff --git ", "index ", "old mode ", "new mode ", "new file mode ", "deleted file mode ", "rename from ", "rename to ", "copy from ", "copy to ", "similarity index ", "dissimilarity index ")
        if "\x00" in diff or any(marker in lowered for marker in forbidden_markers):
            raise ValueError("Seuls les diffs texte simples sont acceptés (pas de mode, renommage ou binaire).")
        checked.append({"path": path, "diff": diff, "reason": reason})
    return {"summary": summary.strip(), "files": checked, "tests": tests, "risks": risks,
            "status": "needs_human_review", "applied": False}
