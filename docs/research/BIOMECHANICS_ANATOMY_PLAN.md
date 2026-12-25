# Anatomie et biomécanique : plan vers un rendu très réaliste

Statut : proposition documentaire, 25 décembre 2026. Aucun code, solveur, téléchargement de données ni résultat humain qualifié. Se rattache aux phases 9G (anatomie canonique) et 9M (UE, VR, physique) de la [roadmap](../../ROADMAP.md) et ne les active pas.

Documents liés : [tolérances et sécurité](SIMULATION_TOLERANCES.md) · [sources et jeu de données Bath](../../tools/unreal/physics/BiomechanicsDatasets.md) · [audit régional](ANATOMY_REGION_REUSE.md) · [Newton](../../tools/unreal/physics/NewtonUE.md) · [pilote Flesh](../../tools/unreal/physics/FleshAnatomyPilot.md) · [amont anatomie et physique](../../tools/unreal/physics/UpstreamAnatomyPhysics.md) · [roadmap Chaos Flesh](../../tools/sapiens_physics_baker/docs/CHAOS_FLESH_ROADMAP.md)

## 1. Ce que « très réaliste » demande

Le réalisme se juge sur quatre axes indépendants. Un progrès sur l'un ne qualifie pas les autres.

| Axe | Ce qu'il faut | Ce qui manque aujourd'hui |
|---|---|---|
| Forme | Surface fidèle du sujet, plis, mains, visage | Plusieurs vues nettes ; torse non découpé |
| Volume et mouvement | Volumes, contacts, inertie, glissement, muscles | Attaches, épaisseurs et paramètres propres au sujet |
| Apparence en mouvement | Ridules, blanchiment et rougeur sous pression, spéculaire sous étirement, rééclairage | Captures sous éclairage contrôlé |
| Validation | Comparaison à des mesures non utilisées au réglage | Mesures force-déplacement et surface dynamique du même sujet |

Conséquences :

- Une seule photo ne détermine ni l'anatomie interne ni la mécanique. Le très haut réalisme d'une personne donnée suppose de la capturer en mouvement, à plusieurs vues, et de mesurer des réponses au contact.
- Deux sorties distinctes : **référence hors ligne** (élément fini ou IPC, temps de calcul libre) et **temps réel** (rig, correctifs de pose, résidu appris, petite simulation locale). Le temps réel reproduit la référence, il ne la remplace pas.
- Les meilleurs résultats publiés sur les muscles sont propres à une personne (SOMA : 5 sujets, capture à 120 caméras). Aucune source lue ne fournit un corps générique à la fois anatomique, dynamique, photoréaliste et temps réel.

Cadre : expérimentation interne non commerciale ([conditions](../../tools/unreal/physics/BiomechanicsDatasets.md)). OSSO, SKEL et HIT peuvent servir de priors pour ANAT-2, notamment via SIPP 2.0 déjà appelé par l'Atelier.

## 2. Niveaux

Détail anatomique, indépendant de la simulation :

- **ANAT-1 automatique** : rig, skinning, proxy fermé, repères, SAPIENS2 optionnel, masques régionaux, priors de tissus selon la profondeur. Aucune prétention sur l'anatomie interne individuelle.
- **ANAT-2 atlas** : os, groupes musculaires, fascia, graisse, peau, attaches et fibres ajustés au niveau précédent, sous contrôle de non-intersection, volumes et repères. Surface observée préservée. Compartiments marqués « inférés ».
- **ANAT-3 individualisé** : IRM ou CT recalée, épaisseurs mesurées, composition, essais mécaniques. Consentement et droits requis. L'imagerie seule n'identifie pas la raideur.

Niveaux de simulation, portes de qualification cumulatives :

| Niveau | Ajout | Porte |
|---|---|---|
| S0 | Apparence statique | Géométrie, UV, covariances, échelle, repère, empreintes ; aucune dérive |
| S1 | Rig, skinning, correctifs de pose | Identité au repos, invariance rigide, silhouette en pose réservée, pas de traversée |
| S2 | Proxy élastique passif, ancrages fixes | Compression, cisaillement, force-déplacement, retour, convergence en pas de temps |
| S3 | Masse, gravité, inertie, amortissement | Équilibre sans double affaissement, relâchement, retard, décroissance, énergie |
| S4 | Quasi-incompressibilité et contact | J local, volume, déplacement latéral, force, pénétration, aucune inversion |
| S5 | Couches passives et interfaces | Continuité des matériaux, masse, glissement, ni jeu ni interpénétration |
| S6 | Fibres actives et tendons | Rampe d'activation, raccourcissement, moment ; activation nulle = S5 |
| S7 | Biomécanique expérimentale | Rejeu C3D/OpenSim, résidus ; surface mesurée indépendante pour les tissus |

