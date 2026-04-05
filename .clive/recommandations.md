# Recommandations d'utilisation de Vibe

Bonnes pratiques accumulées au fil des sessions.

---

## Prompts efficaces
- Être très spécifique : fichier exact, fonction exacte, comportement attendu
- Un seul changement par prompt
- Donner le contexte minimal nécessaire (pas tout le projet)
- Préférer "Écris la fonction X qui fait Y" à "Modifie le fichier Z"

## Quand utiliser quelle session
- **ask_vibe** (continue) : tâches liées, itérations sur le même code
- **ask_vibe_new** (nouvelle) : tâche indépendante, changement de sujet

## Quand NE PAS utiliser Vibe
- Fichiers de config sensibles (.env, credentials)
- Migrations de base de données
- Code de sécurité (auth, crypto)
- Quand le changement est trivial — Claude Code peut le faire seul
