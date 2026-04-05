"""
Clive MCP Server — Pont Claude Code <-> Mistral Vibe

Expose des outils MCP que Claude Code peut appeler pour déléguer
des tâches de génération de code à Vibe (Mistral).
"""

import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("clive")

# --- Config -----------------------------------------------------------


def _find_vibe_cmd() -> str:
    """Trouve le binaire vibe : env var > PATH > fallback hardcodé."""
    # 1. Variable d'environnement explicite
    env_cmd = os.environ.get("VIBE_CMD")
    if env_cmd and Path(env_cmd).exists():
        return env_cmd

    # 2. Détection dans le PATH
    found = shutil.which("vibe")
    if found:
        return found

    # 3. Fallback hardcodé (Windows dev machine)
    fallback = r"C:\Users\garrigues\AppData\Local\Programs\Python\Python312\Scripts\vibe.exe"
    if Path(fallback).exists():
        return fallback

    # 4. Dernier recours — espérer que "vibe" est accessible
    return "vibe"


VIBE_CMD = _find_vibe_cmd()
VIBE_TIMEOUT = int(os.environ.get("VIBE_TIMEOUT", "120"))
VIBE_ENV = {**os.environ, "PYTHONIOENCODING": "utf-8"}

# Garde-fous par défaut
DEFAULT_MAX_TURNS = int(os.environ.get("VIBE_MAX_TURNS", "10"))
DEFAULT_MAX_PRICE = float(os.environ.get("VIBE_MAX_PRICE", "0.50"))

# Répertoire .clive pour logs et config
CLIVE_DIR = Path(__file__).parent / ".clive"
LOGS_DIR = CLIVE_DIR / "logs"
SYSTEM_PROMPT_FILE = CLIVE_DIR / "system_prompt.md"
CLAUDE_GUIDE_FILE = CLIVE_DIR / "guide_claude.md"

# Détection de boucle : seuil de similarité
LOOP_HISTORY_SIZE = 3  # nombre de réponses récentes à comparer

# État en mémoire pour détection de boucle
_recent_responses: list[str] = []


# --- Logging ----------------------------------------------------------

def _log_exchange(prompt: str, response: str, duration_s: float,
                  status: str, session_type: str,
                  workdir: str | None = None,
                  error: str | None = None):
    """Enregistre un échange dans .clive/logs/YYYY-MM-DD.jsonl"""
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    log_file = LOGS_DIR / f"{today}.jsonl"

    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "session_type": session_type,
        "prompt": prompt,
        "prompt_length": len(prompt),
        "response_length": len(response),
        "response_preview": response[:500] if response else "",
        "duration_s": round(duration_s, 2),
        "status": status,
        "workdir": workdir,
    }
    if error:
        entry["error"] = error

    with open(log_file, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


# --- Détection de boucle ---------------------------------------------

def _check_loop(response: str) -> bool:
    """Détecte si Vibe boucle (réponses quasi-identiques).
    Retourne True si boucle détectée."""
    stripped = response.strip()
    if not stripped:
        return False

    # Comparer avec les réponses récentes
    duplicates = sum(1 for r in _recent_responses if r == stripped)
    if duplicates >= 2:
        return True

    # Maintenir l'historique
    _recent_responses.append(stripped)
    if len(_recent_responses) > LOOP_HISTORY_SIZE:
        _recent_responses.pop(0)

    return False


def _reset_loop_history():
    """Reset l'historique de boucle (nouvelle session)."""
    _recent_responses.clear()


# --- System prompt injection ------------------------------------------

def _get_system_prompt() -> str | None:
    """Charge le system prompt depuis .clive/system_prompt.md"""
    if SYSTEM_PROMPT_FILE.exists():
        content = SYSTEM_PROMPT_FILE.read_text(encoding="utf-8").strip()
        if content:
            return content
    return None


def _inject_system_prompt(prompt: str, new_session: bool) -> str:
    """Injecte le system prompt au début si nouvelle session."""
    if not new_session:
        return prompt
    system = _get_system_prompt()
    if system:
        return f"[CONSIGNES]\n{system}\n[/CONSIGNES]\n\n{prompt}"
    return prompt


# --- Extraction de code -----------------------------------------------

def _extract_code_blocks(text: str) -> list[dict]:
    """Extrait les blocs de code ``` ... ``` d'une réponse.
    Retourne une liste de {language, code}."""
    pattern = r"```(\w*)\n(.*?)```"
    matches = re.findall(pattern, text, re.DOTALL)
    blocks = []
    for lang, code in matches:
        blocks.append({
            "language": lang or "text",
            "code": code.strip(),
        })
    return blocks


# --- Core Vibe runner -------------------------------------------------

MAX_RETRIES = int(os.environ.get("VIBE_MAX_RETRIES", "1"))


def _run_vibe_once(cmd: list[str], workdir: str | None = None) -> dict:
    """Exécute une commande vibe et retourne le résultat brut."""
    start = time.monotonic()
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=VIBE_TIMEOUT,
            stdin=subprocess.DEVNULL,
            env=VIBE_ENV,
            cwd=workdir,
        )
        duration = time.monotonic() - start
        return {
            "stdout": result.stdout.strip(),
            "stderr": result.stderr.strip(),
            "returncode": result.returncode,
            "duration": duration,
        }
    except subprocess.TimeoutExpired:
        return {
            "stdout": "", "stderr": "", "returncode": -1,
            "duration": time.monotonic() - start,
            "timeout": True,
        }
    except FileNotFoundError:
        return {
            "stdout": "", "stderr": f"Commande '{VIBE_CMD}' introuvable",
            "returncode": -2, "duration": 0,
            "not_found": True,
        }


