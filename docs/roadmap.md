# Clive — Roadmap d'amélioration

**Date** : 2026-04-05
**Contexte** : Analyse collaborative Claude Code + utilisateur

---

## Priorité 1 — Fondations (FAIT)

### 1. Logging / Observabilité [FAIT]
- [x] Logger chaque échange : prompt envoyé, réponse reçue, durée, statut
- [x] Stocker dans `.clive/logs/` (un fichier JSONL par jour)
- [x] Permettre l'analyse post-session pour améliorer les prompts
- **Pourquoi** : impossible d'améliorer ce qu'on ne mesure pas

### 2. Garde-fous coût et boucles [FAIT]
- [x] Exposer `--max-turns` et `--max-price` dans les outils MCP
- [x] Détection de boucle : si Vibe répète la même réponse, couper
- [x] Valeurs par défaut sûres (max-turns=10, max-price=$0.50)
- **Pourquoi** : Vibe est déjà parti en boucle — il faut un filet de sécurité

### 3. Parsing des réponses [FAIT]
- [x] Extraire automatiquement les blocs de code (``` ... ```) des réponses
- [x] Nouvel outil `ask_vibe_code` qui retourne directement le code
- **Pourquoi** : évite à Claude Code de parser du texte brut à chaque appel

---

## Priorité 2 — Robustesse (FAIT)

### 4. Sortie JSON (`ask_vibe_json`) [FAIT]
- [x] `--output json` fonctionne avec `PYTHONIOENCODING=utf-8`
- [x] Nouvel outil `ask_vibe_json` avec parsing structuré
- **Pourquoi** : audit complet des conversations Vibe

### 5. Tests [FAIT]
- [x] 17 tests unitaires pytest (extract, loop, log, inject, find_vibe)
- [ ] Tests d'intégration `vibe_status()` (nécessite Vibe)
- [ ] Tests de `_run_vibe_once` avec mock subprocess
- **Pourquoi** : un serveur MCP sans tests est fragile

### 6. Gestion de session
- [ ] Lister les sessions Vibe existantes
- [ ] Choisir une session spécifique
- [ ] Forcer un reset de session
- **Pourquoi** : plus de contrôle sur le contexte Vibe

---

## Priorité 3 — Ergonomie (PARTIEL)

### 7. Configuration portable [FAIT]
- [x] Détection automatique du binaire `vibe` (env > PATH > fallback)
- [x] Support cross-platform via `shutil.which`
- [ ] Documenter `.mcp.json.portable`
- **Pourquoi** : le chemin hardcodé vers `vibe.exe` est fragile

### 8. Retry / résilience [FAIT]
- [x] Retry automatique 1x sur timeout
- [x] Logging des retries
- [ ] Backoff progressif (pas nécessaire pour l'instant)
- **Pourquoi** : certains échecs sont récupérables

### 9. Prompt templates [PARTIEL]
- [x] System prompt configurable dans `.clive/system_prompt.md`
- [x] Injection automatique sur `ask_vibe_new`
- [ ] Templates par type de tâche (code, refactor, test, doc)
- **Pourquoi** : Vibe oublie souvent les consignes entre sessions

### 10. Historique / audit
- [x] Logs JSONL exploitables (base pour l'audit)
- [ ] Dashboard des échanges passés (par projet)
- [ ] Métriques : taux de succès, temps moyen, erreurs fréquentes
- [ ] Comparaison entre projets (Clive vs UEXInfo)
- **Pourquoi** : boucle d'amélioration continue

---

## Observations du dog-fooding (2026-04-05)

- Vibe a écrit `test_clive.py` directement au lieu de retourner le code — illustre pourquoi Claude Code doit toujours vérifier et corriger
- Les tests écrits par Vibe avaient des bugs (mauvais monkeypatch, logique loop erronée) — corrigés manuellement
- `--output json` expose le system prompt complet de Vibe — utile pour comprendre son comportement
- Le serveur MCP nécessite un restart de Claude Code pour prendre les changements — documenté dans erreurs_classiques
