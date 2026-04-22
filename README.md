# Clive — Serveur MCP Claude Code <-> Mistral Vibe

Clive est un serveur MCP (Model Context Protocol) qui permet à Claude Code
de déléguer des tâches de génération de code à Mistral Vibe CLI (Devstral).

Claude Code agit comme **orchestrateur** (raisonnement, planification, vérification),
Vibe comme **exécutant** (génération de code — moins cher, moins de limites de consommation).

**Dog-fooding** : Clive est développé avec l'aide de Vibe via ses propres outils MCP.
C'est à la fois le produit et son meilleur terrain d'expérimentation.

## Architecture

```
Utilisateur → Claude Code (orchestrateur)
                  ├── ask_vibe      → Vibe CLI (session continue)
                  ├── ask_vibe_new  → Vibe CLI (nouvelle session + system prompt)
                  ├── vibe_status   → Health check
                  └── clive_guide   → Guide d'utilisation pour Claude Code
```

`clive_mcp_server.py` expose les outils MCP via stdio. Vibe est appelé en subprocess (`vibe -p`).

## Installation

```bash
# 1. Installer les dépendances
pip install mcp
pip install mistral-vibe  # ou: uv tool install mistral-vibe

# 2. Configurer Vibe
vibe --setup

# 3. Cloner ce dépôt
git clone https://github.com/ZolOnTheNet/clive
cd clive
```

## Utilisation dans un projet

Créer un `.mcp.json` dans le projet cible :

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

Claude Code détecte le serveur automatiquement au démarrage.
Au début d'une session, appeler `clive_guide` pour charger les consignes d'utilisation.

### Autoriser les outils dans `.claude/settings.local.json`

```json
{
  "permissions": {
    "allow": [
      "mcp__clive__clive_guide",
      "mcp__clive__vibe_status",
      "mcp__clive__ask_vibe",
      "mcp__clive__ask_vibe_new"
    ]
  },
  "enabledMcpjsonServers": ["clive"]
}
```

## Outils MCP

| Outil | Description |
|-------|-------------|
| `ask_vibe(prompt, extract_code=False)` | Prompt à Vibe, session continue. `extract_code=True` retourne uniquement les blocs de code. |
| `ask_vibe_new(prompt, extract_code=False)` | Nouvelle session Vibe + injection automatique de `.clive/system_prompt.md` |
| `vibe_status()` | Vérifie Vibe + version + état config |
| `clive_guide()` | Guide complet pour utiliser Clive depuis Claude Code |

Tous les outils acceptent `max_turns` (défaut 10) et `max_price` (défaut $0.50).

## Fonctionnalités

- **Logging** : chaque échange dans `.clive/logs/YYYY-MM-DD.jsonl`
- **Garde-fous** : `--max-turns` et `--max-price` toujours appliqués
- **Détection de boucle** : alerte si Vibe répète 3× la même réponse
- **System prompt** : `.clive/system_prompt.md` injecté à chaque nouvelle session
- **Retry** : 1 retry automatique sur timeout
- **Config portable** : détection automatique du binaire (`PATH` > env var > fallback)
- **Tests** : 17 tests unitaires pytest

## Structure `.clive/`

| Fichier | Rôle |
|---------|------|
| `system_prompt.md` | Consignes injectées à Vibe à chaque nouvelle session |
| `guide_claude.md` | Guide d'utilisation retourné par `clive_guide()` |
| `erreurs_classiques.md` | Erreurs fréquentes de Vibe et mitigations |
| `recommandations.md` | Bonnes pratiques de prompting |
| `logs/` | Logs JSONL des échanges (exclu du repo) |

## Variables d'environnement

| Variable | Défaut | Description |
|----------|--------|-------------|
| `VIBE_CMD` | Auto-détecté | Chemin vers l'exécutable Vibe |
| `VIBE_TIMEOUT` | `120` | Timeout subprocess en secondes |
| `VIBE_MAX_TURNS` | `10` | Limite de tours par appel |
| `VIBE_MAX_PRICE` | `0.50` | Limite de coût par appel (USD) |
| `VIBE_MAX_RETRIES` | `1` | Nombre de retries sur timeout |

## Fichiers

| Fichier | Rôle |
|---------|------|
| `clive_mcp_server.py` | Serveur MCP — code principal |
| `test_clive.py` | Tests unitaires pytest |
| `.mcp.json.portable` | Exemple de config MCP à adapter |
| `vibe_bridge.py` | Ancien bridge CLI (legacy) |
| `docs/` | Étude technique, roadmap, guide |

## Coût estimé

- **Claude Code Pro** : 20$/mois
- **Mistral Devstral** : ~0.10$/M tokens input, ~0.30$/M output
- **Estimation journée de dev** : ~0.50-2$ côté Mistral
- Déléguer le travail mécanique à Vibe préserve le quota Claude pour le raisonnement
