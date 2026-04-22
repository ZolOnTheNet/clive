"""Clive MCP Server — Pont Claude Code <-> Mistral Vibe"""

import json
import os
import re
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("clive")

# --- Config -----------------------------------------------------------


def _find_vibe_cmd() -> str:
    env_cmd = os.environ.get("VIBE_CMD")
    if env_cmd and Path(env_cmd).exists():
        return env_cmd
    found = shutil.which("vibe")
    if found:
        return found
    fallback = r"C:\Users\garrigues\AppData\Local\Programs\Python\Python312\Scripts\vibe.exe"
    if Path(fallback).exists():
        return fallback
    return "vibe"


VIBE_CMD = _find_vibe_cmd()
VIBE_TIMEOUT = int(os.environ.get("VIBE_TIMEOUT", "120"))
VIBE_ENV = {**os.environ, "PYTHONIOENCODING": "utf-8"}
DEFAULT_MAX_TURNS = int(os.environ.get("VIBE_MAX_TURNS", "10"))
DEFAULT_MAX_PRICE = float(os.environ.get("VIBE_MAX_PRICE", "0.50"))
MAX_RETRIES = int(os.environ.get("VIBE_MAX_RETRIES", "1"))

CLIVE_DIR = Path(__file__).parent / ".clive"
LOGS_DIR = CLIVE_DIR / "logs"
SYSTEM_PROMPT_FILE = CLIVE_DIR / "system_prompt.md"
CLAUDE_GUIDE_FILE = CLIVE_DIR / "guide_claude.md"

_recent_responses: list[str] = []


# --- Logging ----------------------------------------------------------

def _log_exchange(prompt: str, response: str, duration_s: float,
                  status: str, session_type: str,
                  workdir: str | None = None,
                  error: str | None = None):
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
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
    with open(LOGS_DIR / f"{today}.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


# --- Détection de boucle ---------------------------------------------

def _check_loop(response: str) -> bool:
    stripped = response.strip()
    if not stripped:
        return False
    duplicates = sum(1 for r in _recent_responses if r == stripped)
    if duplicates >= 2:
        return True
    _recent_responses.append(stripped)
    if len(_recent_responses) > 3:
        _recent_responses.pop(0)
    return False


def _reset_loop_history():
    _recent_responses.clear()


# --- System prompt ---------------------------------------------------

def _get_system_prompt() -> str | None:
    if SYSTEM_PROMPT_FILE.exists():
        content = SYSTEM_PROMPT_FILE.read_text(encoding="utf-8").strip()
        return content or None
    return None


def _inject_system_prompt(prompt: str, new_session: bool) -> str:
    if not new_session:
        return prompt
    system = _get_system_prompt()
    if system:
        return f"[CONSIGNES]\n{system}\n[/CONSIGNES]\n\n{prompt}"
    return prompt


# --- Extraction de code -----------------------------------------------

def _extract_code_blocks(text: str) -> list[dict]:
    pattern = r"```(\w*)\n(.*?)```"
    matches = re.findall(pattern, text, re.DOTALL)
    return [{"language": lang or "text", "code": code.strip()}
            for lang, code in matches]


# --- Core Vibe runner -------------------------------------------------

def _run_vibe_once(cmd: list[str], workdir: str | None = None) -> dict:
    start = time.monotonic()
    try:
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=VIBE_TIMEOUT,
            stdin=subprocess.DEVNULL, env=VIBE_ENV, cwd=workdir,
        )
        return {
            "stdout": result.stdout.strip(),
            "stderr": result.stderr.strip(),
            "returncode": result.returncode,
            "duration": time.monotonic() - start,
        }
    except subprocess.TimeoutExpired:
        return {"stdout": "", "stderr": "", "returncode": -1,
                "duration": time.monotonic() - start, "timeout": True}
    except FileNotFoundError:
        return {"stdout": "", "stderr": f"Commande '{VIBE_CMD}' introuvable",
                "returncode": -2, "duration": 0, "not_found": True}


