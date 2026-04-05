#!/usr/bin/env python3
"""
vibe_bridge.py — Pont Claude Code → Mistral Vibe CLI
=====================================================

Permet à Claude Code de déléguer des tâches d'édition de code à Vibe CLI
tout en gardant le contrôle sur la vérification et le rollback.

Usage depuis Claude Code (via bash) :
    # Mode Vibe CLI (--prompt non-interactif)
    python3 vibe_bridge.py task "Ajoute une relation hasMany vers Project dans User.php"

    # Mode API directe Mistral (sans Vibe CLI, juste génération de code)
    python3 vibe_bridge.py generate "Écris une migration Laravel pour la table projects"

    # Vérification post-édition (cherche les marqueurs de corruption)
    python3 vibe_bridge.py verify

    # Rollback si corruption détectée
    python3 vibe_bridge.py rollback

    # Mode interactif : lance Vibe dans un pty, envoie une commande, capture la sortie
    python3 vibe_bridge.py interactive "Refactore le controller UserController"

Prérequis :
    - vibe CLI installé (uv tool install mistral-vibe)
    - MISTRAL_API_KEY dans l'environnement ou ~/.vibe/.env
    - Git initialisé dans le projet courant
"""

import subprocess
import sys
import os
import json
import re
import time
import select
import signal
from pathlib import Path
from datetime import datetime
from typing import Optional

# ─── Configuration ───────────────────────────────────────────────────────────

VIBE_CMD = os.environ.get("VIBE_CMD", "vibe")
MISTRAL_API_KEY = os.environ.get("MISTRAL_API_KEY", "")
MISTRAL_MODEL = os.environ.get("MISTRAL_MODEL", "devstral-small-2501")
MISTRAL_API_URL = "https://api.mistral.ai/v1/chat/completions"

# Marqueurs de corruption à détecter
CORRUPTION_PATTERNS = [
    r"<{4,}",          # <<<<<<< (marqueurs de conflit git)
    r"={4,}",          # ======= (séparateurs de conflit)
    r">{4,}",          # >>>>>>> (fin de conflit)
    r"SEARCH",         # Marqueurs search/replace qui ont fui
    r"REPLACE",
]

# Extensions de fichiers à surveiller
WATCH_EXTENSIONS = {
    ".php", ".blade.php", ".js", ".ts", ".vue", ".jsx", ".tsx",
    ".py", ".rb", ".go", ".rs", ".java", ".cs", ".css", ".scss",
    ".json", ".yaml", ".yml", ".xml", ".html", ".md",
}

LOG_FILE = Path(".vibe-bridge.log")


# ─── Utilitaires ─────────────────────────────────────────────────────────────

def log(msg: str, level: str = "INFO"):
    """Log un message dans le fichier de log et sur stderr."""
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] [{level}] {msg}"
    print(line, file=sys.stderr)
    with open(LOG_FILE, "a") as f:
        f.write(line + "\n")


def run_cmd(cmd: list[str], timeout: int = 300) -> tuple[int, str, str]:
    """Exécute une commande et retourne (returncode, stdout, stderr)."""
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=os.getcwd(),
        )
        return result.returncode, result.stdout, result.stderr
    except subprocess.TimeoutExpired:
        return -1, "", f"Timeout après {timeout}s"
    except FileNotFoundError:
        return -2, "", f"Commande non trouvée : {cmd[0]}"


def git_snapshot() -> Optional[str]:
    """Crée un snapshot git avant modification. Retourne le hash du stash."""
    # D'abord, on stage tout pour capturer l'état actuel
    run_cmd(["git", "add", "-A"])
    rc, stdout, stderr = run_cmd(
        ["git", "stash", "push", "-m", f"vibe-bridge-snapshot-{int(time.time())}"]
    )
    if rc == 0 and "No local changes" not in stdout:
        # Récupérer le hash du stash
        rc2, hash_out, _ = run_cmd(["git", "stash", "list", "--format=%H", "-1"])
        # Restaurer immédiatement le working directory
        run_cmd(["git", "stash", "pop", "--index"])
        return hash_out.strip() if rc2 == 0 else "stash@{0}"
    return None


