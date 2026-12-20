# Newton pour le viewer UE5

Newton est un candidat facultatif pour simuler un proxy déformable, par exemple lors d’un contact local avec les tissus. La première intégration proposée est un worker Python/Warp externe sous Windows, avec un rejeu hors ligne dans Unreal. Le viewer UE reste responsable de l’affichage du maillage et des splats. La comparaison photo/3D et le rendu Unlit sont utilisables indépendamment du solveur. [Spécification de l’Atelier 3D](../../../docs/ATELIER_3D_UI.md)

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

## Chemin d’intégration

1. **Qualifier le worker Windows.** Utiliser un environnement isolé et relever versions, pilote et GPU. Lancer `qualify_environment.py newton`, puis le même cas XPBD/Newton et la même trajectoire de capsule. Comparer les erreurs d’ancrage, la pénétration de la sonde, les inversions de tétraèdres et le comportement pendant le retrait. Les lois constitutives diffèrent. Comparer les grandeurs observables et utiliser les mesures de temps de bout en bout pour estimer un budget interactif. [Cas commun](NeDO.md#native-newton-reference-and-additional-loading-protocols)
2. **Rejouer les déplacements dans UE5.** Vérifier le fichier d’asset, la topologie, l’ordre des nœuds, les unités et le repère du proxy associé avant de lire une séquence de positions datées. Utiliser les bindings préparés pour transporter les positions et les covariances des splats. Conserver la pose initiale du squelette et les ancres de repos. Les conteneurs `.sapp` et `.sphys` décrivent les données de l’asset. Les NPZ diagnostics des runners restent des sorties scientifiques côté worker. Le format ou le pont de rejeu doit être validé avant son raccord au lecteur. [Format runtime](../../../projects/Splatviewer_UE/SapiensPhysicsRuntimeFormat.md) · [Transport de surface](SurfaceBridge.md)
3. **Évaluer le direct après le rejeu.** Essayer un proxy local de taille bornée à pas fixe, avec résultats horodatés. Mesurer les copies CPU/GPU, la synchronisation, la latence et le temps de rendu sur la RTX 4090, puis vérifier le comportement lorsque le worker s’arrête ou produit une image invalide. Le viewer conserve alors le dernier état valide ou revient à l’asset au repos. Qualifier séparément la stéréo et le matériel cible avant d’activer des contacts XR.

L’objectif du premier essai est un contact simple, stable et reproductible sur un proxy. Les matériaux corporels, la déformation des splats et le maintien visuel du raccord tête-corps nécessitent ensuite des essais sur un asset qualifié.
