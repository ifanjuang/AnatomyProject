# Roadmap

## Socle 9E (pré-release, qualification ouverte)
- Reprendre Sharp2 à la base Windows 500b62d + cinq correctifs de qualification et les six outils existants. Historique Dev1–Dev14.23 et 7G–9E dans les notes historiques du moteur.
- Importer Splatviewer UE à 0c547914, le Human Asset Baker, les outils de physique/renderer, leurs tests et CI. Conserver les chemins existants.
- T1 précision 1B/5B BF16/FP16/FP32, supports de rendu identiques, ortho et photo ; T2 caméra/rigide/similitude sans déformer ; T3 normales directes et robustes, recadrages multirésolution ; T4 fusion multibande et ARAP local si justifié ; T5 transport GS puis binding anatomique réel.
- R0 SHARP immuable, diagnostics A0/A1/A2, B0/B1/B2/D0 ; B2 et grade A2 non autoritaires. FP32 visuellement encourageant sur un seul pilote. Garder F_ready=false.
- UE : source PLY, asset folder/sequence, UI desktop/VR, XR navigation et auto-facing, cache/streaming/fences, qualification matériaux/physique/bindings/LOD. CPU de l'ancien repo ne vaut pas compilation UE5.9 ou essai Quest.
- Réunir les contrats de provenance et d'échelle sans casser les formats existants : PLY, asset.json, .sapp, .sphys, bindings et identités. Auditer doublons Sharp2/Baker avant toute mutualisation.

## Après 9E (périmètre réservé)
9F multi-photo et pose/expression/identité ; 9G UV0/UV1/UV2 et atlas HD UDIM ; 9H complétion des surfaces invisibles ; 9I densification et nouveaux GS ; 9J raccord et rendu ; 9K intégration UE/VR/physique. Ne pas implémenter ni importer 9F dans le socle actuel.

## Versions
Une seule arborescence. Tag proposé après import vérifié : v0.1.0-9e.1 (pré-release, pas qualification anatomique). Publier changelog et provenance dans GitHub Releases. Les versions historiques restent des notes et références Git, pas des copies du code.

## Registre de reprise des travaux parallèles (documentation uniquement)
La [convergence Sharp2 Surface Analysis et Identity](docs/research/SHARP2_INTEGRATION_PLAN.md) relie les numéros historiques 9F.0–9F.11/9G–10E à cette roadmap sans la remplacer. Consulter le [registre des recherches et décisions](docs/research/SHARP2_RESEARCH_AND_DECISIONS.md), le [dossier technique de reprise](docs/research/SHARP2_SURFACE_ANALYSIS_HANDOFF.md) et la [provenance de l'archive](docs/research/SHARP2_RESEARCH_PROVENANCE.json). Aucun code 9F ni comportement 9E n'est modifié; F_ready reste false.

## Décision multi-source avant 9F
Voir [caméra et reconstruction multi-source](docs/9E_CAMERA_AND_MULTISOURCE.md). Priorité T2 : comparer K et recalage rigide avant de confondre changement de projection et amélioration morphologique. Génération directe et fusion adaptative à qualifier après diagnostics ; aucun nouveau GS ni activation 9F dans cette PR.

## Génération native indépendante (qualification 9E)
[Première implémentation SAPIENS XYZ / DP2 Z+K](docs/9E_NATIVE_MULTISOURCE.md) : noyau partagé, export PLY autonome depuis preuves existantes, appariement UV diagnostique. SHARP, SAPIENS, DP2/MoGe sont des candidats selon région et scène ; le choix hybride est une phase distincte, pas une activation 9F. Réutiliser le plan de convergence sans imposer SHARP comme entrée.