def git_get_head() -> str:
    """Retourne le hash HEAD actuel."""
    rc, stdout, _ = run_cmd(["git", "rev-parse", "HEAD"])
    return stdout.strip() if rc == 0 else ""


def git_diff_stat() -> str:
    """Retourne le git diff --stat des modifications en cours."""
    rc, stdout, _ = run_cmd(["git", "diff", "--stat"])
    return stdout.strip() if rc == 0 else "(pas de diff disponible)"


def git_diff_files() -> list[str]:
    """Retourne la liste des fichiers modifiés."""
    rc, stdout, _ = run_cmd(["git", "diff", "--name-only"])
    if rc == 0:
        return [f for f in stdout.strip().split("\n") if f]
    return []


# ─── Vérification de corruption ─────────────────────────────────────────────

def verify_files(files: Optional[list[str]] = None) -> dict:
    """
    Vérifie les fichiers pour détecter des marqueurs de corruption.
    Retourne un dict avec les fichiers corrompus et les détails.
    """
    if files is None:
        # Scanner tous les fichiers trackés par git
        rc, stdout, _ = run_cmd(["git", "ls-files"])
        files = [f for f in stdout.strip().split("\n") if f] if rc == 0 else []

    corrupted = {}

    for filepath in files:
        path = Path(filepath)
        if not path.exists() or path.suffix not in WATCH_EXTENSIONS:
            continue

        try:
            content = path.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue

        issues = []
        for i, line in enumerate(content.split("\n"), 1):
            for pattern in CORRUPTION_PATTERNS:
                if re.search(pattern, line):
                    # Filtrer les faux positifs courants
                    stripped = line.strip()
                    # Ignorer les commentaires et strings qui contiennent ces motifs
                    if stripped.startswith("//") or stripped.startswith("#"):
                        continue
                    if stripped.startswith("*") or stripped.startswith("/*"):
                        continue
                    # Ignorer les opérateurs PHP/JS légitimes (===, !==)
                    if re.match(r".*[!=<>]=={1,2}.*", line) and "====" not in line:
                        continue
                    # Ignorer les séparateurs markdown légitimes (---, ***)
                    if re.match(r"^[\-\*=]{3,}$", stripped):
                        if path.suffix in {".md", ".txt", ".rst"}:
                            continue

                    issues.append({
                        "line": i,
                        "pattern": pattern,
                        "content": line.rstrip()[:120],
                    })

        if issues:
            corrupted[filepath] = issues

    return corrupted


# ─── Mode TASK : délègue à Vibe CLI ─────────────────────────────────────────

def cmd_task(instruction: str, auto_approve: bool = True):
    """
    Envoie une tâche à Vibe CLI en mode non-interactif.
    Claude Code peut appeler ça et vérifier le résultat.
    """
    log(f"TASK: {instruction}")

    # Snapshot avant
    head_before = git_get_head()
    log(f"HEAD avant : {head_before[:8]}")

    # Construire la commande Vibe
    cmd = [VIBE_CMD, "--prompt", instruction]
    if auto_approve:
        cmd.append("--auto-approve")

    log(f"Exécution : {' '.join(cmd)}")
    rc, stdout, stderr = run_cmd(cmd, timeout=120)

    # Résultat
    result = {
        "status": "success" if rc == 0 else "error",
        "return_code": rc,
        "stdout_tail": stdout[-2000:] if stdout else "",
        "stderr_tail": stderr[-500:] if stderr else "",
        "files_modified": git_diff_files(),
        "diff_stat": git_diff_stat(),
    }

    # Vérification post-édition
    corrupted = verify_files(result["files_modified"])
    if corrupted:
        result["status"] = "corruption_detected"
        result["corrupted_files"] = corrupted
        log(f"CORRUPTION DÉTECTÉE dans {list(corrupted.keys())}", "ERROR")

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return result


# ─── Mode GENERATE : API Mistral directe ────────────────────────────────────

