# Roadmap

## Socle 9E (pré-release, qualification ouverte)
- Reprendre Sharp2 à la base Windows 500b62d + cinq correctifs de qualification et les six outils existants. Historique Dev1–Dev14.23 et 7G–9E dans les notes historiques du moteur.
- Importer Splatviewer UE à 0c547914, le Human Asset Baker, les outils de physique/renderer, leurs tests et CI. Conserver les chemins existants.
- T1 précision 1B/5B BF16/FP16/FP32, supports de rendu identiques, ortho et photo ; T2 caméra/rigide/similitude sans déformer ; T3 normales directes et robustes, recadrages multirésolution ; T4 fusion multibande et ARAP local si justifié ; T5 transport GS puis binding anatomique réel.
- R0 SHARP immuable, diagnostics A0/A1/A2, B0/B1/B2/D0 ; B2 et grade A2 non autoritaires. FP32 visuellement encourageant sur un seul pilote. Garder F_ready=false.
- UE : source PLY, asset folder/sequence, UI desktop/VR, XR navigation et auto-facing, cache/streaming/fences, qualification matériaux/physique/bindings/LOD. CPU de l'ancien repo ne vaut pas compilation UE5.9 ou essai Quest.
- Réunir les contrats de provenance et d'échelle sans casser les formats existants : PLY, asset.json, .sapp, .sphys, bindings et identités. Auditer doublons Sharp2/Baker avant toute mutualisation.

## Roadmap officielle révisée — atlas avant fusion (11 décembre 2026)

- **9E — Géométrie native et qualification multi-source.** SHARP, SAPIENS XYZ, DP2 Z+K et comparateurs conservatifs ; bilan et portes dans [9E_CLOSURE.md](docs/9E_CLOSURE.md). Le socle natif est opérationnel sur un pilote, pas la qualification anatomique complète.
- **9F — Surface Analysis et fidélité HD.** Résolution effective, RGB original, normales directes et de détail, inférences locales et recadrages avec caméra explicite, covariances/empreintes et densité utile. Structure d'observations sparse en UV0 dès le départ. Séparer résolution du réseau, raster HD, densité GS et résolution de rendu. Comparaisons à XYZ fixes avant déplacements ; préserver Ngeom/Nsapiens/Ndetail/Nphys séparément. Améliorer le monoculaire sans dépendre de l'identité multivue. Portage des prototypes historiques 9F.0–9F.11 ; les améliorations de représentation observée sont distinctes de la complétion invisible.
- **9G — Anatomie canonique personnalisée.** Correspondances face/corps, topologie, poses/expressions et UV1 ; réutiliser RDF, Pixel3DMM, MHR/SAM3D et les bindings 9E uniquement après qualification réelle. Ne pas imposer un gabarit à la morphologie fiable.
- **9H — Atlas HD avant fusion.** Construire UV0 par capture, UV1 anatomique et UV2 personnalisé (charts, UDIM, stockage sparse, mips et gutters, mapping réversible). Projeter les observations monoculaires et tester le bake, les coutures et les repères tangents. Atlas partiel initial, aucune complétion implicite. Structure conçue pour plusieurs observations par cellule et par fréquence ; l'atlas final pourra évoluer sans changer l'identité canonique.
- **9I — Fusion multiphoto.** Calibration/pose/expression/éclairage/tenue par capture ; fusion de géométrie dans l'espace anatomique 3D et de RGB/normales dans les atlas correspondants, non simple moyenne 2D. Sélection locale par visibilité, incidence, résolution, netteté et confiance. Conserver les meilleures hautes fréquences, provenance et vrais holdouts. Itérer la géométrie et les projections en versionnant les correspondances ; ne pas supposer que le premier atlas est définitif.
- **9J — Complétion des surfaces invisibles et matériaux.** Autres observations d'abord, priors et textures génériques licenciées ensuite, correction colorimétrique robuste, provenance distincte ; pas de substitution du RGB observé ni de détails identitaires inventés.
- **9K — Génération/densification adaptative des GS.** Positions, covariances, offsets, couches, budget et bindings multifaces qualifiés ; nouveaux GS uniquement sur supports autorisés. Les tests de densité utile sur surface observée peuvent débuter en 9F.
- **9L — Raccord et optimisation globale.** Préserver les ancrages observés, optimisation progressive des nouveaux GS, transition et rollback local ; non-régression cumulative.
- **9M — Intégration UE5/VR/physique.** Contrats, matériaux, streaming, LOD, identité des GS, simulation et qualification native. Maintenance UE indépendante possible à chaque phase.

La progression de développement peut se chevaucher, mais aucune fusion géométrique ou publication anatomique ne contourne une porte de qualification. Les noms historiques sont conservés comme références, non comme dossiers de versions. Aucune implémentation 9F n'est activée par cette révision documentaire.

## Anatomie et biomécanique (proposition, 25 décembre 2026)
[Plan documentaire](docs/research/BIOMECHANICS_ANATOMY_PLAN.md) rattaché à 9G et 9M : détail anatomique ANAT-1 à 3, simulation S0 à S7, étapes BIO-1 à BIO-8, première étape proposée le découpage du torse. Aucune activation ni qualification nouvelle.

## Atelier 3D et viewer UE5

L’Atelier suit le parcours Photos → Résultat → Export. Le premier jalon desktop UE5 est la comparaison photo/3D avec caméra appariée, modes A/B et rendu Unlit de référence. La simulation Newton est étudiée pour le rejeu hors ligne d’un proxy déformable. [Interface de l’Atelier](docs/ATELIER_3D_UI.md) · [Intégration Newton](tools/unreal/physics/NewtonUE.md)

## Versions
Une seule arborescence. Tag existant v0.1.0-9e.1 (pré-release, pas qualification anatomique) : conserver immuable. Une nouvelle release 9E ne sera créée qu'après bilan des essais restants. Publier changelog et provenance dans GitHub Releases. Les versions historiques restent des notes et références Git, pas des copies du code.

## Registre de reprise des travaux parallèles (documentation uniquement)
La [convergence Sharp2 Surface Analysis et Identity](docs/research/SHARP2_INTEGRATION_PLAN.md) relie les numéros historiques 9F.0–9F.11/9G–10E à cette roadmap sans la remplacer. Consulter le [registre des recherches et décisions](docs/research/SHARP2_RESEARCH_AND_DECISIONS.md), le [dossier technique de reprise](docs/research/SHARP2_SURFACE_ANALYSIS_HANDOFF.md) et la [provenance de l'archive](docs/research/SHARP2_RESEARCH_PROVENANCE.json). Aucun code 9F ni comportement 9E n'est modifié; F_ready reste false.

## Décision multi-source avant 9F
Voir [caméra et reconstruction multi-source](docs/9E_CAMERA_AND_MULTISOURCE.md). Priorité T2 : comparer K et recalage rigide avant de confondre changement de projection et amélioration morphologique. Génération directe et fusion adaptative à qualifier après diagnostics ; aucun nouveau GS ni activation 9F dans cette PR.

## Génération native indépendante (qualification 9E)
[Première implémentation SAPIENS XYZ / DP2 Z+K](docs/9E_NATIVE_MULTISOURCE.md) : noyau partagé, export PLY autonome depuis preuves existantes, appariement UV diagnostique. SHARP, SAPIENS, DP2/MoGe sont des candidats selon région et scène ; le choix hybride est une phase distincte, pas une activation 9F. Réutiliser le plan de convergence sans imposer SHARP comme entrée.
