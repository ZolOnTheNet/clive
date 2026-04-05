# Clive — Guide d'utilisation

## Qu'est-ce que Clive ?

Clive (Claude + Vibe) est un pont entre Claude Code et Mistral Vibe.
Il permet à Claude Code d'appeler Vibe pour générer du code, via un
serveur MCP. Tu parles à Claude Code, et lui délègue à Vibe quand il a
besoin d'un générateur de code.

## Prérequis

- **Claude Code** (abonnement Pro)
- **Mistral Vibe** installé et configuré (`pip install mistral-vibe` + `vibe --setup`)
- **Python 3.12+**
- **SDK MCP** : `pip install "mcp>=1.2.0"`

## Utiliser Clive sur un nouveau projet

### 1. Copier le `.mcp.json` dans ton projet

```bash
cp E:\devlog\python\clive\.mcp.json.portable C:\chemin\vers\ton\projet\.mcp.json
```

Ou copie ce contenu dans un fichier `.mcp.json` à la racine de ton projet :

```json
{
  "mcpServers": {
    "clive": {
      "command": "python",
      "args": ["E:\\devlog\\python\\clive\\clive_mcp_server.py"],
      "env": {
        "PYTHONIOENCODING": "utf-8"
      }
    }
  }
}
```

### 2. Lancer Claude Code dans ton projet

```bash
cd C:\chemin\vers\ton\projet
claude
```

Claude Code détecte automatiquement le `.mcp.json` et charge Clive.

### 3. Vérifier que ça marche

Dis à Claude Code :

> Utilise vibe_status() pour vérifier que Clive fonctionne

Il doit répondre : `Vibe OK — vibe 2.7.2`

## Les 3 outils disponibles

### `ask_vibe(prompt, workdir?)`
Envoie un prompt à Vibe et retourne sa réponse.
**Le contexte est conservé** entre les appels (conversation continue).

Exemples de ce que tu peux dire à Claude Code :
- "Demande à Vibe de générer un modèle User avec email et password"
- "Utilise ask_vibe pour créer un composant React de login"
- "Délègue à Vibe : écris les tests unitaires pour utils.py"

### `ask_vibe_new(prompt, workdir?)`
Comme `ask_vibe` mais **démarre une nouvelle conversation** (pas de contexte).
Utile quand tu changes complètement de sujet.

### `vibe_status()`
Vérifie que Vibe est installé et fonctionnel.

## Workflow typique

```
Toi : "Ajoute un système d'authentification JWT à mon API Flask"

Claude Code (planifie) :
  1. Analyser la structure du projet
  2. Demander à Vibe de générer le code auth
  3. Vérifier et appliquer le code
  4. Tester

Claude Code (exécute) :
  → ask_vibe("Génère un module auth JWT pour Flask avec login/register/middleware")
  → Lit la réponse de Vibe
  → Applique le code avec ses propres outils (Write/Edit)
  → Vérifie que ça compile / que les tests passent
```

## Le paramètre `workdir`

Par défaut, Vibe travaille dans le répertoire courant de Claude Code.
Tu peux spécifier un autre répertoire :

> Utilise ask_vibe avec workdir="C:\mon\autre\projet" pour générer...

## Tips

- **Claude Code orchestre, Vibe génère** : Claude Code décide quoi faire,
  Vibe produit le code brut, Claude Code vérifie et applique
- **Contexte conservé** : si tu fais plusieurs ask_vibe d'affilée, Vibe
  se souvient des échanges précédents
- **Nouveau sujet = ask_vibe_new** : pour éviter que le contexte précédent
  pollue la réponse
- **~7 secondes par appel** : c'est le temps normal (démarrage + API Mistral)
- Si Vibe fait n'importe quoi, demande à Claude Code de corriger le code
  lui-même plutôt que de réessayer avec Vibe
