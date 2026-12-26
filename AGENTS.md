# Règles de développement — AnatomyProject

## 1. Budget tokens & lectures (priorité CI / TPM)
- **Lectures ciblées uniquement :** ne jamais charger `ARCHITECTURE.md`, `ROADMAP.md`, `sources.json` ou l'historique en entier. Utiliser `rg` / extraits courts (< 150 lignes) et plafonner à 1–2 fichiers lus par tour.
- **Mode lecture (`gemini-plan`, `gemini-review`) :** zéro édition, zéro branche, zéro PR. Ne pas ouvrir `docs/history/`, `test-results/`, logs ni registres JSON.
- **Compacité :** réponses courtes, chemins/symboles exacts, pas de répétition des logs.

## 2. Git & livraison
- Synchroniser avant travail : `git fetch --all --prune`, `git status -sb`, `git log -n 5 --oneline`, `gh pr list --limit 10`.
- Nouvelle modif : branche depuis `origin/main` à jour (ou `gh pr checkout <num>`). Refaire `git fetch origin` avant `git push` (rebase trivial, sinon stop et signaler).
- Ne jamais modifier `.github/workflows/` sans demande explicite. Jamais de `gh pr merge` sans ordre explicite.

## 3. Skills & tests CPU
- Consulter uniquement le `SKILL.md` pertinent dans `.gemini/skills/` pour le domaine touché.
- Avant push : `pytest -q --tb=short --maxfail=3` sur les tests CPU concernés. Après 2 échecs consécutifs, pousser en `--draft` et expliquer le blocage.

## 4. Invariants projet & sécurité
- Cible unique : `AnatomyProject` (Sharp2, Human Asset Baker, physique, viewer Unreal). Un seul arbre de code ; conserver imports, CLI et contrats existants.
- Données & provenance : RGB source immuable, UV0 photo / UV1 anatomique / UV2 atlas, statut observé/inféré/généré explicite, pas de fusion de vues/identités non vérifiées.
- UE / qualification : ML en workers externes, pas de promesse GPU/VR sur CPU, flags de qualification à `false` tant que les gates 9E / `ROADMAP.md` ne sont pas franchies.
- Dépôt public : zéro photo personnelle, secret, poids, sortie réelle, chemin perso ou logs bruts.
