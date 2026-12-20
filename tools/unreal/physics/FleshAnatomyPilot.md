# Gravité, amortissement et limites anatomiques

## Pose de référence et gravité

Le squelette, le crâne et la mandibule restent cinématiques dans la pose reconstruite. Le test de pression sans gravité sert de référence pour comparer les solveurs. Pour le test sous gravité terrestre, orienter la gravité suivant −Y dans le proxy Newton en mètres et suivant −Z dans UE, avec une magnitude de 9,81 m/s², soit 981 cm/s². Laisser le proxy se stabiliser avant la pression. Comparer les déplacements au repos stabilisé sous gravité et les conserver distincts du déplacement qu’entraîne l’activation de la gravité. Pour transférer l’effet au rendu, vérifier d’abord le raccord entre la forme observée et ce repos mécanique, afin de préserver la morphologie déjà reconstruite.

Il faut comparer les deux solveurs dans le même repère, avec les mêmes ancres et la même charge. Chaos Flesh expose des paramètres d’amortissement et de masse par particule. Newton VBD accepte un coefficient visqueux par tétraèdre. Calibrer les deux sur la même courbe de déplacement et de retour. [Simulation Chaos Flesh](https://dev.epicgames.com/documentation/en-us/unreal-engine/chaos-flesh-overview?application_version=5.9) · [Newton VBD](https://newton-physics.github.io/newton/1.8.0/solvers/vbd.html)

## Amortissement et rebond par région

La masse, la raideur, l’épaisseur mobile et la souplesse de l’attache déterminent l’amplitude et la fréquence du rebond. L’amortissement détermine en grande partie la vitesse de décroissance. Utiliser les champs d’attache, de souplesse et d’amortissement interpolés du Baker comme points de départ. Le champ `damping` du Baker est une valeur de contrôle normalisée. Allouer les coefficients du solveur au moyen d’un étalonnage explicite et conserver des transitions continues entre zones.

| Région | Support et comportement à vérifier |
|---|---|
| Avant-bras et zones proches de l’os | Noyau fixe, faible épaisseur mobile et gradient d’attache sous la peau. Cas simple pour vérifier la pression et le relâchement. |
| Bras, abdomen, cuisse | Compartiments mous distincts, avec masses et attaches propres à la zone et au sujet. Mesurer l’oscillation et la propagation près de la frontière. |
| Joues | Tissu mobile au-dessus du crâne et de la mandibule. Prévoir une attache progressive autour des zones qui bordent la bouche. |
| Pommettes, contour des orbites et du nez | Distinguer le support osseux rigide de la couche des tissus de surface. Limiter la pince ou le glissement près du support. Garder les globes et les dents dans leurs couches propres. |
| Cheveux | Garder les racines liées au cuir chevelu. La gravité, la flexion, l’amortissement et les collisions des mèches se règlent sur un groom ou un proxy séparé. Les collisions de tête et épaules servent de premier contrôle. Une chevelure reconstruite en splats garde sa propre correspondance au groom si elle est animée ultérieurement. |

Sur le visage, les coefficients issus du rig MHR sont des priors. Le maillage GNM ou Pixel3DMM représente la surface visible. Un support interne simplifié peut servir pour les collisions après vérification de son espacement et de son orientation dans la pose reconstruite. Définir les ancrages profonds et une collision interne pour éviter la traversée du support. Examiner le profil de la joue et le contour de la pommette au repos et au maximum de compression. Le premier pilote garde les expressions et la mâchoire figées. [Profil mécanique du Baker](../../sapiens_physics_baker/sphysics/workers/physics_proxy.py) · [Démarrage de la simulation Groom dans UE](https://dev.epicgames.com/documentation/en-us/unreal-engine/hair-simulation-and-rendering-quick-start-guide-in-unreal-engine?application_version=5.9)

## Mesures du pilote

Comparer la position stabilisée sous gravité, le pic de déplacement, l’oscillation après relâchement et la dérive des points fixes. Déplacer la sonde au centre puis près d’une attache. Pour le visage, mesurer aussi la distance au support rigide et l’éventuelle traversée locale. Pour les cheveux, vérifier les racines, le contact avec la tête et les épaules et le retour après un mouvement contrôlé. Les réglages du bloc synthétique servent à caractériser le solveur. Un réglage par personne demande une mesure indépendante.

### Essais Newton sur le bloc synthétique

Le runner sans contact accepte `--gravity 9.81` et les coefficients de région, par exemple `--region-damping 10 20 --region-damping 20 600`. Les valeurs par défaut préservent les essais sans gravité ni amortissement explicite. Les résultats se rapportent aux deux régions couplées du volume Gmsh de 760 tétraèdres, à raideur et densité uniformes. Les ancrages demeurent fixes et leur dérive est restée inférieure à 4 nm sur les trois essais de 150 pas.

| Essai | Mesure |
|---|---|
| Gravité à partir du repos géométrique | Après 500 ms, déplacement vertical moyen de la surface supérieure de −0,70 mm en zone 10 et −0,97 mm en zone 20. La zone 20 continue de descendre à la fin de la fenêtre. |
| Relâchement de 2,50 mm sans gravité, à 20 Pa·s dans les deux régions | En zone 20, dépassement positif maximal de 0,40 mm. |
| Même relâchement, à 600 Pa·s dans la seule zone 20 | La zone 20 revient sans dépassement positif sur 500 ms et garde un écart de 0,054 mm à la fin. Le dépassement dans la zone voisine passe de 0,41 à 0,10 mm, du fait du couplage mécanique. |

Ces coefficients volontairement contrastés illustrent la réponse du solveur. Le choix du pas, de la résolution et de la proximité des ancrages fait partie de la vérification d’un profil.

## État du test natif Chaos Flesh

L’archive officielle du tutoriel Epic a été téléchargée et son contenu inspecté. Elle contient les assets Starfish et Emil, avec leurs maillages squelettiques, leurs animations et leurs matériaux. Son inventaire ne contient ni projet `.uproject` ni niveau `.umap` exécutable. Le tutoriel appelle à créer un projet vide, puis à y préparer le Flesh Asset et la collision. Les dépôts publics examinés ne fournissent pas de scène de référence UE5.9 adaptée à ce test. L’éditeur UE5.9 est absent du Cloud courant. Le premier contrôle sur la machine Windows consiste à ouvrir la scène locale, vérifier le plugin Chaos Flesh installé et confirmer que le volume de référence se déforme avec les ancres immobiles. Le projet peut ensuite rejouer la sonde de comparaison, avec captures au repos, en compression et après retrait.

[Exemple et instructions officiels d’Epic](https://dev.epicgames.com/documentation/en-us/unreal-engine/chaos-flesh-quickstart?application_version=5.9) · [Pilote de pression et protocole Newton / Chaos Flesh](RegionalBoundaryPilot.md)
