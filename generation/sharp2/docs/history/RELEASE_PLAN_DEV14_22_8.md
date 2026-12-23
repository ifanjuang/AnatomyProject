# Sharp2 — plan de validation courant

Version : **0.3.0-dev14.22.8 — Upstream Audit (CPU tests, CUDA unverified)**.

Le plan historique ci-dessous reste applicable. La priorité propre à cette version est [DEV14_22_8_UPSTREAM_AUDIT](DEV14_22_8_UPSTREAM_AUDIT.md) : valider la migration isolée, puis exploiter le raster sparse et optimiser la géométrie locale.

## Priorité immédiate

1. Valider sur RTX 4090 les trois chemins single-view avec la même image et une focale connue : SHARP Native, DP2 Direct GS, SHARP+DP2.
2. Contrôler dans `geometry_checks` l'offset d'injection SHARP+DP2 : il doit être suffisamment uniforme pour autoriser une correction de similarité unique.
3. Vérifier une distance physique connue après correction et après éventuelle `scene scale` calibrée.
4. Vérifier que le worker CUDA est terminé avant le chargement du nouveau GS, puis que le snapshot précédent est masqué sans perte de rollback.
5. Tester le few-view sur 2 / 3 / 4 / 6 vues réelles : VGGT-Ω seul, puis RoMa-Ω, puis BA uniquement quand le graphe possède une redondance suffisante.
6. Comparer dans LichtFeld : initialisation aléatoire vs seed `points3D.ply` VGGT-Ω, sans concaténation naïve de PLY.

## Critères de sécurité géométrique

- aucune focale fictive pour SHARP Native;
- focale redimensionnée avec l'image;
- scene scale jamais appliquée à la focale;
- DP2 interprété comme Z caméra métrique;
- correction SHARP+DP2 uniforme sur positions **et** tailles;
- BA few-view sans raffinement intrinsics par défaut et rejeté s'il dégrade la reprojection;
- ancien GS conservé si un nouveau calcul/import échoue.

## Critères avant 1.0

Windows + RTX 4090 + LichtFeld validés sur scènes architecturales réelles, métrique contrôlé, mémoire GPU mesurée, few-view robuste, exports rechargeables, logs complets et rollback testés. Aucun résultat synthétique ne devient automatiquement vérité géométrique.


## Dev11.5 — SplatReg guarded refinement / REFINE final candidate

- SplatReg is pinned and installed in the external worker. It refines only an already accepted DP2+RoMa metric edge.
- Default transform is SE(3); Sim(3) is explicit and guarded against metric-scale drift.
- SplatReg output must pass convergence, ambiguity, covariance, small-correction and held-out geometry gates.
- An executed SplatReg rejection vetoes the pair; a missing/unavailable SplatReg run leaves the RoMa decision unchanged.
- REFINE is pinned but not installed as a package; the upstream script is invoked only after LichtFeld training through `refine_prune_adapter.py`.
- The REFINE adapter restores non-vertex PLY elements and publishes a candidate requiring render QA before snapshot promotion.
- CPU regression in the packaging environment: 220 passed, 2 REFINE PLY adapter tests skipped only because the control container cannot install `plyfile`; worker validation now explicitly requires `plyfile`, which is already declared by pinned ml-sharp.
