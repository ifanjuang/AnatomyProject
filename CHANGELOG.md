# Changelog

## Unreleased — consolidation 9E
- Création du monorepo et intégration des diagnostics de qualification de décembre 2026 (PR #1).
- Architecture cible, règles d'agents, roadmap, catalogue de sources distantes et procédure d'import reproductible.
- Archive Sharp2 préparée : 730 fichiers suivis, 142 notes Markdown, 186 fichiers de tests Python, 25 rapports historiques textuels. Base 500b62d + cinq correctifs ; exemples personnels anonymisés.
- Validation ciblée de l'archive anonymisée : 19 tests CPU réussis (qualify_7g, prepare_9e_views, prepare_9e_evidence). Ne constitue pas une nouvelle suite complète.
- Sources importées et contrôlées par empreinte ; tag de release à créer après qualification. Pas de 9F ni de modification des anciens dépôts.

## 9E follow-up — roadmap and qualification ledger (2026-12-11)
- PR #6–#10: camera hypotheses, explicit normal precision, independent native GS, matched PLY audit, optional fixed-XYZ robust normals. PR #10 CPU CI succeeded (run 48844341453); real robust-normal render still pending.
- Restore 9F to HD RGB/normals and Surface Analysis; canonical anatomy 9G, atlas 9H before multiphoto 9I, completion 9J, GS 9K, blend 9L, UE 9M. Preserve historical research references.
- Native experimental route operational on one real FP32 pilot; full 9E qualification not closed. See docs/9E_CLOSURE.md. Existing release tag untouched.

## Unreleased — atelier 3D et rangement
- Atelier local `tools/atelier_3d` (interface HTML, chaîne tête, corps, juges, export) et modules testés `tools/head_eyes`, `tools/head_body`. Prototype : tailles relatives, aucune mesure métrique validée.
- Notes, journaux de tests et mesures historiques de Sharp2 déplacés dans `generation/sharp2/docs/history/` avec un index ; contenu inchangé hors liens. Index de la documentation dans `docs/README.md`.

## Unreleased — diagnostics 9F
- Diagnostic `observation_mask.py` : masque des trous et des zones vues en rasant pour une vue tournée ; il ne valide ni géométrie ni vue indépendante.
- Worker legacy propre à AnatomyProject (`setup.ps1 -WorkerProfile legacy`, sans migration de version) : même environnement validé que l'ancienne installation Sharp2, qui n'est plus requise. Suite complète 1 160 réussites avec GPU, 1 134 sans, 8 tests racine ; voir `docs/9E_CLOSURE.md`. `.sharp2-worker-local.json` est ignoré par git et pytest ignore `sources/`.
- 9F : `region_crops.py` (crops tracés, baseline d'interpolation, test de récupération à vérité connue, agrandissement) ; Kandinsky ImageSR 2.0 évalué hors dépôt et classé couche dérivée expérimentale désactivée par défaut (moins fidèle que l'interpolation sur ce test, voir `docs/research/SHARP2_REGIONAL_SR.md`).
- 9F : modèles de régression FaceUpDAT, FaceUpSharpDAT, FFHQDAT et Nomos8kHAT-L-otf évalués hors dépôt (CC-BY-4.0, SHA256 vérifiés) : aucun ne bat Lanczos sur le test à vérité connue, aucun n'invente de détail ; couches dérivées optionnelles, Lanczos reste la référence (voir `docs/research/SHARP2_REGIONAL_SR.md`).
- 9F : essai de mélange base fidèle (Nomos8kHAT-L-otf) + détail génératif atténué : force 0,25 garde presque la fidélité de la base (-0,1 dB au visage) avec environ deux fois plus de détail ; couche dérivée réglable, hors dépôt (voir `docs/research/SHARP2_REGIONAL_SR.md`).
- 9F : manifeste de run (`run_manifest.py`, `run-manifest.example.json`) et registre de statuts des méthodes (`method-status.json`) ; le plan met de côté les méthodes écartées, exige un opt-in pour les expérimentales, ne lance aucune inférence et garde les quatre drapeaux de qualification à faux (voir `generation/sharp2/RUN_MANIFEST.md`).
- 9F/9H : conteneur UV0 HD (`uv0_container.py`, repère brut/orienté explicite, couches jamais fusionnées) et contrat UV1 (`uv1_contract.py`, digests de topologie/UV, compatibilité stricte, aller-retour face↔UV) ; cohérence combinatoire seulement, aucun template réel audité.
- 9F : exécuteur du plan (`run_plan.py`, workers génériques `generation/sharp2/workers/`) : essai à blanc par défaut, GPU seulement avec `--execute --allow-gpu`, couches dérivées tracées avec rapport sans chemin ; Kandinsky devient un agrandisseur au choix de l'utilisateur (créativité 4 par défaut, expérimental, opt-in).
- Direct GS : option `--max-stretch` (défaut 4, inchangé) pour le plafond d'étirement des empreintes en échantillonnage surface / surface-native. Un plafond plus haut réduit les fissures aux angles rasants mais peut créer des traînées dans les zones non observées ; aucune qualification géométrique ni vue indépendante.
