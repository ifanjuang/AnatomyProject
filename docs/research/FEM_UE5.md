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
