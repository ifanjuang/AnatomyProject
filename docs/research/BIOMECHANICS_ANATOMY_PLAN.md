# Anatomie et biomécanique — plan de recherche et intégration UE5.9

Statut : proposition documentaire, 25 décembre 2026. Aucun nouveau solveur ni résultat humain qualifié. Complète [audit régional](ANATOMY_REGION_REUSE.md), [protocole Bath](../../tools/unreal/physics/BiomechanicsDatasets.md), [Newton](../../tools/unreal/physics/NewtonUE.md), [pilote Flesh](../../tools/unreal/physics/FleshAnatomyPilot.md) et [roadmap Chaos Flesh](../../tools/sapiens_physics_baker/docs/CHAOS_FLESH_ROADMAP.md). Les références ci-dessous sont des candidats à inventorier, pas une nouvelle vérification indépendante des publications, téléchargements ou licences.

## Catalogue de données et recherches

| Source | Nature et apport | Limite / action |
|---|---|---|
| [Bath BATH-01341](https://researchdata.bath.ac.uk/1341/) | C3D, marqueurs, forces au sol, marche/course | Vérifier métadonnées, unités, synchronisation, attribution des forces, nombre de foulées utilisables; pas de déplacement dense des tissus |
| [AddBiomechanics](https://addbiomechanics.org/) | Cinématique et dynamique inverse | Vérifier provenance, résidus, recouvrement des sujets et droits par source |
| [OpenSim](https://opensim.stanford.edu/) / [Rajagopal](https://github.com/opensim-org/opensim-models/tree/d9b05d470b1a481c222372c85b75772faf8f7792/Models/Rajagopal) | Modèles musculosquelettiques, attaches, moments, activation estimée | Adapter échelle, axes et conventions; activation non mesurée |
| [MyoSuite](https://github.com/MyoHub/myosuite) | Modèles et contrôle musculaire | Comparateur, pas vérité anatomique individuelle |
| [Dyna](https://dyna.is.tue.mpg.de/) | Déformations superficielles dynamiques | Accès, licence, correspondance temporelle; pas de forces synchronisées présumées |
| [AMASS](https://amass.is.tue.mpg.de/) | Diversité de mouvements | Pas de forces mesurées présumées; droits par collection |
| [SKEL](https://github.com/MarilynKeller/SKEL), [OSSO](https://osso.is.tue.mpg.de/) | Priors osseux et articulaires | Vérifier compatibilité et droits des modèles |
| [HIT](https://github.com/MarilynKeller/HIT) | Estimation des tissus à partir de SMPL | Incertitude des compartiments; vérifier poids et données |
| [Z-Anatomy](https://github.com/Z-Anatomy/Models-of-human-anatomy) / BodyParts3D | Atlas nommé, muscles et rapports anatomiques | Vérifier attribution et licence de chaque asset |
| [MHR](https://github.com/facebookresearch/MHR), [SAM 3D Body](https://github.com/facebookresearch/sam-3d-body), [SAPIENS2](https://github.com/facebookresearch/sapiens2) | Rig, surface, segmentation | Réutiliser Baker; segmentation torse trop grossière |
| [Anny](https://github.com/naver/anny), [SOMA-X](https://github.com/NVlabs/SOMA-X) | Mensurations, morphs et correspondances | Contrôles de forme distincts de la mécanique |
| [FASCIA](https://arxiv.org/abs/2611.29970), [SKEL-X](https://arxiv.org/abs/2612.20355), [Z-Twin](https://arxiv.org/abs/2612.05768) | Atlas interne MHR, squelette détaillé, volumes musculaires | Candidats de la revue régionale du 20 décembre; vérifier disponibilité réelle et coûts |
| [SIPP](https://github.com/MarilynKeller) | Candidat de reconstruction anatomique déjà recensé dans Atelier | Identifier URL officielle/version exacte avant intégration |
| [Inside Humans](https://www.frontiersin.org/journals/virtual-reality/articles/10.3389/frvir.2021.694244/full) | Référence anatomie et simulation à examiner | Vérifier contenu et reproductibilité |
| IRM/CT/DXA, élastographie, essais force-déplacement | Géométrie interne, composition, propriétés constitutives | Sources individuelles à sélectionner; aucune mesure patient présumée |

Pour chaque source : URL/DOI, citation, date, version/commit, licence code/données/poids séparées, accès, format, unités, repère, population, modalités, limites, empreinte SHA256, statut candidat/importé/CPU/GPU/validé. Données et poids hors Git; pas de données personnelles dans les rapports publics. Séparer calibration et validation par participant.

## Détection automatique

Entrées prioritaires : compartiments anatomiques explicites, rig MHR/SKEL/MetaHuman, mesh canonique, poids skinning, repères et mensurations, SAPIENS2 si disponible. Réutiliser physics_proxy.py et la segmentation MHR; conserver les 15 IDs existants et ajouter des sous-régions versionnées plutôt que casser les consommateurs. Distinguer gauche/droite, thorax, abdomen, dos, bassin, hanches, fessiers, articulations et plis. Combiner poids osseux, distances géodésiques, repères, épaisseur et courbure. Masques souples normalisés, confiance, unknown explicite, correction manuelle. Ne pas confondre skinning et attaches physiques.

Atlas interne ajusté au rig et à l'enveloppe fermée : os rigides, muscles individualisés, tendons, fascia, graisse, peau; vêtements et cheveux indépendants. Contraintes de non-intersection, origines/insertions, continuité et mensurations. Ne pas tétraédriser directement un GS ou une surface ouverte. Ne pas inventer l'anatomie réelle : provenance observée/inférée/générée/inconnue. Si rig absent, ajustement externe préalable; si correspondance non qualifiée, désactiver la physique. Préserver la surface photographique. Distinguer pose observée sous gravité et repos mécanique (précontrainte ou stabilisation contrôlée).

## Mécanismes et méthodes

- Passif : Stable Neo-Hookean comme comparateur hyperélastique, quasi-incompressibilité, viscosité, densité, gradients continus. Réutiliser tissue_field.py (modules radial/tangentiel/volumique, densité, amortissement, attache), material_field.py, nedo_case.py. XPBD réduit n'est pas constitutivement équivalent à Newton VBD.
- Actif : volumes musculaires, fibres, origines/insertions, activation temporelle estimée par OpenSim; contraction anisotrope, transmission tendineuse, couplage fascia/graisse. Commencer passif, puis activation prescrite, puis estimation inverse.
- Contact : collision interne os/tissus et externe sonde, auto-contact, glissement/friction après validation; mesurer force, pénétration, redistribution latérale, volume local J=det(F), inversions, retour et retard inertiel.
- Biomécanique : C3D via ezc3d candidat, calibration plateformes, cinématique/dynamique inverse, synchronisation native, mapping axes et pose MHR/MetaHuman. Forces au sol ne sont pas appliquées directement aux GS. Activations estimées, pas EMG mesuré.
- Calibration inverse : minimiser écarts force-déplacement, trajectoires, phase et volume avec priors et incertitude; éviter paramètres non identifiables. Bath seul ne permet pas de calibrer la raideur.
- Rendu : tet_bridge.py et SurfaceBridge.md, positions et covariance F Sigma F^T, normales inverse-transposée et repères tangentiels; rejeter inversions et liaisons ambiguës. Préserver UV0, textures, provenance et identité. GS animés : vérifier correspondances temporelles et éviter double déformation.
- Solveurs : [Newton](https://github.com/newton-physics/newton), [XPBD](https://matthias-research.github.io/pages/publications/XPBD.pdf), [NeDO](https://github.com/zhojyu/nedo), [Chaos Flesh](https://dev.epicgames.com/documentation/en-us/unreal-engine/chaos-flesh-overview?application_version=5.9), [ML Deformer](https://dev.epicgames.com/documentation/en-us/unreal-engine/ml-deformer-framework-in-unreal-engine?application_version=5.9). Réutiliser les runners et AnatomyFleshRig. [Gmsh](https://gmsh.info/) pour tétraédrisation candidate. Aucun nouveau solveur par défaut.

## Paramètres et interface

Atelier v3 : taille, masse, mensurations, composition adipeuse auto/connue/régionale, morphologie musculaire auto/personnalisée. Conserver la surface visible par défaut; modifications de géométrie interne reconstruisent le proxy. Mode standard : multiplicateurs relatifs au profil calibré (souplesse, amortissement, mobilité), gravité en m/s². Expert global existant : modules en Pa, densité kg/m³, viscosité Pa·s selon loi, fibres, épaisseurs m, attaches et glissement, paramètres solveur. Pas de pourcentages arbitraires assimilés à des mesures; conservation volumique par défaut. Presets versionnés, confirmation écrasement/suppression, configuration exécutée immuable. Paramètres compatibles runtime seulement dans UE; autres changements nécessitent bake. Inspecteur latéral contextuel : surface Unlit/PBR, anatomie (os, tissus, fibres), physique (déplacement, J, ancrages, collisions), sélection région gauche/droite et correction. Pas de nouvelle UI parallèle.

## Ressources et dépendances

Appearance (immuable), Anatomy (rig/compartiments/échelle), Materials (champs), Bindings (topologie/repère/identité), Motion (temps/pose/efforts/activation), Simulation (solveur/version/états). Réutiliser générations et manifestes existants, sans nouveau registre concurrent. Changement échelle invalide anatomie, matériaux dépendants, bindings et simulation; changement matériau invalide simulation, pas apparence; changement motion invalide simulation; changement topologie invalide bindings. Garder .sapp/.sphys et versionner explicitement toute extension; aucune activation automatique. Baker externe, UE rendu et simulation; aucun ML de reconstruction dans UE.

## Plan et critères de passage

- P0 : inventaire code, sources, licences et tests existants; revue documentaire.
- P1 : détection rig+mesh; tests synthétiques symétrie, côtés, normalisation, zones inconnues, changement de pose, transitions, inspection visuelle.
- P2 : atlas multicouche; contrôle volumes, intersections, attaches, échelle et correspondance à la surface.
- P3 : champs mécaniques; continuité, masse, unités, repos sous gravité, compression, cisaillement, relâchement. Avant-bras en pose fixe comme pilote.
- P4 : import Bath un participant puis lot cible 80 foulées exploitables, sans présumer disponibilité; OpenSim, résidus et mapping articulations. Séparation par sujet.
- P5 : calibration passive avec observations indépendantes de force/déplacement; comparer mêmes géométries, charges, pas et métriques Newton/XPBD.
- P6 : cuisse/mollet en marche/course, activation prescrite puis estimée, validation retard, rebond, volume, collisions et attaches.
- P7 : rejeu UE5.9, GS/mesh/MetaHuman, inspecteur, contact natif; vérifier pose fixe, transport covariance et UV, fallback dernier état valide.
- P8 : LOD mécanique indépendant de la densité GS, raffinement local, Chaos Flesh temps réel, cache HQ/ML Deformer; mesurer RTX 4090 24 Go, latence, VRAM totale, stéréo Quest 3, stabilité. Aucun objectif FPS déclaré atteint.

Critères quantitatifs à fixer avant chaque expérience à partir de la précision des mesures et du cas de référence; pas de qualification sur seule apparence plausible. CPU synthétique, GPU, sujet réel, UE natif et VR sont des statuts séparés. Aucune modification runtime dans cette PR.
