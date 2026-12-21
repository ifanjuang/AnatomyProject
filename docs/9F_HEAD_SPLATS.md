# 9F — Splats de tête : peau sur maillage, juge de profondeur, rideaux

Statut : expérimental, mesuré sur 3 sujets de test (A, B, C). Le code tourne dans le
worker externe (voir [9F_HEAD_WORKER.md](9F_HEAD_WORKER.md)) ; ce document décrit les
méthodes, les réglages par défaut retenus et les valeurs mesurées. Aucune photo, aucun
chemin, aucune sortie n'est versionné. Les flags `metric_validated`,
`independent_view_validated`, `geometry_published` et `F_ready` restent à `false`.

## Problème : « vers », « dents » et rideaux vus de biais

Les splats tirés d'une seule photo (Sapiens2 pointmap ou SHARP) sont bons de face et se
dégradent dès qu'on tourne :

| Cause | Effet vu de biais |
|---|---|
| Une seule profondeur par pixel ; au bord d'un objet le réseau donne des valeurs intermédiaires | rampe entre premier plan et fond (« rideau ») |
| Correction de profondeur le long du rayon de la caméra (rayons quasi parallèles) | chaque erreur devient un trait vers l'arrière : peigne, « dents » |
| Pointmap Sapiens2 calculée vers 1024 px puis agrandie en bilinéaire | quelques pixels de profondeur intermédiaire à chaque bord |
| Bruit de la pointmap (~0,4 mm), égal à l'écart entre voisins au pas 2 (0,44 mm) | normales des surfels quasi aléatoires (médiane 51° des normales FLAME ; 44 % des surfels du visage à \|cos\| < 0,25 du rayon) : « vers » sombres |
| Cheveux semi-transparents | mèches mêlées au fond, qui partent vers l'arrière |
| Recalage sur FLAME interpolé au contour du visage | points du bord tirés le long d'une rampe |

Lisser la profondeur (σ 1,5 ou 3 cases) ou orienter les surfels sur une surface lissée
(3 mm : 40° d'erreur médiane ; 6 mm : 30°) réduit peu le problème ; retirer les surfels
rasants troue la tête partout. Ces options existent, désactivées par défaut.

## Méthode retenue : peau sur le maillage recalé (`peau_splats = maillage`, défaut)

1. FLAME de la tête (forme Pixel3DMM au repos) subdivisé deux fois (79 936 sommets),
   mêmes subdivisions pour la géométrie et les UV.
2. Chaque sommet est poussé le long de sa normale vers la peau Sapiens2 recalée
   (médiane locale dans 3 mm, borne ±8 mm, 10 itérations de lissage par arêtes).
3. Surfels échantillonnés sur ce maillage, 10 fois plus denses sur les faces vues de face
   (hors cheveux et fond) : ~0,26–0,29 mm d'espacement sur le vu, ~0,8–0,9 mm ailleurs.
   Normales = normales du maillage : plus de « vers ».
4. Couleur : pixel de la photo là où elle voit la surface (dans 12 mm de la surface
   avant, hors cheveux et fond) ; ailleurs albedo (FreeUV) comblé, avec un gain calé sur
   la photo.
5. Yeux : la paupière FLAME ne suit pas l'ouverture réelle ; dans le contour des yeux
   (MediaPipe ×1,35) on garde les splats Sapiens2 et on retire les surfels du maillage.
6. Nez : le nez FLAME dépasse moins que le vrai ; son flanc éloigné, vu de biais, prenait
   les pixels de l'œil voisin. Dans le contour du nez vu sur la photo (MediaPipe ×1,15,
   fondu), la photo ne colore que les faces bien tournées vers la caméra (poids de 0 à
   cos 0,35 à 1 à cos 0,65), sinon la texture.
7. Assemblage hybride : peau = maillage ; cheveux = Sapiens2 ; SHARP garde ce qui est
   hors du maillage ou derrière ; les surfels passant devant des mèches vues sur la
   photo sont retirés.

### Valeurs mesurées

Juge des splats (rendu depuis la caméra de la photo principale ; trous = part de pixels
vides en tournant) :

| Sujet | Couche | Splats | Taille | psnr peau | Trous |
|---|---|---|---|---|---|
| A | hybride peau Sapiens2 | 457 k | 24,4 Mo | 33,09 | 0,3 % |
| A | hybride peau maillage | 961 k | 51,3 Mo | 33,13 | 0,3 % |
| B | hybride peau Sapiens2 | 332 k | — | 34,3 | 1,6 % |
| B | hybride peau maillage | 909 k | 48,5 Mo | 32,8 | 1,8 % |
| C | hybride peau maillage | 869 k | 46,4 Mo | 34,3 | 1,1 % |

Juge de profondeur (ci-dessous), erreur des repères en % de la distance inter-iris,
toutes les autres photos du sujet (plus bas = mieux) :

