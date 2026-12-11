# Dev14.18.3 — Transaction Integration

## Périmètre livré

- `transaction_core.py` reste le noyau de décision : règles indépendantes, R0/Rn et révision.
- `transaction_session.py` gère une session durable, les tentatives atténuées (1, 0.5, 0.25, 0.125), les règles par opération, les métriques par tuile et l'acceptation avec gain minimal. Une session n'est pas recréée entre deux opérations effectuées avec la même instance.
- `gaussian_store.py` : XYZ, échelles physiques, quaternion WXYZ normalisé, opacité linéaire, RGB normalisé, IDs stables. Pour un patch continu touchant au plus 25 % des primitives, journal d'annulation CPU limité aux lignes modifiées. Au-delà, copie des seules colonnes modifiées. Une opération topologique matérialise de nouveaux buffers; les nouveaux IDs sont strictement supérieurs au plus grand ID déjà accepté. Les relations parent-enfant/fusion sont explicites dans le journal de session; la création indépendante d'une primitive est indiquée par une liste de parents vide. Ce sont des mécanismes de modification, pas encore des algorithmes de subdivision directionnelle ou fusion statistique.
- `checkpoint_store.py` : snapshots NPZ non compressés, nommés par SHA-256, et un `head.json` atomique contenant état accepté, R0, métriques, règles, comparaison, provenance et index des révisions. Une erreur avant publication laisse l'ancien head intact. Le journal des tentatives refusées réutilise le dernier checkpoint; il n'écrit pas une seconde copie géométrique. Les checkpoints sont complets sur disque, pas des deltas persistants.
- `transaction_runner.py` : API historique one-shot maintenue pour compatibilité, avec copies défensives. Les nouveaux développements doivent utiliser la session persistante.
- `hd_transaction.py` et `refine_surface.py` : raccordement au chemin HD Direct GS déjà lancé par `engine.py`. La proposition couleur/opacité est évaluée dans le rasterizer, indépendamment de l'objectif de l'optimiseur. Le PLY source n'est jamais réécrit. Un PLY candidat n'est sélectionné par le plugin qu'après publication du pointeur `hd_refinement.json`. Le rapport distingue métriques de proposition et métriques acceptées, et `after.png` représente l'état accepté (ou R0 si refus).

## Mesures et décisions

Même masque de référence, caméra, résolution, backend et options pour R0/Rn/candidats. RGB MSE, MAE, gradients, alpha, fraction opaque, profondeur valide, erreur log de profondeur à dénominateur fixe, couverture/fuites et MSE par tuile 64 px. Un pixel dont la profondeur candidate disparaît est chargé d'une pénalité de 1 unité logarithmique, et la fraction valide est protégée indépendamment. Cela limite mais ne supprime pas tous les biais d'une estimation monoculaire.

La référence de profondeur du chemin Direct GS est la profondeur DP2 du cache, mise à l'échelle et rééchantillonnée selon la grille de rendu. `RGB+ED` de gsplat 1.5.3 fournit la profondeur attendue, pondérée par composition alpha, **pas** la première surface exacte. Voir https://docs.gsplat.studio/versions/1.5.3/apis/rasterization.html . Les IDs de projection packed et intersections de tuiles sont des indicateurs de travail raster, pas la contribution visible exacte d'un Gaussian. Temps GPU (synchronisé), pic alloué, nombre de primitives et octets de buffers sont consignés; le temps et le pic restent des diagnostics, pas des règles de décision déterministes.

Politique HD pilote : amélioration MSE minimale 1e-9, aucune hausse globale de MSE, tolérance MAE 0.001, gradient MAE 0.002, erreur log profondeur fixe 0.005, tolérance de couverture 0.005 (0.5 point de pourcentage), MSE par tuile 0.0025. Aucune augmentation du nombre de primitives ni des octets canoniques. Règles à calibrer sur de vraies images, pas des seuils scientifiquement validés. Si une métrique obligatoire est absente, invalide ou non finie, l'évaluation échoue fermée. Il est donc possible qu'aucune amélioration ne soit acceptée.

## Reprise et intégrité

`head.json` est le pointeur autoritatif du checkpoint, non un simple log de l'optimiseur. `CheckpointStore(root).load_revision(n)` restitue les attributs numériques d'une révision (sans modifier le head). `TransactionSession.resume(root,evaluator)` recharge R0/Rn après vérification des empreintes, de la révision, du contrat et recalcul des métriques de référence avec le même évaluateur. La session générique permet de poursuivre à partir de Rn; le worker HD ne reprend pas encore les états internes d'Adam ni un job interrompu automatiquement.

Une transaction locale CPU conserve des copies défensives pour le renderer : le patch utilise un undo différentiel mais l'évaluation reçoit toujours un snapshot complet. Les transferts GPU ne sont pas encore des patches CUDA en place. Les snapshots disques augmentent avec le nombre d'étapes acceptées. Un verrou `.writer-lock` protège les publications concurrentes; après arrêt brutal, il peut rester présent. Ne le supprimer qu'après avoir vérifié qu'aucun writer n'est actif; inspecter le head et les hashes. Les checkpoints orphelins avant publication peuvent être conservés pour récupération; aucune collecte automatique. POSIX utilise fsync du fichier et du répertoire quand disponible; Windows ne fournit pas cette dernière garantie via cette API. Ne pas considérer le protocole comme une garantie contre toute perte d'alimentation ou corruption matérielle.

## Lancer le test sur le poste cible

Dans le dossier de plugin, utiliser le worker Sharp2 isolé (pas l'environnement ComfyUI). Le package gsplat doit déjà être installé et fonctionnel dans ce worker; cette version n'installe ni ne met à jour CUDA, Torch ou gsplat automatiquement.

```powershell
. .\worker-env.ps1
& $Sharp2Python .\gsplat_probe.py
```

La sonde vérifie le rendu RGB, les gradients finis et RGB+ED. Ensuite lancer une image Direct GS avec `--hd-mode color --hd-max-mp 1`, puis `coverage`, contrôler le rapport, le pointeur, les aperçus et les PLY dans LichtFeld. Conserver `--hd-mode off` si la sonde échoue.

```powershell
& .\run.ps1 'Q:\Inputs\test.jpg' --quality direct --formats PLY --hd-mode color --hd-max-mp 1
```

Comparer le même job en UHD progressivement seulement après réussite de la sonde, en suivant VRAM et stockage. Le chemin SHARP Enhanced (y compris les champs SAPIENS / guarded transport), les transactions topologiques sur CUDA, l'attribution exacte des contributions visibles, les rasterisations locales avec dépendances d'occlusion, les validations multi-vues et vidéo restent hors périmètre de cette intégration. Le moteur est prêt pour les candidats futurs au niveau API CPU, mais aucune affirmation de validation RTX 4090, LichtFeld, UHD réel ou VR n'est faite.
