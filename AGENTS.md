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

## 5. Atelier — priorité actuelle de l’interface desktop

- Finaliser la maquette interactive de l’interface principale React + TypeScript. Garder les données de démonstration locales et les calculs simulés identifiables. Préserver les parcours existants et isoler la maquette du backend FastAPI.
- Reporter les nouveaux raccordements aux moteurs, au viewer natif et aux workers. Réserver la VR, les menus Chaos Flesh et l’animation à une phase ultérieure. Conserver les recherches et prototypes existants. Le choix de l’hôte Windows reste ouvert.
- Workspace avec `Input/`, `Output/` et `Exports/`. Prévoir création, sauvegarde, réouverture et dépôt multiple. En cas de doublon, proposer l’existant, un autre nom ou un remplacement confirmé qui préserve les sources référencées.
- En haut à gauche, présenter les photos et vidéos sans classement anatomique. Sélectionner le parent ouvre la source, sans ligne « Original ». Rattacher chaque variation à sa source et chaque analyse à la version utilisée. Ranger les tests dans les analyses.
- En bas à gauche, lister les générations avec miniatures. Utiliser un composant de ligne commun, une icône par type et une bordure gauche de 4 px par moteur. Afficher aussi le nom du moteur. Distinguer sélection, visibilité et provenance sans dépendre de la couleur seule.
- Au centre, réserver la vue aux médias, résultats et comparaisons. À droite, afficher uniquement les opérations utiles à la sélection. Une action a un seul emplacement. « Générer » reste à droite et crée une entrée dans « Générations ».
- Sélectionner un média désélectionne les objets 3D et inversement. Pour un média ou une variation, proposer définition, modification, analyse et génération selon les capacités. Regrouper les analyses par moteur avec réglages par type. Protéger les presets fournis et passer à « Personnalisé » après édition.
- Pour un objet, filtrer correction, modification, conversion et export selon son type. Réserver matériaux et détails au maillage. Pour deux objets, identifier A en bleu et B en rouge, indiquer les rôles et proposer Mix ou Adapt uniquement si compatibles. Une comparaison ne déclenche aucun calcul.
- Centraliser styles, types, icônes, moteurs et capacités. Réutiliser les contrôles de réglages et de presets. Garder les choix d’interface indépendants de la compilation Unreal.
- Vérifier les parcours sur données fictives : import en doublon, analyse sur variante, génération, passage média ↔ objet, comparaison compatible ou non, retour à la sélection simple. Vérifier aussi le clavier, les libellés accessibles et les panneaux étroits.
