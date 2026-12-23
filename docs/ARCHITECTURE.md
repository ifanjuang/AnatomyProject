# Architecture du monorepo

## Arbre cible (un seul état courant)

```text
AnatomyProject/
  generation/sharp2/          # moteur Python, plugin LichtFeld, CLI, GUI, worker, tests, historique
    contracts/                # contrats source actuels et fixture synthétique
    viewer_exchange/          # adaptateur autonome historique
    ue_exchange/              # échanges UE
    docs/history/             # historique technique conservé, pas copies du moteur
  tools/
    9e/                      # qualification pointmaps, précision, alignement, ortho
    9f/                       # analyse des surfaces natives
    atelier_3d/               # atelier local : photos vers tête et corps 3D (prototype)
    head_eyes/  head_body/    # modules génériques testés : yeux, menton, raccord
    sapiens_physics_baker/    # préparation Human Asset, .sapp/.sphys, UI/CLI, workers
    unreal/                  # build/package/audit, physics et patches renderers
  projects/Splatviewer_UE/   # .uproject, Source, Config, Shaders, Plugins
  tests/fixtures/            # générateurs de fixtures UE
  .github/workflows/         # CI CPU et format, pas qualification GPU
  dependencies/              # manifeste de sources et provenance
  docs/                      # décisions, recherche, rapports agrégés, historique importé
  AGENTS.md
  ROADMAP.md
  CHANGELOG.md
```

Pourquoi ces chemins : PrepareRenderer.ps1 et les tests Unreal résolvent le projet par `tools/unreal/../../projects/Splatviewer_UE`; la CI et le bridge baker attendent `tools/sapiens_physics_baker`. Sharp2 utilise beaucoup d'imports locaux : conserver son dossier en bloc plutôt que déplacer ses centaines de modules. Le premier import n'est pas une refactorisation. Les répertoires sont des composants fonctionnels, pas des versions. Les documentations historiques restent du texte, pas des moteurs dupliqués.

## Flux

Photo/vidéo/PLY -> Sharp2 (R0 GS natif + evidence scellée) -> surface morphologique expérimentale et qualification -> préparation Human Asset (échelle, appearance, proxy/binding physique optionnels) -> asset folder + PLY + sidecars -> UE5 (desktop/VR). Aucun passage n'implique de validation automatique.

Frontières : caméra OpenCV et unités explicites côté génération ; conversion UE unique et testée ; conserver XYZ, covariances, opacités, couleurs/SH, source row et hashes. Apparence et physique séparées ; Ngeom/Nsapiens/Nphys/Ndetail distinctes ; unlit/source prioritaire. Les caches et assets sont locaux et immuables par révision. La géométrie inférée ne remplace jamais silencieusement l'observation. Les dépendances modèles et SDK ne résident pas dans Git.

## Préparation et viewer
Le baker contient déjà orchestration, workers Sapiens/DP2/SHARP/Marigold, SAM3D/MHR, observed geometry, fusion, scale lock, appearance/runtime pack et interface Windows. Le code de physique UE contient XPBD, proxy, calibration, NeDO/Newton candidats, correspondance et compilation de bindings, LOD, streaming et cache. Conserver ces travaux et leurs ADR, tests et docs. Éviter un deuxième moteur de génération dans le baker ; identifier les contrats communs et mutualiser après qualification, pas à l'import.

Le renderer Guwinston est préparé depuis un commit épinglé avec les patches locaux ; OpenSplat4D et NanoGS restent des candidats. Ne pas vendoriser le moteur Epic ni des binaires. Unity historique est conservé dans son ancien dépôt, pas intégré à ce socle actif UE5. StableSplat privé reste une référence externe temporelle ; son code privé complet n'est pas republié par défaut.

## Recherches à conserver
Les notes Sharp2 incluent l'historique des modèles, le solveur Screened Poisson/multigrille, fusion multibande, transport par Jacobien/cubature, protections de relief, densification, optimisation locale, SH rotation, vue multiple, canonical binding, UV/UDIM, qualification faciale et revue de sources. Les notes Unreal et Baker complètent les recherches physique, rendu, streaming, UX/XR et matériaux. Lire ces sources avant d'écrire de nouveaux algorithmes.

## Décisions d'intégration
Pas de dossiers dev14/9E/9F de code dupliqué. Garder les références d'origine dans dependencies et les tags Git. Les nouveaux développements se font ici après import. Les anciens repos ne sont pas modifiés par la migration. Ne pas considérer les anciens résultats CPU comme une qualification de l'ensemble monorepo.