def _run_vibe(prompt: str, continue_session: bool = True,
              output: str = "text",
              max_turns: int | None = None,
              max_price: float | None = None,
              workdir: str | None = None) -> dict:
    """Lance vibe -p en subprocess avec retry sur timeout."""
    cmd = [VIBE_CMD, "-p", prompt, "--output", output]

    if continue_session:
        cmd.append("--continue")

    # Garde-fous : toujours appliquer des limites
    turns = max_turns if max_turns is not None else DEFAULT_MAX_TURNS
    price = max_price if max_price is not None else DEFAULT_MAX_PRICE
    cmd.extend(["--max-turns", str(turns)])
    cmd.extend(["--max-price", str(price)])

    if workdir:
        cmd.extend(["--workdir", workdir])

    session_type = "continue" if continue_session else "new"
    last_result = None

    for attempt in range(1 + MAX_RETRIES):
        raw = _run_vibe_once(cmd, workdir)
        last_result = raw

        # FileNotFoundError — pas de retry
        if raw.get("not_found"):
            _log_exchange(prompt, "", 0, "error", session_type,
                          workdir, error=raw["stderr"])
            return {"status": "error", "error": raw["stderr"]}

        # Timeout — retry si on a encore des tentatives
        if raw.get("timeout"):
            if attempt < MAX_RETRIES:
                _log_exchange(prompt, "", raw["duration"],
                              f"timeout_retry_{attempt + 1}", session_type,
                              workdir, error=f"Timeout {VIBE_TIMEOUT}s, retry...")
                continue
            _log_exchange(prompt, "", raw["duration"], "timeout", session_type,
                          workdir, error=f"Timeout {VIBE_TIMEOUT}s après {attempt + 1} tentatives")
            return {"status": "error",
                    "error": f"Vibe timeout ({VIBE_TIMEOUT}s) après {attempt + 1} tentatives"}

        # Erreur retour Vibe
        if raw["returncode"] != 0:
            _log_exchange(prompt, raw["stdout"], raw["duration"], "error",
                          session_type, workdir, error=raw["stderr"])
            return {
                "status": "error",
                "error": raw["stderr"] or f"vibe exit code {raw['returncode']}",
                "output": raw["stdout"],
            }

        # Succès — vérifier boucle
        response = raw["stdout"]
        if _check_loop(response):
            _log_exchange(prompt, response, raw["duration"], "loop_detected",
                          session_type, workdir)
            return {
                "status": "warning",
                "warning": "Boucle détectée : Vibe répète la même réponse. Session interrompue.",
                "output": response,
            }

        _log_exchange(prompt, response, raw["duration"], "ok",
                      session_type, workdir)
        return {"status": "ok", "output": response}

    # Ne devrait pas arriver, mais sécurité
    return {"status": "error", "error": "Échec inattendu après retries"}


