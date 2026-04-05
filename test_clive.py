"""Tests unitaires pour clive_mcp_server.py"""

import json
from pathlib import Path

import pytest

import clive_mcp_server as clive


# --- _extract_code_blocks ---

def test_extract_single_block():
    text = "Voici le code:\n```python\ndef hello():\n    return 'world'\n```\nFin."
    result = clive._extract_code_blocks(text)
    assert len(result) == 1
    assert result[0]["language"] == "python"
    assert result[0]["code"] == "def hello():\n    return 'world'"


def test_extract_multiple_blocks():
    text = """```python
print("a")
```
texte
```javascript
console.log("b");
```"""
    result = clive._extract_code_blocks(text)
    assert len(result) == 2
    assert result[0]["language"] == "python"
    assert result[1]["language"] == "javascript"


def test_extract_no_language():
    text = "```\nplain code\n```"
    result = clive._extract_code_blocks(text)
    assert len(result) == 1
    assert result[0]["language"] == "text"


def test_extract_no_blocks():
    result = clive._extract_code_blocks("Pas de code ici.")
    assert result == []


# --- _check_loop / _reset_loop_history ---

def test_loop_not_detected_on_different_responses():
    clive._reset_loop_history()
    assert clive._check_loop("a") is False
    assert clive._check_loop("b") is False
    assert clive._check_loop("c") is False


def test_loop_detected_on_repeated_responses():
    clive._reset_loop_history()
    assert clive._check_loop("same") is False
    assert clive._check_loop("same") is False
    # 3ème fois : 2 duplicates dans l'historique → boucle
    assert clive._check_loop("same") is True


def test_reset_clears_history():
    clive._reset_loop_history()
    clive._check_loop("x")
    clive._check_loop("x")
    clive._reset_loop_history()
    # Après reset, on repart à zéro
    assert clive._check_loop("x") is False


def test_loop_ignores_empty():
    clive._reset_loop_history()
    assert clive._check_loop("") is False
    assert clive._check_loop("") is False
    assert clive._check_loop("") is False


# --- _log_exchange ---

def test_log_creates_jsonl_file(tmp_path, monkeypatch):
    logs_dir = tmp_path / "logs"
    monkeypatch.setattr(clive, "LOGS_DIR", logs_dir)

    clive._log_exchange(
        prompt="test prompt",
        response="test response",
        duration_s=1.5,
        status="ok",
        session_type="continue",
        workdir="/some/path",
    )

    files = list(logs_dir.glob("*.jsonl"))
    assert len(files) == 1

    with open(files[0], "r", encoding="utf-8") as f:
        entry = json.loads(f.readline())

    assert entry["prompt"] == "test prompt"
    assert entry["status"] == "ok"
    assert entry["duration_s"] == 1.5
    assert entry["session_type"] == "continue"
    assert entry["prompt_length"] == len("test prompt")
    assert entry["response_length"] == len("test response")
    assert "error" not in entry


def test_log_with_error(tmp_path, monkeypatch):
    logs_dir = tmp_path / "logs"
    monkeypatch.setattr(clive, "LOGS_DIR", logs_dir)

    clive._log_exchange("p", "r", 0.5, "error", "new", error="timeout")

    files = list(logs_dir.glob("*.jsonl"))
    with open(files[0], "r", encoding="utf-8") as f:
        entry = json.loads(f.readline())

    assert entry["error"] == "timeout"


def test_log_appends_multiple(tmp_path, monkeypatch):
    logs_dir = tmp_path / "logs"
    monkeypatch.setattr(clive, "LOGS_DIR", logs_dir)

    clive._log_exchange("p1", "r1", 1.0, "ok", "continue")
    clive._log_exchange("p2", "r2", 2.0, "ok", "continue")

    files = list(logs_dir.glob("*.jsonl"))
    with open(files[0], "r", encoding="utf-8") as f:
        lines = f.readlines()

    assert len(lines) == 2


# --- _inject_system_prompt ---

def test_inject_on_new_session(tmp_path, monkeypatch):
    prompt_file = tmp_path / "system_prompt.md"
    prompt_file.write_text("Tu es un assistant code.", encoding="utf-8")
    monkeypatch.setattr(clive, "SYSTEM_PROMPT_FILE", prompt_file)

    result = clive._inject_system_prompt("Écris hello world", new_session=True)
    assert "[CONSIGNES]" in result
    assert "Tu es un assistant code." in result
    assert "Écris hello world" in result


def test_no_inject_on_continue(tmp_path, monkeypatch):
    prompt_file = tmp_path / "system_prompt.md"
    prompt_file.write_text("consignes", encoding="utf-8")
    monkeypatch.setattr(clive, "SYSTEM_PROMPT_FILE", prompt_file)

    result = clive._inject_system_prompt("mon prompt", new_session=False)
    assert result == "mon prompt"


def test_no_inject_if_file_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(clive, "SYSTEM_PROMPT_FILE", tmp_path / "nope.md")

    result = clive._inject_system_prompt("mon prompt", new_session=True)
    assert result == "mon prompt"


# --- _find_vibe_cmd ---

def test_find_vibe_from_env(tmp_path, monkeypatch):
    fake_vibe = tmp_path / "vibe.exe"
    fake_vibe.write_text("fake")
    monkeypatch.setenv("VIBE_CMD", str(fake_vibe))

    assert clive._find_vibe_cmd() == str(fake_vibe)


def test_find_vibe_from_path(tmp_path, monkeypatch):
    monkeypatch.delenv("VIBE_CMD", raising=False)
    fake_vibe = tmp_path / "vibe"
    fake_vibe.write_text("fake")
    fake_vibe.chmod(0o755)
    monkeypatch.setattr("shutil.which", lambda name: str(fake_vibe) if name == "vibe" else None)

    assert clive._find_vibe_cmd() == str(fake_vibe)


def test_find_vibe_fallback(monkeypatch):
    monkeypatch.delenv("VIBE_CMD", raising=False)
    monkeypatch.setattr("shutil.which", lambda name: None)
    # Si le fallback hardcodé n'existe pas non plus, retourne "vibe"
    result = clive._find_vibe_cmd()
    # Sur une machine sans le fallback, c'est "vibe" ou le chemin hardcodé
    assert isinstance(result, str)
    assert len(result) > 0
