# Erreurs classiques de Vibe / Clive

Journal des erreurs récurrentes pour ajuster les prompts et garde-fous.

---

## Le serveur MCP ne reflète pas les changements
- **Symptôme** : après modification de `clive_mcp_server.py`, les nouveaux outils ou comportements ne sont pas visibles
- **Cause** : le serveur MCP est un processus lancé au démarrage de Claude Code — il tourne avec le code chargé à ce moment
- **Mitigation** : quitter et relancer Claude Code, ou utiliser `/mcp` pour rafraîchir les serveurs MCP
- **Impact** : affecte TOUTES les sessions Claude Code qui utilisent Clive (y compris uexinfo)


## Boucles infinies
- **Symptôme** : Vibe répète la même réponse ou tourne en rond
- **Cause** : prompt ambigu ou tâche trop large
- **Mitigation** : `--max-turns` limité, détection de réponse dupliquée dans Clive

## Oubli de consignes
- **Symptôme** : Vibe ignore les règles même après rappel (ex: mot-clé "Règles dev")
- **Cause** : le contexte session se dilue, pas de system prompt persistant
- **Mitigation** : injecter `system_prompt.md` au début de chaque nouvelle session

## Marqueurs de conflit
- **Symptôme** : `=======`, `<<<<<<<` dans le code généré
- **Cause** : Vibe utilise des marqueurs SEARCH/REPLACE internes qui fuient
- **Mitigation** : détection dans la réponse avant application

## Code tronqué
- **Symptôme** : `// ... rest of the code` au lieu du code complet
- **Cause** : Vibe optimise en ne montrant que le diff
- **Mitigation** : prompt explicite "écris le fichier complet"
