# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

---

## Project overview

**Clive** est un serveur MCP (Model Context Protocol) qui fait le pont entre Claude Code et Mistral Vibe CLI.
Ce dépôt contient le code source du serveur MCP lui-même.

Le fichier principal est `clive_mcp_server.py` — un serveur MCP stdio qui expose des outils
permettant à Claude Code de déléguer de la génération de code à Vibe (Devstral).

**Dog-fooding** : Clive est utilisé dans différents projets pour observer le comportement de Vibe,
et Clive est lui-même développé avec l'aide de Vibe via ses propres outils MCP.

L'ancien `vibe_bridge.py` (bridge CLI) est conservé comme référence historique.

## Development commands

```bash
# Vérifier la syntaxe
python -m py_compile clive_mcp_server.py

# Lancer le serveur MCP manuellement (mode stdio)
python clive_mcp_server.py

# Tester Vibe directement
vibe --version
vibe -p "hello" --output text
```

## Architecture : Claude Code (orchestrateur) + Vibe (exécutant) via MCP

Pattern orchestrateur/exécutant :
- **Claude Code** (toi) : raisonnement, planification, vérification, application du code
- **Mistral Vibe** (via Clive MCP) : génération de code

### Accès à Vibe — Outils MCP

Tu accèdes à Vibe **via les outils MCP** exposés par ce projet :

| Outil MCP | Usage | Session |
|-----------|-------|---------|
| `mcp__clive__ask_vibe` | Prompt avec contexte conservé (--continue) | Continue |
| `mcp__clive__ask_vibe_new` | Prompt nouvelle session + injection system prompt | Nouvelle |
| `mcp__clive__ask_vibe_code` | Comme ask_vibe mais extrait les blocs de code | Continue |
| `mcp__clive__vibe_status` | Health check + version + état config | — |

Tous les outils acceptent `max_turns` et `max_price` (0 = valeurs par défaut : 10 tours, $0.50).

### Fonctionnalités intégrées

- **Logging** : chaque échange est logué dans `.clive/logs/YYYY-MM-DD.jsonl`
- **Détection de boucle** : si Vibe répète 3x la même réponse, alerte automatique
- **System prompt** : `.clive/system_prompt.md` injecté à chaque nouvelle session
- **Extraction de code** : `ask_vibe_code` parse les blocs ``` automatiquement
- **Garde-fous** : `--max-turns` et `--max-price` toujours appliqués

### clive_mcp_server.py — structure

| Lignes | Section |
|--------|---------|
| 1–15 | Imports |
| 17–35 | Config : `VIBE_CMD`, `VIBE_TIMEOUT`, garde-fous, chemins `.clive` |
| 38–62 | `_log_exchange()` — logging JSONL |
| 65–83 | `_check_loop()`, `_reset_loop_history()` — détection de boucle |
| 86–100 | `_get_system_prompt()`, `_inject_system_prompt()` — injection consignes |
| 103–113 | `_extract_code_blocks()` — parsing blocs de code |
| 116–168 | `_run_vibe()` — core subprocess avec logging et détection boucle |
| 171–195 | `ask_vibe()` — outil MCP, session continue |
| 198–224 | `ask_vibe_new()` — outil MCP, nouvelle session + system prompt |
| 227–260 | `ask_vibe_code()` — outil MCP, extraction de code |
| 263–289 | `vibe_status()` — outil MCP, health check étendu |

### Dépendances

- `mcp` (FastMCP) — framework serveur MCP
- `vibe` (Mistral Vibe CLI) — installé séparément

### Configuration MCP (`.mcp.json`)

Ce fichier est placé dans les projets cibles (y compris ce projet lui-même) :

```json
{
  "mcpServers": {
    "clive": {
      "command": "python",
      "args": ["chemin/vers/clive/clive_mcp_server.py"],
      "env": { "PYTHONIOENCODING": "utf-8" }
    }
  }
}
```

### Variables d'environnement

| Variable | Défaut | Description |
|----------|--------|-------------|
| `VIBE_CMD` | Chemin absolu vers `vibe.exe` | Exécutable Vibe |
| `VIBE_TIMEOUT` | `120` | Timeout subprocess en secondes |

## Fichiers du projet

| Fichier | Rôle |
|---------|------|
| `clive_mcp_server.py` | Serveur MCP — code principal |
| `vibe_bridge.py` | Ancien bridge CLI (legacy) |
| `.mcp.json` | Config MCP (dog-fooding) |
| `.mcp.json.portable` | Variante portable de la config |
| `.clive/` | Logs, system prompt, erreurs classiques, recommandations |
| `docs/` | Documentation, études, roadmap |

## Workflow pour développer Clive (avec Vibe)

Puisque Clive est son propre terrain d'expérimentation :

1. **Planifier** la modification de `clive_mcp_server.py`
2. **Demander à Vibe** via `mcp__clive__ask_vibe` pour générer du code
3. **Appliquer** le code toi-même avec Write/Edit
4. **Vérifier** la syntaxe (`python -m py_compile clive_mcp_server.py`)
5. **Tester** via `mcp__clive__vibe_status` et un appel test

## Workflow pour utiliser Clive dans un autre projet

1. Copier/adapter `.mcp.json` dans le projet cible
2. Claude Code détecte automatiquement les outils MCP
3. Utiliser `ask_vibe` / `ask_vibe_new` pour demander du code à Vibe
4. Claude Code applique le code retourné avec ses propres outils
5. Observer le comportement de Vibe, noter les résultats pour améliorer Clive
