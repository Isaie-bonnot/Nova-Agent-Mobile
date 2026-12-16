"""Read-only context loader for the two explicitly configured project repositories.

Only fixed repository URLs are accepted. Git is invoked with argument arrays,
never through a shell. The loader reads selected text files from HEAD and never
edits a repo. Potentially sensitive paths are excluded before content is read.
"""
import os
import subprocess
from pathlib import Path

REPOSITORIES = {
    "NOVA": "https://github.com/Isaie-bonnot/NOVA.git",
    "NOVAOS": "https://github.com/Isaie-bonnot/NovaOS.git",
}
TEXT_SUFFIXES = {
    ".md", ".txt", ".py", ".c", ".h", ".cpp", ".hpp", ".rs", ".toml",
    ".yaml", ".yml", ".nova", ".asm", ".s", ".sh", ".bat", ".ps1",
}
SENSITIVE_NAMES = {
    ".env", "credentials", "secrets", "secret", "token", "tokens",
    "id_rsa", "id_ed25519", "known_hosts", "authorized_keys",
    "keystore", "truststore", "config", "settings",
}
SAFE_EXTENSIONLESS_NAMES = {"makefile"}
SENSITIVE_PARTS = {
    ".git", ".ssh", ".aws", ".azure", ".config", "secrets", "credentials",
    "certificates", "private",
}
MAX_FILES = 18
MAX_FILE_CHARS = 3500
MAX_CONTEXT_CHARS = 18000


def _is_safe_text_path(path: str) -> bool:
    """Reject hidden, credential-like and configuration paths conservatively."""
    candidate = Path(path)
    parts = [part.lower() for part in candidate.parts]
    name = candidate.name.lower()
    stem = candidate.stem.lower()
    if any(part in SENSITIVE_PARTS or part.startswith(".env") for part in parts):
        return False
    if name in SENSITIVE_NAMES or stem in SENSITIVE_NAMES:
        return False
    if any(marker in name for marker in ("secret", "credential", "password", "token", "private")):
        return False
    if candidate.suffix.lower() in {".pem", ".key", ".p12", ".pfx", ".jks", ".keystore", ".crt"}:
        return False
    return name in SAFE_EXTENSIONLESS_NAMES or candidate.suffix.lower() in TEXT_SUFFIXES


def _git(repo: Path, *args: str) -> str:
    completed = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True, capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=45,
    )
    return completed.stdout


def _clone_or_validate(agent: str, root: Path) -> Path:
    if agent not in REPOSITORIES:
        raise ValueError("Agent inconnu : dépôt non autorisé.")
    root.mkdir(parents=True, exist_ok=True)
    target = root / agent.lower()
    if not (target / ".git").is_dir():
        if target.exists() and any(target.iterdir()):
            raise RuntimeError(f"Le dossier {target} existe mais n'est pas un dépôt Git.")
        subprocess.run(
            ["git", "clone", "--depth", "1", REPOSITORIES[agent], str(target)],
            check=True, capture_output=True, text=True, timeout=180,
        )
    remote = _git(target, "remote", "get-url", "origin").strip()
    expected = REPOSITORIES[agent]
    if remote.rstrip("/").removesuffix(".git").lower() != expected.rstrip("/").removesuffix(".git").lower():
        raise RuntimeError("URL distante inattendue : accès au dépôt refusé.")
    return target


def load_repository_context(agent: str, workspace: str | None = None) -> str:
    root = Path(workspace or os.getenv(
        "NOVA_AGENT_WORKSPACE", str(Path.home() / ".nova-agent" / "workspaces")
    )).expanduser().resolve()
    repo = _clone_or_validate(agent, root)
    revision = _git(repo, "rev-parse", "--short", "HEAD").strip()
    paths = _git(repo, "ls-tree", "-r", "--name-only", "HEAD").splitlines()

    def priority(path: str) -> tuple[int, str]:
        name = Path(path).name.lower()
        if not _is_safe_text_path(path):
            return (9, path)
        if name in {"readme.md", "architecture.md", "roadmap.md", "contributing.md", "makefile"}:
            return (0, path)
        if path.lower().startswith(("docs/", "doc/")):
            return (1, path)
        return (2, path)

    selected = [p for p in sorted(paths, key=priority) if priority(p)[0] < 9][:MAX_FILES]
    chunks = [f"Dépôt {agent}, révision {revision}. Lecture seule depuis HEAD."]
    total = len(chunks[0])
    for path in selected:
        try:
            content = _git(repo, "show", f"HEAD:{path}")[:MAX_FILE_CHARS]
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            continue
        if "\x00" in content:
            continue
        block = f"\n--- FICHIER: {path} ---\n{content}"
        if total + len(block) > MAX_CONTEXT_CHARS:
            break
        chunks.append(block)
        total += len(block)
    if len(chunks) == 1:
        chunks.append("Aucun fichier texte pertinent trouvé dans le dépôt.")
    return "\n".join(chunks)
