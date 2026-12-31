# Documentation

Points d’entrée : [architecture](ARCHITECTURE.md) · [clôture et portes 9E](9E_CLOSURE.md) · [roadmap](../ROADMAP.md) · [suivi des chantiers](SUIVI.md) · [import initial](IMPORT.md)

## Vue d’ensemble

- [Méthodes : entrées, sorties, limites, mesures et correctifs](METHODES.md)
- [MOTEURS.md](MOTEURS.md) — par moteur : entrées, sorties, variantes, réglages et presets
- [ESSAIS_LOCAUX.md](ESSAIS_LOCAUX.md) — protocole d’essai sur le poste : installation et lancement des moteurs
- [BANC.md](BANC.md) — comparer les têtes des moteurs sur une photo témoin

## 9E : géométrie et multi-source

- [9E — Caméra et comparaison multi-source](9E_CAMERA_AND_MULTISOURCE.md)
- [9E — Bilan de clôture et portes restantes (11 décembre 2026)](9E_CLOSURE.md)
- [Sharp2 — 9E geometry qualification and handoff (2026-12-11)](9E_GEOMETRY_HANDOFF.md)
- [Reconstruction multi-source — première génération directe native](9E_NATIVE_MULTISOURCE.md)
- [Native surface normal refinement (9E, experimental)](9E_NATIVE_NORMAL_REFINEMENT.md)
- [Native surface audit — 9E](9E_NATIVE_SURFACE_AUDIT.md)

## 9F : surface et détail

- [9F — Directional frequency evidence (experimental CPU reference)](9F_FREQUENCY_EVIDENCE.md)
- [9F.8b — Gaussian resolution and tangent diagnostics](9F_GAUSSIAN_RESOLUTION.md)
- [9F — Yeux de la tête : contour, coin interne, iris, contrôle](9F_HEAD_EYES.md)
- [9F — Splats de tête : peau sur maillage, juge de profondeur, rideaux](9F_HEAD_SPLATS.md)
- [9F — Worker tête FLAME (expérimental)](9F_HEAD_WORKER.md)
- [9F — Native candidate diagnostic adapter](9F_NATIVE_ADAPTER.md)
- [Campagne de qualification locale — 15 décembre 2026](9F_TEST_CAMPAIGN_2026-12-15.md)

## 9G et interface

- [9G / 9H — TOPOS, MetaHuman et atlas observés (opt-in)](9G_METAHUMAN_UV.md)
- [9G — Passage en MetaHuman UE 5.9 : essais à faire](9G_METAHUMAN_ESSAIS.md)
- [Atelier 3D — décisions d’interface](ATELIER_3D_UI.md)
- [Essai sur le poste — aperçu PBR](ESSAIS_APERCU_PBR.md)
- [GNM : ce qui est intégré](GNM.md)

## Recherche et décisions

- [Détail anatomique par région — audit des dépôts](research/ANATOMY_REGION_REUSE.md)
- [Anatomie et biomécanique — plan, niveaux et recherches](research/BIOMECHANICS_ANATOMY_PLAN.md)
- [Tolérances et sécurité de simulation](research/SIMULATION_TOLERANCES.md)
- [Données biomécaniques — catalogue, droits et pilotes](../tools/unreal/physics/BiomechanicsDatasets.md)
- [Sharp2 — complément de revue HD, identité incrémentale et densification](research/SHARP2_HD_IDENTITY_REVIEW_2026-12-14.md)
- [Sharp2 — plan de convergence des recherches et du socle Surface Analysis](research/SHARP2_INTEGRATION_PLAN.md)
- [9F — Super-résolution régionale optionnelle](research/SHARP2_REGIONAL_SR.md)
- [Sharp2 — état de l'art, analyses et registre des décisions R&D](research/SHARP2_RESEARCH_AND_DECISIONS.md)
- [Sharp2 / AnatomyProject — revue ciblée du 14 décembre 2026](research/SHARP2_REVIEW_2026-12-14.md)
- [Sharp2 — archive du socle Surface Analysis (9F.0–9F.7 historique) et spécifications](research/SHARP2_SURFACE_ANALYSIS_HANDOFF.md)

## Ailleurs dans le dépôt

- [Historique Sharp2](../generation/sharp2/docs/history/README.md)
- [Viewer Unreal](../projects/Splatviewer_UE/README.md)
- [Documents d’origine du viewer importé](upstream/splatviewer/README.md)
- Physique et renderer : notes dans [`tools/unreal/physics/`](../tools/unreal/physics)
- [Human Asset Baker](../tools/sapiens_physics_baker/README.md)
- [Splats multi-vues : vidéo, photos, 360](../tools/splats_multivues/README.md)
