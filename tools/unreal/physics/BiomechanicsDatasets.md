# Données biomécaniques : catalogue et pilotes

Protocole de recherche, rien n'est qualifié. Consultation des sources : 25 décembre 2026. Aucune donnée téléchargée. Archives et données personnelles hors Git.

## Droits

**Cadre retenu (25 décembre 2026) : expérimentation interne, sans usage commercial.** Les ressources non commerciales sont admises à ce titre, sous conditions :

- lire chaque licence avant import : « interne » dans une agence n'équivaut pas forcément à « recherche scientifique non commerciale » ; en cas de doute, demander au titulaire ;
- inscription et acceptation faites par l'utilisateur en son nom ;
- aucune redistribution : ni données, ni poids, ni maillages dérivés dans ce dépôt public ;
- marquer les résultats « non commercial » dans leur provenance ; un changement d'usage impose de les écarter ou de les relicencier.

| Usage | Ressources |
|---|---|
| Licence ouverte constatée | Bath (CC BY 4.0) ; MULTIS (étiquette CC BY 4.0 sur SimTK) ; MuscleMap, code (MIT, poids non précisés) ; TotalSegmentator, tâches ouvertes (Apache-2.0) |
| Sous licence ou clé | TotalSegmentator `tissue_types`, `tissue_4_types`, `thigh_shoulder_muscles` (gratuit en académique non commercial, commercial sur contrat) |
| Non commercial | Goliath (CC BY-NC 4.0, accès sur demande), 4D-DRESS, Dyna, OSSO ; SMPL, SKEL, HIT selon [MOTEURS](../../../docs/MOTEURS.md) |

La licence d'un article ne vaut pas licence des données, des poids ou du code. Vérifier chacune avant import.

## Épaisseurs et indentation : MULTIS (priorité mécanique)

