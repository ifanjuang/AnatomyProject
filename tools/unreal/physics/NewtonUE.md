# Newton pour le viewer UE5

Newton est un candidat facultatif pour simuler un proxy déformable, par exemple lors d’un contact local avec les tissus. La première intégration proposée est un worker Python/Warp externe sous Windows, avec un rejeu hors ligne dans Unreal. Le viewer UE reste responsable de l’affichage du maillage et des splats. La comparaison photo/3D et le rendu Unlit sont utilisables indépendamment du solveur. [Spécification de l’Atelier 3D](../../../docs/ATELIER_3D_UI.md)

## Raccord aux recherches anatomiques

| Résultat de la reconstruction | Rôle pour la simulation |
|---|---|
| **Tête ajustée avec GNM ou Pixel3DMM/FLAME** | Versionner la forme choisie et son raccord au cou. Valider la forme par région et sur photo de contrôle avant de préparer la simulation. Les yeux, paupières, cils, sourcils, cheveux et dents gardent leurs propres couches et associations. |
| **Corps structuré avec SAM 3D Body / MHR** | Fournir squelette, pose initiale, régions et support interne pour construire le proxy volumétrique. Utiliser le même Scale Lock et les mêmes unités pour le proxy, la sonde et l’asset visible. Une révision du corps ou de l’échelle invalide les caches physiques associés. |
| **Surface visible, splats et textures** | Garder les formes et l’apparence de référence. Transférer le déplacement des éléments admis par des correspondances vérifiées, avec identité source, région et décalage de repos. Les vêtements et les cheveux gardent leur propre géométrie et leurs propres associations. Un volume inféré peut servir de support hors champ et garde son statut inféré. |

[Essais de tête](../../../docs/9F_HEAD_SPLATS.md) · [Correspondance tête/corps et UV](../../../docs/9G_METAHUMAN_UV.md) · [Contrat entre apparence et corps structuré](../../sapiens_physics_baker/docs/ADR-003-observed-visual-structural-body.md) · [Contrat d’échelle](../../sapiens_physics_baker/docs/ADR-002-automatic-scale-resolution.md)

Le proxy utilise un squelette cinématique dans la pose de départ. Fixer les ancrages réellement rigides et laisser les attaches des tissus souples se déformer. Pour un premier essai, employer un volume tétraédrique local et des paramètres mécaniques isotropes explicites. Le champ `tissue_field.py` contient des profils illustratifs de muscle, graisse et peau. L’épaisseur, la raideur et l’anisotropie propres au sujet restent à établir. L’albédo, les normales de détail et le SSS servent au rendu. [Ancrages](fixed_skeleton.py) · [Profils de tissus](tissue_field.py)

Dans le viewer, appliquer la déformation aux positions, orientations et covariances selon la correspondance validée. Utiliser les normales géométriques ou de contact pour la mécanique et conserver la provenance des textures pour le rendu. Tester une image au repos et un déplacement rigide connu avant le contact. Une association ambiguë ou hors de sa région garde la géométrie de référence. Le passage MetaHuman reste un choix de rig et d’export, après qualification du transfert. [Liaison volumétrique](tet_bridge.py) · [Liaison de surface](SurfaceBridge.md)

**Premier pilote proposé sur un sujet réel.** Après la capsule synthétique, choisir une région visible et bien appariée, par exemple un avant-bras découvert. Rejouer une pression légère puis un relâchement sur le proxy avec les mêmes ancres et la même trajectoire pour Newton et la référence XPBD. Vérifier la déformation localisée, l’absence d’inversion des tétraèdres, la dérive des zones voisines et le retour vers la forme de référence. Comparer les maillages et les splats dans UE, à caméra fixe, en Unlit et en argile. Le raccord tête-corps fait ensuite l’objet d’un essai dédié au cou. Une mesure indépendante sous sollicitation reste nécessaire pour évaluer la fidélité mécanique du sujet.

Newton peut fournir un benchmark externe et des séquences à rejouer. Chaos Flesh reste le candidat Unreal natif prévu par la feuille de route, avec le même corps structuré et les mêmes contrats de correspondance. [Feuille de route Chaos Flesh](../../sapiens_physics_baker/docs/CHAOS_FLESH_ROADMAP.md)

## Code réutilisable

