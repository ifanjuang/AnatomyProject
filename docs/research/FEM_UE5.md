# FEM et tissus déformables dans UE5

Premier essai proposé — reprendre [la compression NeDO](../../tools/unreal/physics/NeDO.md) et comparer les réactions aux ancrages avec une référence par éléments finis (FEM). Le dépôt contient déjà le [générateur de cas](../../tools/unreal/physics/nedo_case.py), le [worker](../../tools/unreal/physics/nedo_runner.py) et les [tests CPU](../../tools/unreal/physics/test_nedo_case.py). La phase 1 accepte un seul coefficient de Poisson et ne traite ni les contacts ni les fibres anisotropes. Imposer les déplacements aux nœuds pour cette première comparaison.

## Dépôts et décisions à prendre

Les priorités indiquent un ordre d’essai. Vérifier chaque révision, licence et dépendance avant intégration ou redistribution. Aucune qualification GPU, Unreal ou VR à ce stade.

| Priorité | Source | Essai ou usage |
|---|---|---|
| P0 | [NeDO](https://github.com/zhojyu/nedo) | Mesurer le résidu à temps égal et le temps à résidu égal. Utiliser la révision et le checkpoint du protocole local. |
| P0 | [Newton](https://github.com/newton-physics/newton) et [Warp](https://github.com/NVIDIA/warp) | Comparer VBD et XPBD sur le même proxy. Chronométrer séparément calcul et transferts GPU. |
| P0 | [SOFA ModelOrderReduction](https://github.com/SofaDefrost/ModelOrderReduction) | Établir le témoin POD/SVD puis mesurer l’apport de l’hyperréduction ECSW. Conserver le plugin GPL 2 dans un banc externe pour l’étude. |
| P0 | [SimKit](https://github.com/otmanon/simkit) | Tester la cubature spectrale pour diminuer le nombre d’éléments évalués à rang constant. |
| P0 | [Neural Physics Subspaces](https://github.com/nmwsharp/neural-physics-subspaces) | Comparer un sous-espace appris par énergie sans trajectoires enseignantes à la base POD. Inclure le coût du décodage. |
| P0 | [Fast Complementary Dynamics](https://github.com/otmanon/fast_cody) | Isoler les oscillations complémentaires au skinning. Vérifier le retour au repos après arrêt du bras. |
| P0 | [Kaolin Simplicits](https://kaolin.readthedocs.io/en/latest/modules/kaolin.physics.simplicits.html) | Reprendre les [travaux existants](../../tools/unreal/physics/QualificationResults.md) sur poids et jacobiens. Tester le même champ sur maillage et splats, covariances incluses. |
| P1 | [AutoDef](https://github.com/lawsonfulton/AutoDef) | Comparer espace latent non linéaire et SVD sur les torsions réservées. Isoler les dépendances anciennes. |
| P1 | [SOFA](https://github.com/sofa-framework/sofa) | Produire une référence volumique hors ligne et vérifier la convergence en raffinant le maillage et le pas de temps. |
| P1 | [IPC Toolkit](https://github.com/ipc-sim/ipc-toolkit) | Évaluer les contacts locaux entre couches après validation sans contact. Mesurer pénétration et coût. |
| P1 | [Chaos Flesh Meat Cube](https://github.com/EvelynSchwab/Chaos-flesh-meat-cube) | Étudier le montage Unreal, puis reproduire FEM-01 avec Chaos Flesh sur la version cible. |
| P2 | [AMD FEMFX](https://github.com/GPUOpen-Effects/FEMFX) | Examiner l’organisation d’un solveur tétraédrique et ses contraintes. |
| P3 | [FEMFX-UE5](https://github.com/matiasgql/FEMFX-UE5) | Archive technique uniquement. L’auteur signale que le port UE 5.3 ne compile pas. |

## Sept cas reproductibles à préparer

Fixer les unités SI, la masse, les matériaux, les ancrages, le maillage, la durée et les trajectoires imposées. Documenter les écarts de formulation entre solveurs. Réserver des vitesses, amplitudes et positions de charge inédites avant tout apprentissage.

| Cas | Sollicitation | Contrôle principal |
|---|---|---|
| FEM-01 · Cube | Compression imposée puis relâchement | Courbe force-déplacement et retour au repos |
| FEM-02 · Poutre | Flexion en porte-à-faux à faible charge | Flèche analytique en petites déformations |
| FEM-03 · Sphère | Compression quasi incompressible | Variation du volume et inversions locales |
| FEM-04 · Cylindre | Torsion puis détente | Couple, cisaillement et dérive |
| FEM-05 · Muscle fusiforme | Activation suivant les fibres | Raccourcissement, force et volume |
| FEM-06 · Peau, graisse et muscle | Indentation puis glissement | Pénétration, frottement et hystérésis |
| FEM-07 · Avant-bras | Flexion, arrêt brusque et contact local | Déphasage, oscillations et continuité au changement de solveur |

## Ordre des comparaisons

1. Vérifier la référence complète et les cas compatibles avec chaque solveur. Marquer les capacités absentes comme non évaluées. Relever erreur RMS et maximale en mm, réactions, énergie, volume et éléments inversés.
2. Séparer réduction spatiale et [prédiction temporelle par SVD, HOSVD et partition de l’unité](ATELIER_PISTES.md). Balayer les rangs 64, 128 et 256 si la dimension le permet. À rang fixé, évaluer 100, 25, 10, 5, 2, 1 puis 0,5 % des éléments avec pondération. Vérifier les contacts hors échantillon.
3. Étudier ensuite les grandes déformations avec un modèle néo-hookéen stable, puis ajouter anisotropie, activation et viscoélasticité séparément. Documenter les paramètres et leur provenance. Les tissus internes ajustés à une photo restent inférés.
4. Dans UE5, comparer le skinning seul, ML Deformer, la dynamique complémentaire et Chaos Flesh local. Éviter de cumuler deux corrections du même mouvement. Transférer positions et vitesses lors des transitions et mesurer les sauts d’énergie.
5. Pour chaque configuration, consigner matériel, versions, mémoire, durée médiane et 95e percentile par image, stabilité sur plusieurs cycles et écarts aux [tolérances du projet](SIMULATION_TOLERANCES.md). Valider séparément la mécanique, le rendu et le temps réel.

## Programme B — premier recalage de l’avant-bras

Pilote CPU [forearm_atlas.py](../../tools/unreal/physics/forearm_atlas.py), NumPy et trimesh 4.x. Depuis la racine, pointer vers le dossier model du [dépôt Écorché](https://github.com/Charleeh/ecorche) conservé hors Git. Utiliser une nouvelle sortie locale par essai et garder les [crédits du modèle CC BY-SA 4.0](https://github.com/Charleeh/ecorche/blob/main/ATTRIBUTION.md) avec toute adaptation.

```sh
python tools/unreal/physics/forearm_atlas.py ATLAS/model SORTIE --side left
python tools/unreal/physics/forearm_atlas.py ATLAS/model SORTIE_CIBLE --side left --marks reperes.json
```

Sans repères, la commande extrait et audite les surfaces dans le repère atlas. Pour le recalage initial, renseigner dans le JSON les clés side (left ou right), units (m), frame (RH_Y_UP), atlas et target. Ces deux derniers objets contiennent chacun quatre points [x,y,z] homologues en pose neutre, nommés elbow_ulna, elbow_radius, wrist_ulna et wrist_radius. Convertir les repères UE au préalable. L’axe relie les milieux des deux paires. La direction ulna vers radius fixe le roulis. Seule la longueur axiale est ajustée. Le résidu maximal sur les quatre points mesure l’accord de calage, sans valider la morphologie.

Le fichier report.json relie chaque structure aux tableaux vertices_i et faces_i de surfaces.npz et conserve les empreintes des sources. Sur Écorché 320805e, les deux côtés donnent les mêmes comptages. Radius et ulna sont candidats au contrôle volumique. Le brachioradial, le carré pronateur et les chefs huméral et ulnaire du rond pronateur présentent respectivement 1, 20, 16 et 4 arêtes incidentes à plus de deux faces. Aucune réparation automatique. Une rotation de 90° autour de Y avec translation synthétique sur les six surfaces de chaque côté est reproduite à moins de 1e-12 m par coordonnée.

Prochaine étape avant FEM-07 : examiner les jonctions non-manifold et les auto-intersections, contrôler la réparation contre les surfaces sources, puis valider les attaches sur une cible MetaHuman conformée. Les insertions sur l’humérus nécessitent un recalage du bras en plus de celui de l’avant-bras. Aucun volume, contact, mouvement ou paramètre musculaire qualifié à cette étape.

## Pilote multicouche CPU — compression passive

Depuis tools/unreal/physics avec NumPy et SciPy, lancer `python layered_press.py SORTIE --xpbd` dans une nouvelle sortie locale. Le script produit neuf cas sur grille uniforme et trois cas alignés au format commun NPZ, ainsi que results.json. Pour varier un profil, ajouter `--profile profil.json`, par exemple `{"fat":0.15,"skin":0.125,"transition":0.1,"muscle_pa":30000,"fat_pa":8000,"skin_pa":60000}`. Les fractions sont rapportées à la profondeur locale du bloc, jamais au poids du sujet. Le muscle occupe le reste. La largeur de transition concerne uniquement le mode lissé.

Bloc synthétique de 60 mm, faces haute et basse bloquées tangentiellement, compression imposée de 0,6 mm suivant Y, côtés libres, sans gravité ni contact. Poisson commun 0,4. Interfaces solidaires. Modules illustratifs et densités de 1050, 920 et 1100 kg/m³ pour muscle, graisse et peau. La densité intervient seulement en dynamique. Le témoin homogène reprend le matériau muscle. La peau de 7,5 mm est volontairement grossière pour ce test numérique.

| Variante | Réaction FEM statique en N, 4 / 8 / 12 cellules par axe | Bombement XPBD en mm, 4 / 12 itérations |
|---|---|---|
| Homogène | 1,361 / 1,275 / 1,251 | 0,178 / 0,164 |
| Couches par barycentre | 1,175 / 0,866 / 0,917 | 0,178 / 0,171 |
| Transition logarithmique | 1,127 / 0,873 / 0,892 | 0,184 / 0,176 |
| Interfaces alignées | 0,948 / 0,866 / 0,846 | 0,187 / 0,167 |

FEM linéaire en petites déformations, contrôlé à Poisson nul contre la solution en série. XPBD utilise la grille de 4 cellules et 12 pas à 300 Hz, sans amortissement. La dernière image de cette rampe dynamique ne représente pas un équilibre statique. Sur les 20 états finaux, J minimal 0,9809. Le transfert par tet_bridge des centres des triangles latéraux diffère de leur moyenne nodale déformée de moins de 2e-17 m. Ce test contrôle l’interpolation sur une face synthétique uniquement.

Retenir les interfaces alignées pour poursuivre le raffinement. Entre 8 et 12 cellules, la force change encore de 2,2 % et le maximum latéral échantillonné passe de 0,179 à 0,200 mm. Refaire le contrôle sur points matériels fixes avant toute conclusion sur le bombement.

**Calibration.** Sur 12 cellules alignées, modifier uniquement fat à 0,15 ou 0,40 donne 1,0145 ou 0,6561 N. Modifier uniquement muscle_pa à 45000 donne 1,0132 N avec 25 % de graisse. Deux combinaisons donnent donc une force presque identique. Pour chaque région et chaque côté, conserver séparément épaisseurs, loi passive, état d’activation et incertitude. Chercher des mesures indépendantes d’épaisseur et plusieurs charges réservées selon [les données biomécaniques](../../tools/unreal/physics/BiomechanicsDatasets.md). Les mesures globales d’indentation ne déterminent pas chaque module. Modifier la rigidité passive ne simule pas la contraction.

**Chaos Flesh.** [Epic](https://dev.epicgames.com/documentation/en-us/unreal-engine/chaos-flesh-overview) décrit le couplage d’un volume peu résolu au Skeletal Mesh. [Meat Cube](https://github.com/EvelynSchwab/Chaos-flesh-meat-cube) illustre le montage. Le test d’export existant vérifie les indices, unités et orientation du cas à paroi fixe. Cet export v1 exclut les régions multiples et les ancres mobiles. Pour essayer le bloc dans UE, prévoir un contrat distinct préservant les propriétés par élément et la trajectoire, vérifier leur lecture dans Dataflow puis comparer le mouvement des mêmes marqueurs à charge identique. Aucun résultat natif Flesh ou MetaHuman dans cette série.

## Contact symétrique multicouche et frises

Depuis tools/unreal/physics, lancer `python paired_press.py SORTIE` puis `python paired_strips.py SORTIE` avec NumPy, SciPy et Matplotlib. Refaire avec `--fine` puis séparément `--fat 0.4`, chaque série dans un dossier neuf. Conserver pour chaque expérience les frises à échelle fixe, les tableaux NPZ et les mesures JSON hors Git.

Le bras est un manchon sur noyau fixé. Le profil fessier est un dôme thoracique élargi. Ces géométries synthétiques ne sont pas des régions extraites d’un MetaHuman. Les indices restent fixes dans chaque série. La frise suit une section matérielle médiane, l’étirement du bras est longitudinal et hors du plan de coupe. Les couleurs indiquent les couches nominales, les coefficients varient progressivement dans les éléments.

Deux corps identiques en miroir sous gravité tangentielle permettent de résoudre une seule moitié avec borne unilatérale au plan de symétrie. Le NPZ contient cette moitié dans le repère du plan. Pas de friction, de glissement entre couches, d’inertie ni de rebond. Six équilibres indépendants avec initialisation par l’état précédent. Repos sans gravité, gravité, étirement des supports de 6 %, retour des supports à leur taille initiale et compression de 2 puis 6 mm par côté, enfin séparation sous gravité. La réaction est celle d’un côté.

| Région | Réaction à 6 mm en N (base / fin / base avec graisse 40 %) | J minimal fin à 6 mm |
|---|---|---|
| Bras | 40,27 / 43,75 / 32,66 | 0,729 |
| Fessier | 12,33 / 12,17 / 9,57 | 0,861 |
| Poitrine | 9,89 / 9,51 / 7,76 | 0,832 |

Rejeter inversion, pénétration, dérive des attaches ou défaut de convergence. Examiner séparément réaction, variation de volume, étirements principaux, retour à l’équilibre, affaissement et surface des facettes entièrement aplaties. Cette dernière mesure est sensible au maillage (bras à 6 mm, zéro facette complète sur grille de base malgré la réaction). Aucune validation physiologique. Pour des volumes différents il faudra un contact bilatéral entre surfaces indépendantes, avec transfert vers les indices de la topologie cible.

## Rebond dynamique sur le même plan de symétrie

Depuis tools/unreal/physics, lancer `OPENBLAS_NUM_THREADS=1 python paired_motion.py SORTIE` puis `python paired_video.py SORTIE` (Pillow, Matplotlib, ffmpeg). 0,8 s simulée, sorties à 200 Hz, lecture à 25 images/s. Le solveur CPU part de l’équilibre sous gravité. Masse concentrée, élasticité néo-hookéenne, Euler symplectique, amortissement massique 18 s⁻¹, projection sans friction et vitesse normale annulée au contact. La réaction est une impulsion cumulée sur 5 ms divisée par cet intervalle.

Sur les volumes synthétiques de base, inversion au fessier à 10 et 16 kHz. À 32 kHz les trois séquences se terminent, avec forces maximales moyennées de 40,57 N (bras), 12,83 N (fessier) et 10,07 N (poitrine). Pas de convergence démontrée ni de qualification anatomique, Unreal ou temps réel. Le graphique suit le premier sommet le plus avancé au repos stabilisé après la fin du retrait.

## Extraction régionale depuis un corps local

Depuis tools/unreal/physics, lancer `python regional_shell.py corps.obj zone.json zone.npz`. Utiliser un OBJ au repos avec UV, triangles ou quads orientés vers l’extérieur et repère droit Y haut. Le JSON contient sha256 (empreinte du fichier OBJ), region (nom et côté), frame (RH_Y_UP_cm ou RH_Y_UP_m), faces (indices de polygones à partir de zéro) et thickness_mm (trois épaisseurs locales peau, graisse, muscle). Exemple synthétique testé sur une grille courbe de 64 quads avec [1,5,8] mm.

Les faces sont triangulées uniquement pour le proxy. Les premiers nœuds correspondent à source_vertices, chaque triangle conserve source_faces et corner_uv. Les couches sont déduites par décalage suivant les normales du patch. Vérifier les frontières, les auto-intersections distantes, les supports osseux et les attaches avant simulation. Le contrôle local des tétraèdres ne certifie ni l’origine MetaHuman ni la physiologie. Garder les sorties hors dépôt.

## Anny — régions et augmentation de poitrine

Pilote reproductible `tools/unreal/physics/anny_regions.py`, NumPy seul après génération. Anny 0.6.2, exports par `anny_corps.py`, âge 30 ans, stature 175 cm, autres curseurs par défaut. Deux témoins avec `anny_genre` à 0 et 1, puis deux variantes avec `anny_poitrine` à 1 au lieu de 0,5. Ce curseur modifie la forme au repos, sans simuler une pression interne. La « fermeté » Anny est également un paramètre de forme, pas un module mécanique.

```sh
python tools/unreal/physics/anny_regions.py SORTIE_NEUVE TEMOIN_0/corps_anny.npz TEMOIN_1/corps_anny.npz POITRINE_0/corps_anny.npz POITRINE_1/corps_anny.npz
```

Les sélections sont des petits patches du côté X positif, délimités sur le premier témoin par composante connexe dans une boule autour d'une face repère. Bras 43 faces, fessier 35, poitrine 188. Ce sont des régions exploratoires, pas une segmentation anatomique complète. Les quatre corps conservent 13 718 sommets et 27 420 triangles. L'empreinte de connectivité est verrouillée par le pilote. Indices de surface et UV sont conservés. Le rapport local enregistre les sélections, empreintes des fichiers, réglages et contrôles, y compris les refus. Les volumes générés restent hors Git et `qualified=false`.

| Corps | Poitrine peau/graisse/muscle [1,5,8] mm | [1,3,4] mm | [0,5;1;1,5] mm |
|---|---|---|---|
| Genre 0, témoin | accepté localement | accepté localement | accepté localement |
| Genre 1, témoin | refus, 14 tétraèdres retournés | refus, 5 retournés | accepté localement |
| Genre 0, poitrine 1 | accepté, forme inchangée | accepté, forme inchangée | accepté, forme inchangée |
| Genre 1, poitrine 1 | refus, 14 retournés | refus, 4 retournés | accepté localement |

Bras et fessier passent les trois épaisseurs sur les quatre exports. Total 32 constructions acceptées localement sur 36, dont les doublons du genre 0 où le curseur poitrine n'a aucun effet. Sur le patch poitrine du genre 1, le déplacement maximal entre témoin et variante atteint 86,93 mm, avec 22,20 mm de déplacement moyen vers l'avant. Ce sont des déplacements de sommets, pas une mesure de volume. L'augmentation est bien produite par Anny. Elle ne résout pas les inversions du proxy épais. Ne pas diminuer automatiquement les épaisseurs pour masquer les refus.

Prochaine étape sur cette poitrine augmentée : corriger la construction du volume au voisinage des fortes courbures, contrôler les intersections globales, définir les attaches thoraciques puis effectuer l'indentation. Les couches issues de normales ne constituent pas encore des muscles, une graisse ou une peau anatomiquement validés. Aucune dynamique Anny ni exécution native Chaos Flesh dans ces essais.

### Suite sur Anny à poitrine augmentée

`anny_indentation.py REFERENCE.npz MODIFIE.npz SORTIE_NEUVE` compare les normales du patch et du corps complet, puis impose trois petits déplacements sur le proxy mince. Référence = premier témoin genre 0 ; modifié = genre 1 avec poitrine 1. Les mêmes 188 faces sont conservées. Sur [1,5,8] mm, les normales du corps complet donnent 17 inversions contre 14 pour le patch. Sur [1,3,4], quatre dans les deux cas. Sur [0,5;1;1,5], aucune. Cette modification des normales ne résout donc pas le problème des couches épaisses.

Pilote mécanique sur le proxy mince uniquement, FEM linéaire P1, Poisson 0,4, modules illustratifs peau/graisse/muscle 60/8/30 kPa. Face interne entièrement fixée ; sommets extérieurs dans un disque projeté de rayon 15 mm déplacés vers l'arrière. Déplacements imposés de 0,025 / 0,05 / 0,1 mm : J minimal 0,98316 / 0,96633 / 0,93267, aucune inversion et erreur des supports nulle. Ce calcul vérifie une petite déformation du proxy extrait. Il ne contient pas de contact avec un indenteur, de gravité, de relaxation ni de soutien thoracique anatomique. Les trois couches restent nominales. Aucun réalisme physiologique ou résultat sur poitrine entière établi.

## Suite — volume fermé de la région Anny augmentée

Voir [les résultats et le protocole détaillés](ANNY_VOLUME_FERME.md) : support intérieur inféré, contrôle modal et sensibilité aux attaches, reconstruction sans gravité et contact quasi statique jusqu'à 10 mm. Ce candidat remplace l'extrusion pour l'étude mécanique régionale ; aucune qualification anatomique.
