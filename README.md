# Clive — Serveur MCP Claude Code <-> Mistral Vibe

Clive est un serveur MCP (Model Context Protocol) qui permet à Claude Code
de déléguer des tâches de génération de code à Mistral Vibe CLI (Devstral).

Claude Code agit comme **orchestrateur** (raisonnement, planification, vérification),
Vibe comme **exécutant** (génération de code).

**Dog-fooding** : Clive est développé avec l'aide de Vibe via ses propres outils MCP.
C'est à la fois le produit et son meilleur terrain d'expérimentation.

## Architecture

```
Utilisateur → Claude Code (orchestrateur)
                  ├── MCP ask_vibe      → Vibe CLI (session continue)
                  ├── MCP ask_vibe_new  → Vibe CLI (nouvelle session)
                  └── MCP vibe_status   → Health check
```

`clive_mcp_server.py` expose les outils MCP via le protocole stdio.
Vibe est appelé en subprocess (`vibe -p <prompt>`).

## Installation

```bash
# 1. Installer les dépendances
pip install mcp
pip install mistral-vibe  # ou: uv tool install mistral-vibe

# 2. Configurer Vibe
vibe --setup

# 3. Cloner ce dépôt
git clone <url> clive
cd clive
```

## Utilisation dans un projet

Copier `.mcp.json` dans le projet cible (ou l'ajouter à la config Claude Code) :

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

Claude Code détectera automatiquement le serveur MCP et pourra appeler les outils.

Le projet Clive lui-même utilise cette configuration — il est son propre premier utilisateur.
On peut ainsi tester le comportement de Vibe sur différents projets tout en améliorant Clive en continu.

## Outils MCP

| Outil | Description | Session |
|-------|-------------|---------|
| `ask_vibe` | Envoyer un prompt à Vibe (contexte conservé entre appels) | Continue |
| `ask_vibe_new` | Envoyer un prompt dans une nouvelle session | Nouvelle |
| `vibe_status` | Vérifier que Vibe fonctionne + version | — |

### autorisation pour claude :
dans le fichier : settings.local.json de .claude, vous pouvez ajouter, pour autorisez les commandes de clive
```json
{
  "permissions": {
    "allow": [
      "mcp__clive__clive_guide",
      "mcp__clive__vibe_status",
      "mcp__clive__ask_vibe_code"
    ],
    "deny": [],
    "ask": []
  },
  "enabledMcpjsonServers": [
    "clive"
  ]
}
```

## Variables d'environnement

| Variable | Défaut | Description |
|----------|--------|-------------|
| `VIBE_CMD` | Chemin vers `vibe.exe` | Exécutable Vibe |
| `VIBE_TIMEOUT` | `120` | Timeout en secondes |

## Fichiers

| Fichier | Rôle |
|---------|------|
| `clive_mcp_server.py` | Serveur MCP (code principal) |
| `vibe_bridge.py` | Ancien bridge CLI (legacy) |
| `.mcp.json` | Configuration MCP pour projets cibles |
| `docs/` | Documentation et études |

## Coût estimé

- **Claude Code Pro** : 20$/mois
- **API Mistral Devstral** : ~0.10$/M tokens input, ~0.30$/M output
- **Estimation journée de dev** : ~0.50-2$ côté Mistral