- `newton_case_runner.py` exécute le solveur VBD sur le même volume synthétique que la référence XPBD, avec ancres prescrites et sans contact. Les scénarios partagés couvrent compression, cisaillement, flexion et retour des ancres.
- `newton_xr_press.py` ajoute une sphère ou une capsule cinématique et mesure le contact sur un volume synthétique. Le premier essai utilise le contact particule-forme sans friction, auto-contact ou DAT. Le nombre de candidats au contact et la pénétration mesurée ne constituent pas une mesure de force.
- Les deux runners et `requirements-newton-candidate.txt` ciblent Newton **1.8.0** et Warp **1.20.0**. Newton **1.9.0** est publié et reste à évaluer avec une qualification séparée. Le code Newton est sous Apache-2.0. Pour une redistribution, inventorier également les avis et les licences des dépendances du paquet livré. [Version 1.8.0](https://github.com/newton-physics/newton/releases/tag/v1.8.0) · [Version 1.9.0](https://github.com/newton-physics/newton/releases/tag/v1.9.0) · [Licence](https://github.com/newton-physics/newton/blob/v1.9.0/LICENSE.md)

## Vérification CPU sur données synthétiques

Linux x64, Python 3.12.14, Newton 1.8.0, Warp 1.20.0. Pour les deux essais, les runners Newton ont été exécutés avec `--device cpu`. Le premier lancement de la capsule a échoué à l’initialisation parce que le runner fournissait à la fois `soft_contact_gap` et son alias obsolète. La relance réussit avec `soft_contact_gap` seul.

| Cas | Résultat |
|---|---|
| Cisaillement sans contact | Newton et XPBD terminent 120 pas sur la même grille et avec les mêmes ancres et 30 itérations chacun. Écart RMS de trajectoire des nœuds libres de 0,452 mm. Le déterminant minimal de déformation est 0,941 avec Newton et 0,957 avec XPBD. |
| Capsule cinématique | Newton et XPBD terminent 120 pas sur la grille à 4 cellules par axe. Le déterminant minimal de déformation est 0,893 avec Newton et 0,908 avec XPBD. Pénétration maximale relevée par chaque diagnostic de 0,125 mm et 2,957 mm respectivement. Les mesures de pénétration et les budgets d’itérations diffèrent entre les deux runners. |

Ces nombres décrivent le volume synthétique et ses réglages. La validation de tissus humains, l’exécution CUDA, la compilation UE5.9 et le rejeu dans le viewer restent des étapes à réaliser.

## Contact local avec articulations figées

Le runner régional travaille dans la pose de départ. Le fichier `gs.nedo_tet_case.v1` doit fournir le volume déjà tétraédrique en mètres, repère direct Y vers le haut, ses régions par élément, ses matériaux et ses ancrages. La pose initiale doit être identique au repos fourni, avec des vitesses nulles et des cibles d’ancrage constantes. Pour la région choisie, un nœud partagé avec une autre région reste figé. La sonde suit l’axe Y depuis le point de surface indiqué dans ce même repère. Le diagnostic exige au moins un candidat au contact sur un nœud mobile et vérifie la dérive des points fixes à chaque pas.

Depuis la racine du dépôt, avec l’environnement Newton isolé et un répertoire de sortie neuf.

```powershell
python tools/unreal/physics/newton_xr_press.py --device cpu --probe capsule --region 1 --out contact-region-test
python tools/unreal/physics/newton_xr_press.py --device cpu --probe capsule --case proxy-pose.npz --region 1 --contact-point 0.045 0.06 0.03 --out contact-proxy
```

Le premier appel utilise deux zones synthétiques. Pour le second, les coordonnées sont celles du cas de vérification. Pour un autre proxy, utiliser son ID de région et son point de surface. Le Baker fournit les enveloppes et les régions MHR. La préparation d’un volume tétraédrique compatible et de ses ancrages reste nécessaire pour un sujet réel.

Sur CPU, le proxy synthétique chargé par fichier à deux régions et deux raideurs termine **120 pas**. Le déplacement maximal est de **5,02 mm** dans la zone mobile. La dérive des nœuds figés, y compris ceux de la zone voisine, est inférieure à **3 nm**. Le même essai avec une plaque superficielle figée termine la trajectoire mais échoue au contrôle de contact sur nœud mobile. Les sorties `press.npz` et `report.json` restent des diagnostics hors ligne.

## Chemin d’intégration

1. **Qualifier le worker Windows.** Utiliser un environnement isolé et relever versions, pilote et GPU. Lancer `qualify_environment.py newton`, puis le même cas XPBD/Newton et la même trajectoire de capsule. Comparer les erreurs d’ancrage, la pénétration de la sonde, les inversions de tétraèdres et le comportement pendant le retrait. Les lois constitutives diffèrent. Comparer les grandeurs observables et utiliser les mesures de temps de bout en bout pour estimer un budget interactif. [Cas commun](NeDO.md#native-newton-reference-and-additional-loading-protocols)
2. **Rejouer les déplacements dans UE5.** Vérifier le fichier d’asset, la topologie, l’ordre des nœuds, les unités et le repère du proxy associé avant de lire une séquence de positions datées. Utiliser les bindings préparés pour transporter les positions et les covariances des splats. Conserver la pose initiale du squelette et les ancres de repos. Les conteneurs `.sapp` et `.sphys` décrivent les données de l’asset. Les NPZ diagnostics des runners restent des sorties scientifiques côté worker. Le format ou le pont de rejeu doit être validé avant son raccord au lecteur. [Format runtime](../../../projects/Splatviewer_UE/SapiensPhysicsRuntimeFormat.md) · [Transport de surface](SurfaceBridge.md)
3. **Évaluer le direct après le rejeu.** Essayer un proxy local de taille bornée à pas fixe, avec résultats horodatés. Mesurer les copies CPU/GPU, la synchronisation, la latence et le temps de rendu sur la RTX 4090, puis vérifier le comportement lorsque le worker s’arrête ou produit une image invalide. Le viewer conserve alors le dernier état valide ou revient à l’asset au repos. Qualifier séparément la stéréo et le matériel cible avant d’activer des contacts XR.

L’objectif du premier essai est un contact simple, stable et reproductible sur un proxy. Les matériaux corporels, la déformation des splats et le maintien visuel du raccord tête-corps nécessitent ensuite des essais sur un asset qualifié.
