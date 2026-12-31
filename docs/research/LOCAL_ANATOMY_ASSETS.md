# Assets locaux — MetaHuman Anatomical Physics

Statut de cette liste : ligne DATA du [suivi consolidé](../SUIVI.md#4-physique).

Complément aux PR #50 et #64. Liste de récupération manuelle, pas un installateur. Les liens sont repris des recherches précédentes; versions, fichiers effectivement disponibles et droits d'utilisation à confirmer lors de la récupération. Aucun asset tiers dans Git, même privé.

## P0 — Premier pilote
- MetaHuman UE5.9 : créer deux sujets adultes de morphologies distinctes, féminin et masculin, via le workflow MetaHuman officiel. Conserver projets/assets natifs, skeletal mesh corps, skeleton, reference pose, skin weights, LOD, matériaux, animation de flexion et métadonnées de version. Export de géométrie uniquement si le workflow le permet. MetaHuman est le référentiel physique; GNM/MHR restent des entrées de reconstruction. https://dev.epicgames.com/documentation/en-us/metahuman/metahuman-documentation
- Écorché : https://github.com/Charleeh/ecorche — clone du dépôt, model/ecorche.glb (vérifier présence), scripts tools, métadonnées par structure et attributions. Atlas masculin, pas de rig. Ne pas prendre les surfaces ouvertes pour des volumes.
- Denver Visible Human Female et Male : https://digitalcommons.du.edu/visiblehuman/1/ — archives de géométries des membres inférieurs, muscles/os/cartilages/ligaments/graisse, documentation et variantes sans chevauchement si disponibles.
- VIVA+ 50F et 50M : https://openvt.eu/fem/viva/vivaplus ; https://zenodo.org/records/18338876 — modèles FE debout/assis selon disponibilité, fichiers solveur, matériaux, contacts et documentation. Paramètres de choc non transposables directement aux contacts ordinaires.
- MULTIS : https://simtk.org/projects/multis ; https://pmc.ncbi.nlm.nih.gov/articles/PMC9377586/ — modèles d'extrémités, données d'indentation/échographie et scripts disponibles. Vérifier conditions et unités.
- Bath : https://researchdata.bath.ac.uk/1341/ — documentation, marqueurs, calibration statique, métadonnées et archive d'un participant (P002 si disponible), C3D avec mouvement/forces/IMU. Ne récupérer les autres participants qu'après qualification de l'import. Conserver les fréquences natives. Pas de mesure directe de rigidité.
- OpenSim : https://github.com/opensim-org/opensim-models — Gait2392, Rajagopal, géométries associées; modèle membre supérieur Holzbaur à rechercher dans les ressources officielles. Conserver .osim, meshes et unités. OpenSim 4.5+ dans environnement séparé.

## P1 — Atlas et personnalisation
- HuBMAP Female : https://lod.humanatlas.io/ref-organ/united-female/v1.5 — GLB/meshes et annotations anatomiques; couverture partielle.
- Female Anatomy Blast : https://github.com/ThaddeusMercy/female-anatomy-blast — scripts de recalage, inventaire et provenance; assets autorisés disponibles. Atlas composite majoritairement masculin adapté, pas vérité anatomique féminine.
- FeMMe : https://github.com/BODIES-Lab-TU-Delft/FeMMe-msk-Model — README, quatre variantes OpenSim, OBJ et documentation; droits réservés à la dernière lecture, demander autorisation pour les assets si nécessaire; adaptateur indépendant avec fixtures autorisées.
- Z-Anatomy : https://github.com/Z-Anatomy/Models-of-human-anatomy — fichiers source et nomenclature; BodyParts3D https://lifesciencedb.jp/bp3d/ — géométries et identifiants.
- SKEL https://github.com/MarilynKeller/SKEL ; HIT https://github.com/MarilynKeller/HIT ; SKEL-X https://github.com/MiliLab/SKELX — code, modèles/poids seulement si publiés et accessibles. FASCIA https://arxiv.org/abs/2611.29970 et Z-Twin https://arxiv.org/abs/2612.05768 : références, disponibilité des assets à vérifier.
- Personnalisation inertielle : https://zenodo.org/records/15791380 ; https://doi.org/10.1371/journal.pone.0349886 — données et méthode, vérifier correspondance des versions.
- Ajustement TPS : https://github.com/katya-stanzy/thin-plate-spline_personalised_muscoloskeletal_model ; https://doi.org/10.17605/OSF.IO/QANVW — scripts et données de référence.
- VICTRE https://github.com/DIDSR/VICTRE — géométrie synthétique des compartiments mammaires; pas de calibration mécanique individuelle automatique.

## P2 — Mouvement, apparence et comparateurs
- AddBiomechanics https://addbiomechanics.org/ ; AMASS https://amass.is.tue.mpg.de/ ; Dyna https://dyna.is.tue.mpg.de/ — sélectionner petits sous-ensembles, séparer sujets de validation. Fukuchi 2017 et Van Criekinge 2023 : retrouver archives originales avant téléchargement.
- GNM Body/Head, MHR, SAPIENS2, SAM3D Body, Anny : réutiliser installations et poids déjà présents; ne pas dupliquer. Vérifier inventaire local avant acquisition.
- Newton https://github.com/newton-physics/newton ; DAT https://ankachan.github.io/Projects/DAT/ ; IPC https://ipc-sim.github.io/ ; libuipc https://spirimirror.github.io/libuipc-web/ ; DiffGIPC https://arxiv.org/abs/2610.19091 — code et exemples minimaux, environnements isolés, vérifier support des tétraèdres et versions. Pas d'upgrade du Newton existant.
- UE Chaos Flesh, ML Deformer, Chaos Cloth : plugins et exemples officiels compatibles avec le build UE5.9 réellement installé. Ne pas supposer compatibilité d'un exemple d'une autre version.

## Organisation locale proposée (à confirmer avec l'existant)
Q:/AnatomyData/{atlas,biomechanics,materials,metahuman,reference_solvers,manifests,derived}/<source>/<version>/.
Conserver raw en lecture seule et derived séparément. Ne pas déplacer les caches existants Q:/GS_Tools. Racine configurable, aucun chemin absolu obligatoire dans le code. Manifest par source: URL, révision, fichier, SHA256, taille, unités, repère, population, provenance, droits, état (à récupérer/récupéré/vérifié/qualifié). Données individuelles et poids hors Git. Ne pas exécuter de scripts tiers avant inspection.

## Ordre de qualification
1. ANAT-1 MetaHuman, deux morphologies, même test avant-bras S0–S4, puis transfert GS/mesh.
2. ANAT-2 Écorché pour avant-bras; Denver/VIVA+ pour cuisse/mollet féminin et masculin; adapter os puis muscles, vérifier fermeture/intersections/attaches. Pas de simple redimensionnement global.
3. MULTIS pour calibration locale; Bath pour cinématique et forces; FeMMe/OpenSim pour estimation musculaire si disponible.
4. ANAT-3 uniquement avec mesures individuelles suffisantes. Les trois niveaux seront sélectionnables dans le viewer indépendamment de S0–S7 et LOD; préparer ressources hors ligne, activation explicite et transactionnelle, conserver dernier état valide.
5. Qualification CPU puis GPU RTX4090 24 Go, replay UE, Chaos Flesh natif, VR Quest3. Contrôles J, pénétration, volume, ancrages, covariance, latence et VRAM. Pas de promesse temps réel.

Statut : documentation seulement, aucune acquisition, installation, exécution ni qualification. Liens et noms d'archives à contrôler avant récupération.