def cmd_generate(prompt: str, system_prompt: Optional[str] = None):
    """
    Appelle l'API Mistral directement pour générer du code.
    Ne touche PAS aux fichiers — retourne le code brut.
    Claude Code décide ensuite quoi en faire.
    """
    log(f"GENERATE: {prompt[:100]}...")

    if not MISTRAL_API_KEY:
        # Tenter de lire depuis ~/.vibe/.env
        env_file = Path.home() / ".vibe" / ".env"
        if env_file.exists():
            for line in env_file.read_text().split("\n"):
                if line.startswith("MISTRAL_API_KEY"):
                    key = line.split("=", 1)[1].strip().strip("'\"")
                    os.environ["MISTRAL_API_KEY"] = key
                    break

    api_key = os.environ.get("MISTRAL_API_KEY", "")
    if not api_key:
        print(json.dumps({"status": "error", "message": "MISTRAL_API_KEY non trouvée"}))
        return

    default_system = (
        "Tu es un assistant de développement Laravel/PHP expert. "
        "Réponds uniquement avec le code demandé, sans explication. "
        "Utilise les bonnes pratiques Laravel. "
        "Ne génère JAMAIS de marqueurs <<<<<<, ======, >>>>>> dans ta réponse."
    )

    payload = {
        "model": MISTRAL_MODEL,
        "temperature": 0.2,
        "messages": [
            {"role": "system", "content": system_prompt or default_system},
            {"role": "user", "content": prompt},
        ],
    }

    cmd = [
        "curl", "-s",
        MISTRAL_API_URL,
        "-H", f"Authorization: Bearer {api_key}",
        "-H", "Content-Type: application/json",
        "-d", json.dumps(payload),
    ]

    rc, stdout, stderr = run_cmd(cmd, timeout=60)

    if rc != 0:
        print(json.dumps({"status": "error", "message": stderr}))
        return

    try:
        data = json.loads(stdout)
        content = data["choices"][0]["message"]["content"]
        result = {
            "status": "success",
            "code": content,
            "model": MISTRAL_MODEL,
            "usage": data.get("usage", {}),
        }
    except (json.JSONDecodeError, KeyError, IndexError) as e:
        result = {
            "status": "error",
            "message": f"Erreur parsing réponse: {e}",
            "raw": stdout[:1000],
        }

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return result


# ─── Mode INTERACTIVE : Vibe dans un pseudo-terminal ────────────────────────

def cmd_interactive(instruction: str, timeout: int = 90):
    """
    Lance Vibe dans un pty, envoie l'instruction, capture la sortie.
    Plus robuste que --prompt pour les tâches complexes.
    """
    log(f"INTERACTIVE: {instruction}")

    try:
        import pty
    except ImportError:
        print(json.dumps({
            "status": "error",
            "message": "Module pty non disponible (Linux/macOS uniquement)"
        }))
        return

    head_before = git_get_head()

    # Créer un pseudo-terminal
    master_fd, slave_fd = pty.openpty()

    proc = subprocess.Popen(
        [VIBE_CMD, "--auto-approve"],
        stdin=slave_fd,
        stdout=slave_fd,
        stderr=slave_fd,
        close_fds=True,
        cwd=os.getcwd(),
    )
    os.close(slave_fd)

    output_lines = []
    start_time = time.time()

    # Attendre que Vibe soit prêt (prompt initial)
    time.sleep(3)

    # Envoyer l'instruction
    os.write(master_fd, (instruction + "\n").encode())

    # Capturer la sortie
    try:
        while time.time() - start_time < timeout:
            ready, _, _ = select.select([master_fd], [], [], 2.0)
            if ready:
                try:
                    data = os.read(master_fd, 4096)
                    if not data:
                        break
                    text = data.decode("utf-8", errors="replace")
                    output_lines.append(text)
                except OSError:
                    break
            else:
                # Pas de données depuis 2s — vérifier si Vibe a fini
                if proc.poll() is not None:
                    break
                # Si on a déjà de la sortie et pas de nouvelles données
                if output_lines and time.time() - start_time > 15:
                    break
    finally:
        # Envoyer /exit à Vibe
        try:
            os.write(master_fd, b"/exit\n")
            time.sleep(1)
        except OSError:
            pass

        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        os.close(master_fd)

    full_output = "".join(output_lines)

    # Vérification post-édition
    modified = git_diff_files()
    corrupted = verify_files(modified)

    result = {
        "status": "corruption_detected" if corrupted else "success",
        "output_tail": full_output[-3000:],
        "files_modified": modified,
        "diff_stat": git_diff_stat(),
    }
    if corrupted:
        result["corrupted_files"] = corrupted

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return result