Un niveau supérieur n'hérite d'aucune qualification. Statuts séparés : non supporté, non testé, échoué, CPU synthétique, GPU, données réelles, UE natif, VR. Contact passif qualifiable sans muscles actifs. Unités, repère, Scale Lock, identifiants de région, provenance et empreintes communs à tous les niveaux. Toute combinaison non supportée est refusée, pas approchée en silence.

## 3. Détection et construction

- Entrées : compartiments explicites, rig MHR/SKEL/MetaHuman, mesh canonique, poids de skinning, repères, mensurations, SAPIENS2.
- Réutiliser `physics_proxy.py` et la segmentation MHR. Conserver les 15 identifiants ; ajouter des sous-régions versionnées (thorax, abdomen, dos, bassin, hanches, fessiers, plis), gauche/droite, transitions douces, confiance, `unknown` explicite, correction manuelle. Le skinning n'est pas une attache physique.
- Ne pas tétraédriser un GS ni une surface ouverte. Provenance observée, inférée, générée ou inconnue. Sans correspondance qualifiée, physique désactivée.
- Distinguer la pose observée sous gravité du repos mécanique.

## 4. Mécanismes

| Mécanisme | Méthode candidate | Essai isolé |
|---|---|---|
| Précontrainte | Équilibre sous gravité, estimation inverse du repos | Pas de double affaissement |
| Élasticité | Stable Neo-Hookean ; XPBD réduit en comparateur (non équivalent à Newton VBD) | Compression, cisaillement |
| Viscoélasticité, hystérésis | Loi dépendante de la vitesse et de l'histoire | Charges cycliques, travail dissipé |
| Quasi-incompressibilité | Module volumique, contrainte de volume | J local, redistribution latérale |
| Masse | Densité et volume au repos ; inertie segmentaire personnalisée | Masse totale, tenseurs définis positifs |
| Anisotropie, activation | Champ de fibres, contrainte ou déformation active | Rampe d'activation |
| Tendons, os, fascia | Attaches, supports cinématiques, frottement | Résidus, glissement, jeux |
| Contact et auto-contact | Phases large et étroite, contraintes robustes | Pénétration, aucune inversion acceptée |

Amortissement, hystérésis et élasticité ne sont pas interchangeables. Forces au sol et activations ne s'appliquent pas aux GS. Les activations OpenSim sont estimées, pas mesurées. La masse ne permet pas d'inférer la raideur.

Base existante : `tissue_field.py` (profils illustratifs), `material_field.py`, `nedo_case.py` (Poisson 0,4 sur le cas de compression de référence), `newton_case_runner.py`, `mechanical_protocols.py`, `tet_bridge.py`, AnatomyFleshRig. Aucun nouveau solveur par défaut.

Newton : la comparaison 1.8.0 / 1.9.0 sur 60 pas est déjà faite ([amont](../../tools/unreal/physics/UpstreamAnatomyPhysics.md)) ; la référence reste 1.8.0 / Warp 1.20.0 et Newton 1.9 retire CUDA 12.

## 5. Chaîne UE5.9

1. Skinning et correctifs de pose, identité de surface conservée.
2. Simulation volumique passive locale (contact, retard des tissus).
3. Référence hors ligne pour muscles et interfaces ; ML Deformer entraîné sur des cibles alignées et validées, évalué sur des poses réservées.
4. Composition explicite : squelette → correctif ou résidu appris → résidu physique → transport GS/mesh. Aucune double déformation ; contact revérifié après composition. Covariances `F Σ Fᵀ`, normales par inverse transposée, UV0 et provenance préservés.
5. LOD mécanique indépendant de la densité GS. Raffinement adaptatif seulement après qualification du transfert d'état.
6. Aucun ML de reconstruction dans UE. Aucun repli silencieux ; rendu statique unlit si les liaisons sont invalides.
7. Mesures sur RTX 4090 24 Go et Quest 3 stéréo : temps d'image et queue de distribution, VRAM totale, transferts, latence. Aucun FPS annoncé.

Les notes de version UE 5.9 annoncent un support **expérimental** des Gaussian Splats (import PLY ou SPZ) : à comparer au renderer actuel avant tout changement.

## 6. Ressources, paramètres, interface