| Sujet | Couche | Tous sauf bouche | Contour | Nez |
|---|---|---|---|---|
| A | hybride peau Sapiens2 | 5,9 | 9,0 | 3,2 |
| A | hybride peau maillage | 5,5 | 7,4 | — |
| B | hybride peau Sapiens2 | 6,2 | 13,2 | 5,4 |
| B | hybride peau maillage | **3,9** | **7,0** | **3,6** |
| C | splats Sapiens2 seuls | 14,5 | 26,1 | 10,4 |
| C | splats SHARP seuls | 9,9 | 16,2 | 8,3 |
| C | hybride peau maillage | **8,1** | **14,5** | **3,2** |

Les autres photos du sujet C sont très différentes (sourire, angle, petites images) :
ses valeurs classent les couches, elles ne mesurent pas une précision absolue.

Coût : 2 à 3 fois plus de splats qu'avec la peau Sapiens2 ; un peu plus doux de face sur
B (psnr 32,8 contre 34,3). En échange : plus de dents sous le menton ni de rideaux de
peau ; dos et cou fermés.

## Juge de profondeur

Rend les splats depuis la caméra de chacune des **autres** photos (pose déduite du repère
FLAME de chaque vue : `p_n = (p_0 − o_0) · R_0 R_nᵀ + o_n`), compose le rendu sur la
photo, détecte les repères MediaPipe et compare à ceux de la photo, par groupe (contour,
nez, yeux, sourcils ; bouche exclue car l'expression change), en % de la distance
inter-iris. Les premières versions (corrélation de phase, flot optique DIS) ne mesuraient
rien d'utile et ont été remplacées.

Usage : il ne vaut que si le sujet a au moins deux photos ; une seule photo ne peut pas
juger sa propre profondeur.

## Corrections des rideaux (options, désactivées)

Ajoutées au générateur de splats Sapiens2 :

| Option | Effet |
|---|---|
| `net` | sur les vrais bords (changement de classe ou bord du détourage), chaque pixel est remis du côté le plus proche (min ou max d'une fenêtre ~ facteur d'agrandissement), comme un agrandissement au plus proche |
| `rampe` | retire les points dont la pente (sur profondeur lissée) dépasse `rampe` fois l'empreinte du pixel, hors peau (la peau a de vraies pentes) |
| `conformer_peau_seule` | le recalage FLAME ne tire que la peau ; cheveux et bords gardent le relief Sapiens2 (fondu sur 6 px) |

Mesure (`net` auto, `rampe` 6, `conformer_peau_seule`), juge de profondeur, tous sauf
bouche : A 5,9 → 5,7 ; B 3,7 → 3,9. Visuellement : un peu moins de rideaux dans les
cheveux de côté, remplacés par des trous ; hybride presque inchangé puisque la peau vient
déjà du maillage. Un premier réglage (rampe 4, appliquée aussi à la peau) trouait tout le
visage. Conclusion : gardées en options ; une seule photo ne voit pas les cheveux de côté
et de dos, on ne peut que les retirer ou les garder.

## Studio

Rendus du maillage : PBR (albedo, normal, roughness, specular, SSS approché ; une case
par map), simple (albedo + lumière diffuse), unlit (texture photo : la photo maître
projetée, éclairage compris, complétée par l'albedo calé), argile (forme seule) ; arêtes
du maillage en option. Le SSS est une approximation (lumière rouge diffuse pondérée par la
map SSS), pas une diffusion sous la surface.

## Réglages qui dépendent du sujet

Le curseur `conformer` (recalage des splats sur FLAME) n'a pas d'optimum commun : A est
meilleur à 1,0 (4,92 contre 6,24 à 0) ; B à 0,35 (3,70 contre 6,26 à 1,0). Le défaut
reste 0,7 ; un choix automatique par le juge de profondeur est possible quand le sujet a
plusieurs photos.

La photo principale (`--principale`) décide de la forme, de la caméra des splats et de la
texture photo ; sans elle, le worker prend la plus de face.

## Évaluation GNM (google/GNM v3.0.0, Apache-2.0)

Modèle de tête de type FLAME (17 821 sommets, dents, yeux, UV UDIM), ajusté localement
sur une photo du sujet A. Forme neutre proche de Pixel3DMM : distance inter-yeux 58,8
contre 60,8 mm, yeux-bouche 67,0 contre 69,8 mm, nez 31,8 contre 33,1 mm ; profils quasi
superposés. Non branché.

## Suite

1. Affiner la forme du maillage avec toutes les photos (repères, silhouettes, normales
   Sapiens2 de chaque vue) : c'est la cause restante du nez et du contour.
2. Optimisation photométrique gsplat multi-photos des surfels accrochés au maillage
   (couleur, taille, faible déplacement), jugée sur les vues non utilisées.
3. Yeux en maillage (globes et texture d'iris) au lieu des splats Sapiens2 : voir [9F_HEAD_EYES.md](9F_HEAD_EYES.md).
4. Coque de cheveux sur le crâne, puis mèches.