- In vivo : [réanalyse 2023](https://pmc.ncbi.nlm.nih.gov/articles/PMC10121013/). Indentation manuelle sur 100 sujets, 95 complets (47 hommes, 48 femmes). Huit sites (bras et jambe droits, faces antérieure et postérieure). Épaisseurs peau, graisse, muscle par échographie ; courbes force-déplacement.
- In vitro : [Schimmoeller et al. 2020](https://pmc.ncbi.nlm.nih.gov/articles/PMC6962198/). 9 donneurs, bras et jambe, échographie, indentation, CT et IRM.
- [Dépôt SimTK](https://simtk.org/projects/multis).
- Limites : vitesse de charge non contrôlée, **aucune mesure du tronc**, bulk peau-os sans propriétés par couche, tissus cadavériques pour le volet in vitro. Ne calibre pas la dynamique.

## Mouvement et forces : Bath BATH-01341

Carter, Chen, Cazzola, Trewartha, Preatoni (2024), [Full Body Kinematics and Ground Reaction Forces of Fifty Heterogeneous Runners](https://researchdata.bath.ac.uk/1341/), DOI 10.15125/BATH-01341, CC BY 4.0. 50 participants, marche et course, vitesses et pentes ; marqueurs 250 Hz, plateformes 1000 Hz, IMU 519 Hz ; C3D synchrones. En course, seule la plateforme gauche est utilisée : ne pas supposer des forces bilatérales indépendantes. Trous de marqueurs et pertes IMU documentés. Le nombre de foulées exploitables est à mesurer.

Bath ne donne ni géométrie interne ni déplacement dense de la peau : **il ne calibre pas la raideur des tissus**.

Pilote : commencer par `P002.zip`, le jeu de marqueurs, la convention de nommage et les métadonnées. Consigner URL, SHA256, licence, essai, unités, repère, horodatage, validité des marqueurs, calibration des plateformes. Ne combler aucun échantillon en silence.

1. Lecture C3D dans un environnement externe isolé (ezc3d candidat), fréquences natives, contrôle des unités, origine temporelle, vecteurs de force, moments, géométrie des plateformes, contacts.
2. OpenSim / AddBiomechanics : mise à l'échelle sur l'essai statique, cinématique et dynamique inverses, activations estimées (non mesurées), résidus publiés.
3. Correspondance vers MHR ou MetaHuman avec axes, transformations de repos et Scale Lock explicites. Aucune force au sol appliquée aux splats.
4. Réutiliser `tissue_field.py`, `fixed_skeleton.py`, `nedo_case.py`, les runners Newton et XPBD, `tet_bridge.py`, AnatomyFleshRig. Le protocole de contact en pose fixe reste une régression distincte.
5. Export de cibles cinématiques datées et de canaux d'activation optionnels. Aucune activation automatique de `.sphys`.
6. Comparaison passif/actif sur cuisse et mollet en course. Validation séparée par participant, pas par foulée voisine. Rejeu externe distinct de la qualification UE.

## Surface dynamique et apparence

| Source | Apport | Limite |
|---|---|---|
| [Dyna](https://dyna.is.tue.mpg.de/) | Scans 4D, déformations dynamiques | [Non commercial](https://dyna.is.tue.mpg.de/license.html), sans forces synchronisées |
| [4D-DRESS](https://4d-dress.ait.ethz.ch/) | Humains habillés en 4D | Académique non commercial |
| [Goliath](https://github.com/facebookresearch/goliath) | 4 sujets, tête, mains, corps, rééclairage | CC BY-NC, dépôt archivé, accès sur demande |
| [HUMAN4D](https://zenodo.org/records/4066367) | Multivue et capture de mouvement, CC BY 4.0 sur demande (résumé de recherche) | Pas centré sur les tissus mous |
| [AMASS](https://amass.is.tue.mpg.de/) | Diversité de mouvements | Droits par collection |

## Anatomie, segmentation, modèles

| Source | Apport | Limite |
|---|---|---|
| [MuscleMap](https://github.com/MuscleMap/MuscleMap) | Segmentation IRM/CT, 113 muscles et os | Plusieurs régions en développement ; correction manuelle conseillée |
| [TotalSegmentator](https://github.com/wasserth/TotalSegmentator) | Segmentation CT et IRM | Non médical ; muscles et graisses sous licence |
| [Z-Anatomy](https://github.com/Z-Anatomy/Models-of-human-anatomy) | Atlas nommé | Attribution et licence par ressource |
| [OpenSim](https://opensim.stanford.edu/), [Rajagopal](https://github.com/opensim-org/opensim-models/tree/d9b05d470b1a481c222372c85b75772faf8f7792/Models/Rajagopal), [MyoSuite](https://github.com/MyoHub/myosuite) | Modèles musculosquelettiques | Comparateurs, pas vérité individuelle |
| [AddBiomechanics](https://addbiomechanics.org/download_data.html) | Cinématique et dynamique traitées | Droits par source ; recouvrement possible avec Bath |
| [SKEL](https://skel.is.tue.mpg.de/), [OSSO](https://osso.is.tue.mpg.de/) | Priors osseux | Non commerciaux |
| [MHR](https://github.com/facebookresearch/MHR), [SAM 3D Body](https://github.com/facebookresearch/sam-3d-body), [SAPIENS2](https://github.com/facebookresearch/sapiens2), [Anny](https://github.com/naver/anny), [SOMA-X](https://github.com/NVlabs/SOMA-X) | Rig, surface, segmentation, morphologie | Voir [audit régional](../../../docs/research/ANATOMY_REGION_REUSE.md) |

Portails pour compléter, sans présumer qu'ils contiennent des données appariées : [OpenNeuro](https://openneuro.org/), [TCIA](https://www.cancerimagingarchive.net/), [Visible Human](https://www.nlm.nih.gov/research/visible/visible_human.html), [PhysioNet](https://physionet.org/), [PubMed](https://pubmed.ncbi.nlm.nih.gov/).

## Lacunes constatées

Aucune source trouvée ne réunit, pour les mêmes sujets : surface dynamique dense, forces de contact, épaisseurs par couche et tronc compris. Manquent aussi les courbes contrainte-déformation par direction, la compression cyclique, le glissement des fascias. Une campagne de capture propre (sujets consentants, RGPD, hors dépôt public) est la voie la plus directe.

## Fiche par source importée

URL ou DOI, citation, date, version, licences (code, données, poids), accès, format, unités, repère, population, région, vitesse de charge, température, in vivo ou ex vivo, incertitude, échantillonnage, SHA256, statut (candidat, importé, CPU, GPU, validé). Séparer calibration et validation par sujet.