# --- Outils MCP ------------------------------------------------------

@mcp.tool()
def ask_vibe(prompt: str, workdir: str = "",
             max_turns: int = 0, max_price: float = 0) -> str:
    """Envoie un prompt à Vibe (Mistral) et retourne sa réponse.
    Conserve le contexte de la conversation entre les appels.

    Args:
        prompt: Le prompt à envoyer à Vibe
        workdir: Répertoire de travail pour Vibe (optionnel)
        max_turns: Nombre max de tours (0 = défaut 10)
        max_price: Prix max en dollars (0 = défaut 0.50)
    """
    result = _run_vibe(
        prompt, continue_session=True,
        workdir=workdir or None,
        max_turns=max_turns if max_turns > 0 else None,
        max_price=max_price if max_price > 0 else None,
    )
    if result["status"] == "error":
        return f"[ERREUR VIBE] {result['error']}"
    if result["status"] == "warning":
        return f"[ATTENTION] {result['warning']}\n\nDernière réponse:\n{result['output']}"
    return result["output"]


@mcp.tool()
def ask_vibe_new(prompt: str, workdir: str = "",
                 max_turns: int = 0, max_price: float = 0) -> str:
    """Envoie un prompt à Vibe dans une NOUVELLE session (sans contexte).
    Injecte automatiquement les consignes depuis .clive/system_prompt.md.

    Args:
        prompt: Le prompt à envoyer à Vibe
        workdir: Répertoire de travail pour Vibe (optionnel)
        max_turns: Nombre max de tours (0 = défaut 10)
        max_price: Prix max en dollars (0 = défaut 0.50)
    """
    _reset_loop_history()
    enriched_prompt = _inject_system_prompt(prompt, new_session=True)
    result = _run_vibe(
        enriched_prompt, continue_session=False,
        workdir=workdir or None,
        max_turns=max_turns if max_turns > 0 else None,
        max_price=max_price if max_price > 0 else None,
    )
    if result["status"] == "error":
        return f"[ERREUR VIBE] {result['error']}"
    if result["status"] == "warning":
        return f"[ATTENTION] {result['warning']}\n\nDernière réponse:\n{result['output']}"
    return result["output"]


@mcp.tool()
def ask_vibe_code(prompt: str, workdir: str = "",
                  max_turns: int = 0, max_price: float = 0) -> str:
    """Envoie un prompt à Vibe et extrait uniquement les blocs de code.
    Retourne le code brut, prêt à être appliqué par Claude Code.

    Args:
        prompt: Le prompt à envoyer à Vibe (demander du code)
        workdir: Répertoire de travail pour Vibe (optionnel)
        max_turns: Nombre max de tours (0 = défaut 10)
        max_price: Prix max en dollars (0 = défaut 0.50)
    """
    result = _run_vibe(
        prompt, continue_session=True,
        workdir=workdir or None,
        max_turns=max_turns if max_turns > 0 else None,
        max_price=max_price if max_price > 0 else None,
    )
    if result["status"] == "error":
        return f"[ERREUR VIBE] {result['error']}"
    if result["status"] == "warning":
        return f"[ATTENTION] {result['warning']}"

    blocks = _extract_code_blocks(result["output"])
    if not blocks:
        return f"[AUCUN BLOC DE CODE TROUVÉ]\n\nRéponse brute:\n{result['output']}"

    # Si un seul bloc, retourner directement le code
    if len(blocks) == 1:
        b = blocks[0]
        return f"```{b['language']}\n{b['code']}\n```"

    # Plusieurs blocs : retourner tous
    parts = []
    for i, b in enumerate(blocks, 1):
        parts.append(f"--- Bloc {i} ({b['language']}) ---\n{b['code']}")
    return "\n\n".join(parts)


