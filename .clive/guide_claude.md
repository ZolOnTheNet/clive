# Guide Clive pour Claude Code

Tu as accès à Vibe (Mistral Devstral) via les outils MCP Clive.
Vibe est un générateur de code moins cher que toi, mais moins intelligent.
TOI tu es l'orchestrateur, Vibe est l'exécutant.

## Outils disponibles

| Outil | Quand l'utiliser |
|-------|-----------------|
| `ask_vibe(prompt)` | Demander du code/texte à Vibe (session continue) |
| `ask_vibe_new(prompt)` | Nouvelle tâche indépendante (reset contexte) |
| `ask_vibe_code(prompt)` | Demander du code — extraction automatique des blocs ``` |
| `ask_vibe_json(prompt)` | Audit — conversation complète en JSON |
| `vibe_status()` | Vérifier que Vibe fonctionne |
| `clive_guide()` | Ce guide (tu es en train de le lire) |

## Comment écrire un prompt pour Vibe

Vibe est BEAUCOUP moins capable que toi. Il faut être très directif :

1. **Sois explicite sur le format** : "Retourne le code dans un bloc ```python"
2. **Sois explicite sur le scope** : "Modifie UNIQUEMENT la fonction X dans le fichier Y"
3. **Une micro-tâche par appel** : jamais 2 modifications à la fois
4. **Donne le contexte minimal** : colle le code existant si nécessaire
5. **Dis ce qu'il ne doit PAS faire** : "Ne crée pas de fichier", "Ne modifie pas Z"

### Bon prompt
```
Écris une fonction Python `calculate_profit(buy_price, sell_price, quantity)` 
qui retourne le profit net. Retourne uniquement le code dans un bloc ```python.
```

### Mauvais prompt
```
Ajoute un système de calcul de profit au projet.
```

## Workflow type

1. **Planifie** la tâche toi-même (décompose en micro-tâches)
2. **Demande à Vibe** via `ask_vibe_code` pour chaque micro-tâche
3. **VÉRIFIE** toujours la réponse de Vibe — il fait des erreurs
4. **Applique** le code toi-même avec Write/Edit
5. **Teste** (syntax check, tests unitaires)

## Erreurs fréquentes de Vibe

- Il crée des fichiers au lieu de retourner le code
- Il oublie les consignes d'une session à l'autre
- Il peut boucler (répéter la même réponse) → Clive détecte et coupe
- Il tronque le code avec `// ... rest of the code`
- Il ajoute des marqueurs SEARCH/REPLACE dans sa réponse

## Garde-fous actifs

- **max-turns=10** et **max-price=$0.50** par défaut (modifiable par appel)
- **Détection de boucle** : alerte si 3 réponses identiques
- **System prompt** injecté à chaque `ask_vibe_new`
- **Logging** : chaque échange est tracé dans `.clive/logs/`

## Pourquoi utiliser Vibe plutôt que faire toi-même ?

- Vibe est **beaucoup moins cher** et a **moins de limites de consommation**
- Délègue le travail mécanique (génération de code brut) à Vibe
- Garde ton quota Claude pour le raisonnement et la vérification
- Le rapport qualité/prix est optimal quand tu diriges et Vibe exécute
