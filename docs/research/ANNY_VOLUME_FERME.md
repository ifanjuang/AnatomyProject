# Anny modifié — volume fermé et protocole mécanique

Suite de [l'avis physique](PHYSIQUE_AVIS.md), sur la branche de travail. Résultats CPU, NumPy et SciPy, aucune qualification anatomique, MetaHuman ou Unreal.

## Construction et provenance

Entrées : exports `anny_corps.py` Anny 0.6.2, témoin genre 0 et variante adulte genre 1 avec poitrine 1, âge 30 ans et stature 175 cm. Sélection identique de 188 triangles, 107 sommets. Il s'agit d'une région de poitrine, pas d'une segmentation de toute la poitrine. La surface extérieure et ses UV restent indexés dans la source.

À la place d'un décalage suivant les normales, les sommets intérieurs sont contractés vers un centre inféré, placé 30 mm derrière le Z minimal de la région. La fraction intérieure fixe l'étendue du support. Les prismes entre surfaces homologues sont tétraédrisés avec diagonales cohérentes. Le volume comprend une surface intérieure et des parois latérales. Ce support contracté n'est pas une paroi thoracique anatomiquement segmentée. Les vérifications locales et topologiques ne prouvent pas l'absence d'intersections globales.

## Reproduction

Utiliser des dossiers de sortie neufs. Les sources et résultats restent hors Git.

```sh
OPENBLAS_NUM_THREADS=1 python tools/unreal/physics/anny_closed.py TEMOIN.npz MODIFIE.npz SORTIE_MODES
OPENBLAS_NUM_THREADS=1 python tools/unreal/physics/anny_protocol.py TEMOIN.npz MODIFIE.npz SORTIE_PROTOCOLE
```

`anny_closed.py` produit un NPZ, les contrôles de qualité, huit modes et des trajectoires modales relatives au support. `anny_protocol.py` compare trois supports, trois raffinements radiaux, reconstruit un état sans gravité et exécute le contact avec un plan rigide puis sa séparation. Les erreurs de reconstruction sont enregistrées ; le contact est bloqué si la reconstruction n'atteint pas 0,1 mm RMS.

## Résultats

Matériau homogène illustratif E = 8 kPa, Poisson 0,45, densité 1 000 kg/m³. Masse et rigidité ne sont pas identifiées sur une personne. La fraction de contraction 0,25 / 0,50 / 0,75 donne respectivement f1 = 1,99 / 4,97 / 13,45 Hz avec trois cellules radiales. La sensibilité aux attaches est majeure. Le support intermédiaire sert de candidat d'étude ; sa proximité avec un ordre de grandeur publié ne constitue pas une validation.

Sur ce candidat, les raffinements 3 / 5 / 7 cellules donnent 4,9668 / 4,6267 / 4,4863 Hz. Écart de 3,03 % entre les deux derniers. La surface reste identique : il ne s'agit pas d'une convergence complète en espace. Les modes sont calculés autour du repos sans contrainte, pas autour de l'équilibre précontraint. Les contrôles locaux passent sur les trois volumes.

La reconstruction non linéaire sans gravité atteint les erreurs successives 6,0755 / 0,4703 / 0,2104 / 0,02125 mm RMS au rechargement. Formulation néo-hookéenne stable du module existant et attaches fixes. Ce résultat contrôle la cohérence inverse/directe du même modèle ; il ne valide pas l'état naturel d'Anny.

| Avancée du plan depuis la surface rechargée | Réaction | J minimal |
|---|---|---|
| 2 mm | 0,3851 N | 0,8488 |
| 5 mm | 1,6063 N | 0,8341 |
| 10 mm | 4,5941 N | 0,7963 |

Aucune inversion ni pénétration du plan détectée. Résidu projeté maximal 1,66e-5 N. Après retrait, écart RMS à l'équilibre initial 1,17e-5 mm. Contact sans friction, quasi statique, entre le volume et un plan ; aucune conclusion sur le contact entre deux volumes indépendants.

Les essais modaux utilisent huit modes, un amortissement relatif de 0,2 imposé et un témoin sans amortissement. La translation à vitesse constante n'introduit aucune déformation dans ces coordonnées relatives. Le relâchement amorti dissipe l'énergie ; le témoin permet de mesurer la dérive de l'intégrateur. La chute libre annule la charge gravitaire relative et laisse décroître la déformation initiale. Ces propriétés du modèle réduit ne constituent pas une vérification indépendante d'un intégrateur FEM avec attaches mobiles. Une reconstruction à un seul mode est comparée aux huit modes ; ce n'est pas encore un oscillateur identifié sur mesures réservées.

## Nouvelle priorité issue de la relecture

Le complément evolved-bra ajouté à PHYSIQUE_AVIS après ces calculs propose un banc plus complet. Évaluer sa reproductibilité et ses exigences matérielles avant de développer davantage ce candidat radial. Les essais ci-dessus restent des contrôles comparatifs ; ils ne remplacent pas cette évaluation.

## Critères et étapes restantes

- Zéro tétraèdre retourné au repos et pendant les états acceptés ; qualité locale selon `mesh_qualification`.
- Reconstruction : moins de 0,1 mm RMS, seuil numérique provisoire.
- Équilibre de contact : résidu projeté inférieur à 1e-4 N, absence de pénétration et d'inversion.
- Raffinement : objectif provisoire de moins de 5 %, à compléter par un raffinement tangentiel et les mêmes marqueurs matériels.

Avant extension : vérifier les intersections globales, définir une vraie paroi thoracique et des attaches anatomiques, évaluer les modes autour de l'équilibre chargé et le verrouillage volumique. Ensuite comparer les compartiments et un contact bilatéral entre volumes différents. Les couches anatomiques, les mesures expérimentales réservées, le contact dynamique et Chaos Flesh natif restent à réaliser. Aucun exécutable Unreal n'a été trouvé dans le workspace. Les résultats actuels ne permettent pas de qualifier ces étapes.
