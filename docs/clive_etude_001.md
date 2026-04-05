# Clive — Etude technique 001
**Date** : 2026-04-04
**Objet** : Faisabilité d'un pont persistant Claude Code <-> Vibe

---

## Contexte

**Clive** (Claude + Vibe) est un pont entre deux CLI interactives :
- **Claude Code** (Anthropic) : orchestrateur — planifie, vérifie, corrige
- **Vibe** (Mistral) : exécutant — génère du code, tâches répétitives

**Contraintes budget** : Claude Pro + Mistral Pro uniquement (pas d'accès API payant).
Les deux outils sont des CLI conçues pour un humain dans un terminal.

## Problème central

Sans accès API, il faut **piloter Vibe programmatiquement** depuis Claude Code,
idéalement sans relancer Vibe à chaque requête (session persistante).

Le goulot d'étranglement : comment envoyer un prompt à Vibe et récupérer sa
réponse de manière automatisée sur Windows.

---

## Résultats des tests (2026-04-04)

### Découverte clé : le mode programmatique de Vibe

Vibe dispose d'un flag `-p` (mode programmatique) qui résout le problème
principal sans avoir besoin de wexpect ni de PTY :

```bash
# Session jetable (pas de contexte)
vibe -p "Génère une fonction hello world" --output text

# Session avec contexte (reprend la conversation précédente)
vibe -p "Ajoute des tests" --output text --continue

# Sortie JSON structurée
vibe -p "Génère une fonction" --output json

# Contrôle budget
vibe -p "..." --max-turns 5 --max-price 0.50
```

**Options disponibles** (via `vibe --help`) :

| Option | Description |
|--------|-------------|
| `-p TEXT` | Mode programmatique : envoie prompt, auto-approve, retourne réponse, quitte |
| `--output {text,json,streaming}` | Format de sortie |
| `--continue` | Reprend la dernière session (conserve le contexte) |
| `--max-turns N` | Limite le nombre de tours |
| `--max-price DOLLARS` | Limite de coût |
| `--agent NAME` | Agent à utiliser (default, plan, accept-edits, auto-approve) |
| `--enabled-tools TOOL` | Active/restreint les outils disponibles |
| `--workdir DIR` | Répertoire de travail |

### Test de conservation du contexte

| Appel | Commande | Résultat |
|-------|----------|----------|
| 1 | `vibe -p "Retiens: BANANE42" --output text` | "Mot secret enregistré" |
| 2 | `vibe -p "Quel est le mot secret ?" --output text` | "Je n'ai pas reçu de mot secret" (contexte perdu) |
| 3 | `vibe -p "Retiens: BANANE42" --continue --output text` | "Mot secret enregistré" |
| 4 | `vibe -p "Quel est le mot secret ?" --continue --output text` | **"BANANE42"** (contexte conservé) |

**Conclusion** : `--continue` conserve le contexte entre les appels.

### Benchmark de performance

| Mode | Temps moyen | Min | Max |
|------|------------|-----|-----|
| `vibe -p` (sans continue) | ~8-14s | 7s | 14s |
| `vibe -p --continue` | ~7s | 7s | 11s |

**~7 secondes par appel** = démarrage Python (~2-3s) + init Vibe + aller-retour
API Mistral (~4-5s). Le `--continue` ne coûte rien de plus.
Le premier appel sans `--continue` peut être plus long car Vibe analyse le
contexte projet et génère une réponse plus verbeuse.
Comparable au temps d'un appel d'outil Claude Code (3-10s), donc **acceptable**
pour un workflow orchestré.

### Test wexpect (PTY) — abandonné

wexpect fonctionne sur Windows et peut lancer Vibe, mais :
- Vibe utilise une **TUI plein écran** (interface ncurses-like) en mode interactif
- wexpect capture les rafraîchissements d'écran (30K chars de banner redessiné)
- La réponse réelle est **noyée dans les séquences de rendu**
- **Non viable** pour extraire les réponses proprement

Le mode `-p` rend wexpect inutile pour Clive.

### Note : encodage Windows

`--output json` crashe sur Windows (cp1252 vs UTF-8) avec des caractères
Unicode. Contournement : `PYTHONIOENCODING=utf-8` en variable d'environnement.
`--output text` fonctionne sans problème.

---

## Architecture révisée

Le mode `-p --continue` simplifie radicalement l'architecture :

```
Claude Code  --(appel outil MCP)-->  Serveur MCP Python (clive)
                                           |
                                     subprocess.run()
                                           |
                                     vibe -p "..." --continue --output text
```

Plus besoin de wexpect, PTY, ni session persistante en mémoire.
Le serveur MCP lance simplement `vibe -p` en subprocess à chaque appel.
`--continue` assure la continuité du contexte côté Vibe.

### Outils MCP à exposer

| Outil | Description | Commande interne |
|-------|-------------|-----------------|
| `ask_vibe(prompt)` | Envoie un prompt à Vibe, retourne la réponse | `vibe -p "<prompt>" --continue --output text` |
| `ask_vibe_json(prompt)` | Idem, sortie JSON structurée | `vibe -p "<prompt>" --continue --output json` |
| `vibe_new_session(prompt)` | Nouvelle session (sans contexte) | `vibe -p "<prompt>" --output text` |
| `vibe_status()` | Vérifie que Vibe est fonctionnel | `vibe -p "PING" --output text` |

---

## Approches initialement étudiées (pour référence)

### Approche 2 — File-based bridge (fallback)

```
Claude Code  -->  écrit request.md  -->  Daemon Python détecte le fichier
                                               |
                                          subprocess -> Vibe -p
                                               |
Claude Code  <--  lit response.md  <--   Daemon écrit le résultat
```

Plus nécessaire grâce au serveur MCP, mais reste un fallback valide
si MCP pose problème.

### Approche 3 — Clipboard relay (abandonnée)

Trop fragile (focus fenêtre, détection fin de réponse). Non recommandé.

---

## Plan d'action révisé

1. ~~Prototype wexpect + Vibe~~ -> FAIT, non viable (TUI plein écran)
2. ~~Découverte mode `-p`~~ -> FAIT, fonctionne parfaitement
3. ~~Benchmark performance~~ -> FAIT, ~7s acceptable
4. ~~Construire le serveur MCP `clive`~~ -> FAIT (clive_mcp_server.py)
5. ~~Configurer Claude Code pour utiliser le serveur MCP~~ -> FAIT (.mcp.json)
6. ~~Tests d'intégration Claude Code <-> Clive <-> Vibe~~ -> FAIT, 100% OK

### Bug résolu : stdin dans le contexte MCP

Le serveur MCP communique avec Claude Code via stdin/stdout (protocole stdio).
Les subprocess lancés par le serveur héritent de ce stdin, ce qui bloque Vibe
(il attend de l'input sur le pipe MCP au lieu de travailler).

**Solution** : `stdin=subprocess.DEVNULL` dans tous les `subprocess.run()`.

### Etat au 2026-04-05

Clive v0.1 est **fonctionnel** :
- `vibe_status()` -> OK
- `ask_vibe(prompt)` -> OK avec contexte conservé
- `ask_vibe_new(prompt)` -> OK sans contexte
- Prêt à être utilisé sur d'autres projets

---

## Annexe — Qu'est-ce qu'un serveur MCP ?

**MCP** (Model Context Protocol) est un protocole ouvert créé par Anthropic qui
permet à un LLM (comme Claude) d'appeler des **outils externes** de manière
standardisée.

### Le concept en simple

Normalement, Claude Code ne peut que : lire des fichiers, écrire des fichiers,
exécuter du bash. Un serveur MCP lui **ajoute de nouveaux outils** personnalisés.

Par exemple, un serveur MCP "clive" pourrait exposer :
- `ask_vibe(prompt)` -> envoie un prompt à Vibe, retourne la réponse
- `vibe_status()` -> indique si Vibe est prêt
- `vibe_new_session()` -> démarre une conversation fraîche

Pour Claude Code, ces outils apparaissent comme des outils natifs, au même
titre que "lire un fichier" ou "exécuter du bash".

### Comment ça marche

```
Claude Code                    Serveur MCP (notre code Python)
    |                                |
    |--- appel outil ask_vibe() ---->|
    |                                |--- subprocess: vibe -p "..." --continue
    |                                |<-- stdout de Vibe
    |<-- résultat texte -------------|
    |                                |
```

1. Le serveur MCP est un **programme Python** qui tourne en local
2. Claude Code le découvre via un fichier de config (`.claude/settings.json`)
3. Quand Claude Code veut utiliser Vibe, il appelle l'outil MCP
4. Le serveur lance `vibe -p` en subprocess, capture la sortie
5. Claude Code reçoit la réponse et continue son travail

### En pratique

Le serveur MCP se déclare dans la config Claude Code :

```json
{
  "mcpServers": {
    "clive": {
      "command": "python3",
      "args": ["chemin/vers/clive_mcp_server.py"]
    }
  }
}
```

Claude Code lance automatiquement le serveur au démarrage et ses outils
deviennent disponibles dans la conversation.

### Pourquoi c'est idéal pour Clive

- **Intégration native** : Claude Code sait appeler des outils MCP sans hack
- **Bidirectionnel** : requête -> réponse, propre et structuré
- **Extensible** : on peut ajouter d'autres outils (vérification, rollback, etc.)
- **Simple** : juste un subprocess.run() autour de `vibe -p` par appel