@mcp.tool()
def ask_vibe_json(prompt: str, workdir: str = "",
                  max_turns: int = 0, max_price: float = 0) -> str:
    """Envoie un prompt à Vibe et retourne la conversation complète en JSON.
    Inclut le system prompt de Vibe, tous les messages, et les tool_calls.
    Utile pour l'audit et l'analyse du comportement de Vibe.

    Args:
        prompt: Le prompt à envoyer à Vibe
        workdir: Répertoire de travail pour Vibe (optionnel)
        max_turns: Nombre max de tours (0 = défaut 10)
        max_price: Prix max en dollars (0 = défaut 0.50)
    """
    result = _run_vibe(
        prompt, continue_session=True,
        output="json",
        workdir=workdir or None,
        max_turns=max_turns if max_turns > 0 else None,
        max_price=max_price if max_price > 0 else None,
    )
    if result["status"] == "error":
        return f"[ERREUR VIBE] {result['error']}"
    if result["status"] == "warning":
        return f"[ATTENTION] {result['warning']}"

    # Parser le JSON pour extraire la dernière réponse assistant
    try:
        messages = json.loads(result["output"])
        # Trouver le dernier message assistant
        assistant_msgs = [m for m in messages
                          if m.get("role") == "assistant" and m.get("content")]
        summary = {
            "total_messages": len(messages),
            "assistant_responses": len(assistant_msgs),
            "last_response": assistant_msgs[-1]["content"] if assistant_msgs else None,
            "full_conversation": messages,
        }
        return json.dumps(summary, ensure_ascii=False, indent=2)
    except (json.JSONDecodeError, KeyError):
        # Si pas du JSON valide, retourner brut
        return result["output"]


@mcp.tool()
def vibe_status() -> str:
    """Vérifie que Vibe est fonctionnel et retourne sa version."""
    try:
        result = subprocess.run(
            [VIBE_CMD, "--version"],
            capture_output=True,
            text=True,
            timeout=30,
            stdin=subprocess.DEVNULL,
            env=VIBE_ENV,
        )
        version = result.stdout.strip()
        stderr = result.stderr.strip()
        if result.returncode != 0:
            return f"[ERREUR] vibe --version exit {result.returncode}: {stderr}"

        # Infos supplémentaires
        info = [f"Vibe OK — {version}"]
        info.append(f"Max turns: {DEFAULT_MAX_TURNS}")
        info.append(f"Max price: ${DEFAULT_MAX_PRICE}")
        info.append(f"Timeout: {VIBE_TIMEOUT}s")
        if SYSTEM_PROMPT_FILE.exists():
            info.append("System prompt: chargé")
        else:
            info.append("System prompt: absent")
        log_files = list(LOGS_DIR.glob("*.jsonl")) if LOGS_DIR.exists() else []
        info.append(f"Fichiers log: {len(log_files)}")
        return " | ".join(info)

    except FileNotFoundError:
        return f"[ERREUR] Commande '{VIBE_CMD}' introuvable"
    except subprocess.TimeoutExpired:
        return "[ERREUR] Vibe ne répond pas (timeout 30s)"


@mcp.tool()
def clive_guide() -> str:
    """Retourne le guide d'utilisation de Clive pour Claude Code.
    Appelle cet outil au début d'une session pour savoir comment
    travailler avec Vibe efficacement.
    Contient : outils disponibles, comment écrire un prompt pour Vibe,
    workflow type, erreurs fréquentes, garde-fous actifs.
    """
    if CLAUDE_GUIDE_FILE.exists():
        return CLAUDE_GUIDE_FILE.read_text(encoding="utf-8")
    return "[ERREUR] Guide non trouvé : .clive/guide_claude.md manquant"


if __name__ == "__main__":
    mcp.run(transport="stdio")