# ─── Mode VERIFY : vérification seule ───────────────────────────────────────

def cmd_verify(files: Optional[list[str]] = None):
    """Vérifie les fichiers pour corruption. Utilisable standalone."""
    if files:
        target = files
    else:
        target = None  # = tous les fichiers git

    corrupted = verify_files(target)

    result = {
        "status": "clean" if not corrupted else "corruption_detected",
        "files_checked": len(files) if files else "all",
        "corrupted": corrupted,
    }

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return result


# ─── Mode ROLLBACK : annule les modifications ───────────────────────────────

def cmd_rollback():
    """Annule toutes les modifications non-committées."""
    rc, stdout, stderr = run_cmd(["git", "checkout", "--", "."])
    # Aussi nettoyer les fichiers non-trackés créés par Vibe
    rc2, stdout2, _ = run_cmd(["git", "clean", "-fd", "--dry-run"])

    result = {
        "status": "success" if rc == 0 else "error",
        "message": "Modifications annulées" if rc == 0 else stderr,
        "untracked_preview": stdout2,
    }

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return result


# ─── Mode STATUS : état courant pour Claude Code ────────────────────────────

def cmd_status():
    """Retourne l'état courant du repo pour que Claude Code ait le contexte."""
    rc, branch, _ = run_cmd(["git", "branch", "--show-current"])
    rc2, status, _ = run_cmd(["git", "status", "--porcelain"])

    result = {
        "branch": branch.strip() if rc == 0 else "unknown",
        "modified_files": git_diff_files(),
        "diff_stat": git_diff_stat(),
        "git_status": status.strip() if rc2 == 0 else "",
        "corruption_check": "clean" if not verify_files() else "issues_found",
    }

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return result


# ─── Point d'entrée ─────────────────────────────────────────────────────────

COMMANDS = {
    "task": "Délègue une tâche à Vibe CLI (--prompt)",
    "generate": "Génère du code via API Mistral (sans toucher aux fichiers)",
    "interactive": "Lance Vibe en mode interactif dans un pty",
    "verify": "Vérifie les fichiers pour corruption",
    "rollback": "Annule les modifications non-committées",
    "status": "État courant du repo",
}


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print("Usage: vibe_bridge.py <commande> [arguments]")
        print("\nCommandes :")
        for cmd, desc in COMMANDS.items():
            print(f"  {cmd:15s} {desc}")
        print("\nExemples (depuis Claude Code) :")
        print('  python3 vibe_bridge.py task "Ajoute la validation email dans UserRequest"')
        print('  python3 vibe_bridge.py generate "Écris un middleware RateLimit pour Laravel"')
        print("  python3 vibe_bridge.py verify")
        print("  python3 vibe_bridge.py rollback")
        sys.exit(0)

    command = sys.argv[1]

    if command == "task":
        if len(sys.argv) < 3:
            print("Usage: vibe_bridge.py task <instruction>", file=sys.stderr)
            sys.exit(1)
        cmd_task(" ".join(sys.argv[2:]))

    elif command == "generate":
        if len(sys.argv) < 3:
            print("Usage: vibe_bridge.py generate <prompt>", file=sys.stderr)
            sys.exit(1)
        cmd_generate(" ".join(sys.argv[2:]))

    elif command == "interactive":
        if len(sys.argv) < 3:
            print("Usage: vibe_bridge.py interactive <instruction>", file=sys.stderr)
            sys.exit(1)
        cmd_interactive(" ".join(sys.argv[2:]))

    elif command == "verify":
        files = sys.argv[2:] if len(sys.argv) > 2 else None
        cmd_verify(files)

    elif command == "rollback":
        cmd_rollback()

    elif command == "status":
        cmd_status()

    else:
        print(f"Commande inconnue : {command}", file=sys.stderr)
        print(f"Commandes disponibles : {', '.join(COMMANDS.keys())}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