- Ressources : Appearance (immuable), Anatomy, Materials, Bindings, Motion, Simulation, avec les manifestes existants. Changement d'échelle : invalide anatomie, matériaux dépendants, bindings, simulation. Matériau ou motion : invalide la simulation. Topologie : invalide les bindings. `.sapp` et `.sphys` conservés, extensions versionnées.
- Interface : Atelier et inspecteur existants, mode Expert existant. Mode standard : multiplicateurs relatifs au profil calibré. Expert : modules en Pa, densité en kg/m³, viscosité en Pa·s, épaisseurs en m. Presets versionnés ; configuration exécutée immuable. Vues régions, ancrages, déplacement, J, contacts ; pause, pas à pas, rejeu, comparaison côte à côte.

## 7. Ordre d'exécution

| Étape | Contenu | Critère de sortie |
|---|---|---|
| BIO-1 | **Découpage du torse** (poitrine, abdomen, bassin, hanches) depuis les poids MHR et des repères | Tests synthétiques : symétrie, côtés, normalisation, `unknown`, pose ; inspection visuelle |
| BIO-2 | Avant-bras puis torse en S2–S4, matériaux continus | Convergence pas et maillage, seuils déclarés avant essai |
| BIO-3 | Calibration passive sur MULTIS (bras et jambe seulement) | Erreur force-déplacement sur sujets réservés |
| BIO-4 | Capture d'un sujet consentant : multivue en mouvement et indentation filmée | Essai réservé non utilisé au réglage |
| BIO-5 | Atlas multicouche ANAT-2 (essai SIPP 2.0 : squelette et tissus, à comparer aux mesures) | Volumes, intersections, attaches |
| BIO-6 | Bath : un participant, puis extension selon les foulées réellement exploitables | Résidus OpenSim, séparation par sujet |
| BIO-7 | Muscles actifs (cuisse, mollet), référence hors ligne | Comparaison surface et moments |
| BIO-8 | Résidu appris, UE, VR, apparence dynamique | Mesures natives du point 5.7 |

Les pilotes épaule et coude (plis, glissement) accompagnent BIO-2 à BIO-5.

## 8. Recherches candidates

Statut : **lu** = page ou article consulté le 25 décembre 2026 ; **signalé** = vu dans une recherche ou une discussion, non consulté ; **inaccessible** = consultation refusée ou en échec. Aucun code externe n'a été exécuté.

### Anatomie et muscles