def _run_vibe(prompt: str, continue_session: bool = True,
              output: str = "text",
              max_turns: int | None = None,
              max_price: float | None = None,
              workdir: str | None = None) -> dict:
    cmd = [VIBE_CMD, "-p", prompt, "--output", output]
    if continue_session:
        cmd.append("--continue")
    cmd.extend(["--max-turns", str(max_turns or DEFAULT_MAX_TURNS)])
    cmd.extend(["--max-price", str(max_price or DEFAULT_MAX_PRICE)])
    if workdir:
        cmd.extend(["--workdir", workdir])

    session_type = "continue" if continue_session else "new"

    for attempt in range(1 + MAX_RETRIES):
        raw = _run_vibe_once(cmd, workdir)

        if raw.get("not_found"):
            _log_exchange(prompt, "", 0, "error", session_type,
                          workdir, error=raw["stderr"])
            return {"status": "error", "error": raw["stderr"]}

        if raw.get("timeout"):
            if attempt < MAX_RETRIES:
                _log_exchange(prompt, "", raw["duration"],
                              f"timeout_retry_{attempt+1}", session_type,
                              workdir, error="Timeout, retry...")
                continue
            _log_exchange(prompt, "", raw["duration"], "timeout",
                          session_type, workdir,
                          error=f"Timeout {VIBE_TIMEOUT}s après {attempt+1} tentatives")
            return {"status": "error",
                    "error": f"Vibe timeout ({VIBE_TIMEOUT}s) après {attempt+1} tentatives"}

        if raw["returncode"] != 0:
            _log_exchange(prompt, raw["stdout"], raw["duration"],
                          "error", session_type, workdir, error=raw["stderr"])
            return {"status": "error",
                    "error": raw["stderr"] or f"vibe exit code {raw['returncode']}",
                    "output": raw["stdout"]}

        response = raw["stdout"]
        if _check_loop(response):
            _log_exchange(prompt, response, raw["duration"],
                          "loop_detected", session_type, workdir)
            return {"status": "warning",
                    "warning": "Boucle détectée : Vibe répète la même réponse.",
                    "output": response}

        _log_exchange(prompt, response, raw["duration"], "ok",
                      session_type, workdir)
        return {"status": "ok", "output": response}

    return {"status": "error", "error": "Échec inattendu après retries"}


def _format_result(result: dict, extract_code: bool = False) -> str:
    if result["status"] == "error":
        return f"[ERREUR VIBE] {result['error']}"
    if result["status"] == "warning":
        return f"[ATTENTION] {result['warning']}\n\n{result.get('output', '')}"
    output = result["output"]
    if not extract_code:
        return output
    blocks = _extract_code_blocks(output)
    if not blocks:
        return f"[AUCUN BLOC DE CODE]\n\n{output}"
    if len(blocks) == 1:
        b = blocks[0]
        return f"```{b['language']}\n{b['code']}\n```"
    return "\n\n".join(
        f"--- Bloc {i} ({b['language']}) ---\n{b['code']}"
        for i, b in enumerate(blocks, 1)
    )


# --- Outils MCP ------------------------------------------------------

@mcp.tool()
def ask_vibe(prompt: str, workdir: str = "",
             max_turns: int = 0, max_price: float = 0,
             extract_code: bool = False) -> str:
    """Envoie un prompt à Vibe (session continue). Si extract_code=True, retourne uniquement les blocs de code."""
    result = _run_vibe(prompt, continue_session=True,
                       workdir=workdir or None,
                       max_turns=max_turns or None,
                       max_price=max_price or None)
    return _format_result(result, extract_code)


@mcp.tool()
def ask_vibe_new(prompt: str, workdir: str = "",
                 max_turns: int = 0, max_price: float = 0,
                 extract_code: bool = False) -> str:
    """Nouvelle session Vibe (sans contexte). Injecte .clive/system_prompt.md automatiquement."""
    _reset_loop_history()
    result = _run_vibe(_inject_system_prompt(prompt, new_session=True),
                       continue_session=False,
                       workdir=workdir or None,
                       max_turns=max_turns or None,
                       max_price=max_price or None)
    return _format_result(result, extract_code)


@mcp.tool()
def vibe_status() -> str:
    """Vérifie que Vibe est fonctionnel, retourne version et état de la config."""
    try:
        result = subprocess.run(
            [VIBE_CMD, "--version"], capture_output=True, text=True,
            timeout=30, stdin=subprocess.DEVNULL, env=VIBE_ENV,
        )
        if result.returncode != 0:
            return f"[ERREUR] vibe --version: {result.stderr.strip()}"
        info = [f"Vibe OK — {result.stdout.strip()}",
                f"max-turns={DEFAULT_MAX_TURNS}",
                f"max-price=${DEFAULT_MAX_PRICE}",
                f"timeout={VIBE_TIMEOUT}s",
                "system-prompt=" + ("oui" if SYSTEM_PROMPT_FILE.exists() else "non"),
                f"logs={len(list(LOGS_DIR.glob('*.jsonl'))) if LOGS_DIR.exists() else 0}"]
        return " | ".join(info)
    except FileNotFoundError:
        return f"[ERREUR] '{VIBE_CMD}' introuvable"
    except subprocess.TimeoutExpired:
        return "[ERREUR] Vibe timeout (30s)"


@mcp.tool()
def clive_guide() -> str:
    """Retourne le guide d'utilisation de Clive : outils, workflow, bonnes pratiques pour prompter Vibe."""
    if CLAUDE_GUIDE_FILE.exists():
        return CLAUDE_GUIDE_FILE.read_text(encoding="utf-8")
    return "[ERREUR] .clive/guide_claude.md manquant"


if __name__ == "__main__":
    mcp.run(transport="stdio")