| Travail | Apport | Limites, droits | Statut |
|---|---|---|---|
| [OSSO, CVPR 2022](https://download.is.tue.mpg.de/osso/OSSO.pdf) | Squelette depuis la surface, appris sur DXA (1000 sujets d'entraînement et 200 de test par sexe). Erreur moyenne des repères 8,0 ± 6,1 mm (hommes), 8,4 ± 6,7 mm (femmes), environ 20 mm à la crête iliaque | Validé couché seulement ; morphologies extrêmes, scoliose, enfants, âgés mal couverts ; [non commercial](https://osso.is.tue.mpg.de/license.html) | lu |
| [SKEL, TOG 2023](https://arxiv.org/html/2509.06607v1) | Squelette biomécanique dans un corps SMPL, 46 degrés de liberté | Pseudo-vérité terrain issue de SMPL ; mains rigides ; ni muscles ni tissus ; usage non commercial selon [MOTEURS](../MOTEURS.md) | lu (chiffres en partie par résumé) |
| [SOMA, ECCV 2026](https://vcai.mpi-inf.mpg.de/projects/SOMA/) · [code](https://github.com/edualvarado/SOMA) | Déformation musculaire déduite de signaux de surface ; jeu SKIM | Un modèle par sujet ; 5 sujets, 120 caméras, combinaison marquée ; code MIT, licence des poids et données non indiquée | lu |
| [Neural Deformation Gradients, CGF 2026](https://cg.cs.tu-dortmund.de/publications/2026-ndg.pdf) · [code](https://github.com/fabiankemper/NeuralDeformationGradients) | Os, muscles et peau volumiques appris sur éléments finis, 30 images/s annoncées sur matériel grand public | **Quasi statique** (ni inertie ni rebond) ; article CC BY-NC, code MIT, licence des poids non indiquée | lu (deux premières pages, dépôt) |
| [FASCIA](https://arxiv.org/abs/2611.29970) | Atlas implicite ancré sur MHR | Recouvrement moyen rapporté : 0,48 os, 0,63 muscles (voir audit régional) | lu |
| [SKEL-X](https://arxiv.org/abs/2612.20355) | Peau MHR et squelette détaillé | Code annoncé, non publié | lu |
| [Z-Twin](https://arxiv.org/abs/2612.05768) | Élément fini des membres inférieurs avec muscles | 4,6 à 16 min de GPU par seconde simulée (audit régional) : référence hors ligne | lu |
| [HIT](https://github.com/MarilynKeller/HIT) | Classes maigre, gras, os depuis SMPL | Non commercial selon MOTEURS | lu |
| [SIPP 2.0](https://github.com/biomac-group/sipp2) | Déjà appelé par l'Atelier (`tete/sipp_client.py`) | SMPL, SKEL, HIT non commerciaux | dépôt interne |
| [Graisse viscérale et sous-cutanée depuis la surface](https://arxiv.org/html/2308.02493v3) | Réseau sur maillage, R² 0,89 (viscérale) et 0,94 (sous-cutanée abdominale), 25 298 sujets UK Biobank | Volumes seulement, aucune mécanique ; maillages issus d'IRM et non de scans optiques ; ni code ni poids annoncés | lu |
| [Inside Humans, 2021](https://www.frontiersin.org/journals/virtual-reality/articles/10.3389/frvir.2021.694244/full) | Modèle en couches depuis un scan de surface | À examiner | signalé |
| [Estimation inertielle depuis l'enveloppe, 2026](https://doi.org/10.1371/journal.pone.0349886) · [données](https://zenodo.org/records/15791380) | Masse, centre et inertie par segment (CC BY 4.0 pour les données) | N'informe pas la raideur | lu |

### Solveurs et contact

| Travail | Note | Statut |
|---|---|---|
| [Divide and Truncate, SIGGRAPH 2026](https://ankachan.github.io/Projects/DAT/) | Intégré à Newton VBD selon la page ; volumes mous cités, auto-contact tétraédrique non explicitement démontré. Le pilote actuel ne l'a pas qualifié | lu |
| [Augmented VBD](https://graphics.cs.utah.edu/research/projects/avbd/) | Raideurs hétérogènes | signalé |
| [DiffGIPC](https://arxiv.org/abs/2610.19091) | Calibration inverse différentiable | lu |
| [libuipc](https://spirimirror.github.io/libuipc-web/) · [pyuipc](https://pypi.org/project/pyuipc/) | Référence IPC ; version 1.0.1 signalée sur PyPI | lu (pyuipc) |
| [YASPS](https://arxiv.org/abs/2605.23088) | Énergies personnalisées IPC | lu |
| [IPC](https://ipc-sim.github.io/), [volume et peau](https://elrnv.com/projects/volume-preserving-simulation-of-soft-tissue-with-skin/), [SoftSMPL](https://arxiv.org/abs/2004.00326), [Barrier-free](https://simulation-intelligence.github.io/barrier-free/) | Références | signalé |

### Apparence dynamique et avatars

| Travail | Note | Statut |
|---|---|---|
| [PIAvatar, ECCV 2026](https://arxiv.org/abs/2606.21162) | MPM pour interactions et déformation non rigide ; licence du code non indiquée | lu |
| [MPMAvatar, NeurIPS 2025](https://arxiv.org/abs/2510.01619) | GS et MPM, surtout pour vêtements amples | lu |
| [Apparence faciale dynamique (Disney)](https://la.disneyresearch.com/wp-content/uploads/Practical-Dynamic-Facial-Appearance-Modeling-and-Acquisition-Paper1.pdf) | Albédo variant avec le flux sanguin, spéculaire et normales par image | signalé |

### Matériaux (coefficients à extraire avant tout usage)

[Doigt, dépendance à la vitesse](https://www.nature.com/articles/s41598-026-40018-3) (inaccessible) · [module profond](https://doi.org/10.1002/advs.202519009) (inaccessible) · [indentation abdominale](https://pubmed.ncbi.nlm.nih.gov/38854855/) (inaccessible) · [TPS et imagerie](https://doi.org/10.1371/journal.pcbi.1014073) (article inaccessible, [code](https://github.com/katya-stanzy/thin-plate-spline_personalised_muscoloskeletal_model) lu) · [lois constitutives](https://doi.org/10.1016/j.euromechsol.2025.105634), [indentation multimodale](https://doi.org/10.1016/j.jmbbm.2024.106572), [gabarits de membres](https://pmc.ncbi.nlm.nih.gov/articles/PMC9377586/), [revue](https://doi.org/10.1016/j.jtv.2023.02.003) (signalés).
