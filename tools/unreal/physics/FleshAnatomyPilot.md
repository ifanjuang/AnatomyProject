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
| Hanches et fessiers | Bassin et fémurs fixes dans la pose de départ. Le volume des fessiers et les tissus sur le côté de la hanche se déforment autour de ces supports. Prévoir une transition progressive vers l’abdomen et la cuisse. |
| Poitrine | Ancrer les tissus de chaque côté à la paroi thoracique avec une attache progressive. Les tissus superficiels répondent au poids et au relâchement. Le soutien d’un vêtement, lorsqu’il existe, constitue une contrainte distincte. |
| Muscles | Pour le comportement passif, lier les extrémités du volume musculaire à leurs attaches et laisser le ventre musculaire se déformer. Une direction de fibres peut rendre le matériau plus résistant à l’étirement dans un axe. La contraction active demande des volumes musculaires, des zones d’origine et d’insertion, un champ de fibres et un signal d’activation qualifiés. |
| Joues | Tissu mobile au-dessus du crâne et de la mandibule. Prévoir une attache progressive autour des zones qui bordent la bouche. |
| Pommettes, contour des orbites et du nez | Distinguer le support osseux rigide de la couche des tissus de surface. Limiter la pince ou le glissement près du support. Garder les globes et les dents dans leurs couches propres. |
| Cheveux | Garder les racines liées au cuir chevelu. La gravité, la flexion, l’amortissement et les collisions des mèches se règlent sur un groom ou un proxy séparé. Les collisions de tête et épaules servent de premier contrôle. Une chevelure reconstruite en splats garde sa propre correspondance au groom si elle est animée ultérieurement. |

Sur le visage, les coefficients issus du rig MHR sont des priors. Le maillage GNM ou Pixel3DMM représente la surface visible. Un support interne simplifié peut servir pour les collisions après vérification de son espacement et de son orientation dans la pose reconstruite. Définir les ancrages profonds et une collision interne pour éviter la traversée du support. Examiner le profil de la joue et le contour de la pommette au repos et au maximum de compression. Le premier pilote garde les expressions et la mâchoire figées. [Profil mécanique du Baker](../../sapiens_physics_baker/sphysics/workers/physics_proxy.py) · [Démarrage de la simulation Groom dans UE](https://dev.epicgames.com/documentation/en-us/unreal-engine/hair-simulation-and-rendering-quick-start-guide-in-unreal-engine?application_version=5.9)

Dans le proxy actuel, la classification mécanique du Baker regroupe notamment le thorax et le bassin dans `REGION_TORSO`. Pour régler ces zones indépendamment, construire des sous-domaines continus ou des champs locaux appariés au sujet, avec provenance, ancrages et transitions qualifiés. Le modèle MHR fournit le support et la pose. Le champ de tissus existant propose des couches et des modules directionnels illustratifs. Les épaisseurs, la raideur et le soutien des vêtements dépendent du sujet et de la pose. [Classification du proxy](../../sapiens_physics_baker/sphysics/workers/physics_proxy.py) · [Champ de tissus](tissue_field.py) · [Feuille de route musculaire](../../sapiens_physics_baker/docs/CHAOS_FLESH_ROADMAP.md#active-muscles-later-phase)

[Audit des briques anatomiques et plan de détail par région](../../../docs/research/ANATOMY_REGION_REUSE.md)

### Fermeté, récupération élastique et volume

| Propriété observable | Mesure et réglage |
|---|---|
| **Fermeté** | Déplacement pour une même force et une même direction, ou pente locale de la courbe force-déplacement. Dépend du matériau, de l’épaisseur, des ancrages et de la pose de départ. Le module de Young est une entrée du matériau. |
| **Récupération élastique** | Part de la déformation qui disparaît au relâchement. Mesurer l’écart à la forme de référence stabilisée sous la même gravité. Le matériau élastique de base du pilote retrouve son repos après le transitoire, à la précision du solveur. |
| **Amortissement** | Décroissance des oscillations après le relâchement. Un amortissement élevé peut prolonger le retour quand le système devient suramorti. |
| **Préservation du volume** | Mesurer le gonflement latéral et la variation de volume pendant la charge. L’entrée actuelle prend un coefficient de Poisson commun à tout le cas et permet déjà de faire varier le module de Young par tétraèdre. Avec Poisson fixe, changer Young fait varier la résistance au cisaillement et à la compression volumique ensemble. |

Construire des gradients de propriétés autour des supports rigides. Par exemple, raccorder les tissus mobiles de la poitrine à la paroi thoracique et ceux de la hanche au bassin par des transitions continues. Pour le muscle, la comparaison doit préciser la direction de charge. Le champ directionnel du dépôt sert de référence, et le pilote Newton actuel emploie des matériaux isotropes. Pour chaque zone, définir les propriétés du matériau et les ancrages à partir de leurs propres observations ou de priors déclarés. [Contrat matériaux](nedo_case.py) · [Champ de tissus](tissue_field.py) · [Transitions](material_field.py)

## Mesures du pilote

Comparer la position stabilisée sous gravité, le pic de déplacement, l’oscillation après relâchement et la dérive des points fixes. Déplacer la sonde au centre puis près d’une attache. Pour le visage, mesurer aussi la distance au support rigide et l’éventuelle traversée locale. Pour les cheveux, vérifier les racines, le contact avec la tête et les épaules et le retour après un mouvement contrôlé. Les réglages du bloc synthétique servent à caractériser le solveur. Un réglage par personne demande une mesure indépendante.

Pour le bassin et le thorax, établir le repos sous gravité, puis appliquer une sollicitation locale contrôlée et la relâcher. Mesurer séparément la réponse verticale et latérale, la décroissance et le mouvement transmis aux sous-domaines voisins. Vérifier les volumes occupés par les supports rigides et les zones d’attache. Une fois stabilisé, un tissu passif au repos doit cesser d’osciller.

### Essais Newton sur le bloc synthétique

Le runner sans contact accepte `--gravity 9.81` et les coefficients de région, par exemple `--region-damping 10 20 --region-damping 20 600`. Les valeurs par défaut préservent les essais sans gravité ni amortissement explicite. Les résultats se rapportent aux deux régions couplées du volume Gmsh de 760 tétraèdres, à raideur et densité uniformes. Les ancrages demeurent fixes et leur dérive est restée inférieure à 4 nm sur les trois essais de 150 pas.

| Essai | Mesure |
|---|---|
| Gravité à partir du repos géométrique | Après 500 ms, déplacement vertical moyen de la surface supérieure de −0,70 mm en zone 10 et −0,97 mm en zone 20. La zone 20 continue de descendre à la fin de la fenêtre. |
| Relâchement de 2,50 mm sans gravité, à 20 Pa·s dans les deux régions | En zone 20, dépassement positif maximal de 0,40 mm. |
| Même relâchement, à 600 Pa·s dans la seule zone 20 | La zone 20 revient sans dépassement positif sur 500 ms et garde un écart de 0,054 mm à la fin. Le dépassement dans la zone voisine passe de 0,41 à 0,10 mm, du fait du couplage mécanique. |

Ces coefficients volontairement contrastés illustrent la réponse du solveur. Le choix du pas, de la résolution et de la proximité des ancrages fait partie de la vérification d’un profil.

### Comparaison de fermeté sous la même charge

Sur le même bloc de 760 tétraèdres, chaque variante reçoit sa propre charge de gravité de 9,81 m/s². La densité de 1 000 kg/m³, le coefficient de Poisson de 0,4, le coefficient visqueux de 40 Pa·s, la topologie et les ancrages restent identiques. Chaque calcul comporte 240 pas à 300 Hz sous charge, puis 240 pas sans gravité à partir de la configuration chargée quasi stationnaire et à vitesse initiale nulle.

| Module de Young du bloc | Affaissement vertical moyen de la zone 20 à la fin de la charge |
|---|---:|
| 20 kPa dans les deux zones | 0,694 mm |
| 20 kPa en zone 10, 40 kPa en zone 20 | 0,364 mm |
| Transition continue de 20 à 40 kPa entre X = 40 et 80 mm | 0,365 mm |

Le changement de module réduit l’affaissement de la zone 20 d’environ 47 % dans ce montage. Les trois variantes retrouvent leur repos à la précision numérique de l’essai après retrait de la charge, avec une dérive des points d’ancrage inférieure à 4 nm. La transition donne un affaissement moyen proche de la frontière abrupte dans ce montage. Cet indicateur ne qualifie pas les contraintes locales à l’interface. Les modules testés sont des valeurs synthétiques.

## Contrôle du découpage du torse sur le proxy MHR

Le [script de contrôle](torso_region_weights.py) découpe les sommets que le Baker classe dans le torse en sept zones pondérées. Il distingue le thorax, la poitrine gauche et droite, l’abdomen, le bassin et les deux hanches. Les poids se mélangent progressivement et leur somme vaut 1 sur chaque sommet du torse. Le PLY montre ces transitions en couleur. Le NPZ conserve l’ordre des sommets et les poids continus. La répartition a été vérifiée sur le gabarit neutre officiel MHR v1.2.2 en LOD4, avec 252 sommets du torse et des poids présents dans les sept zones. [Gabarit MHR](https://github.com/facebookresearch/MHR/releases/tag/v1.2.2)

Depuis la racine d’AnatomyProject, utiliser un Python avec NumPy. Placer `physics_proxy.npz` et `physics_proxy.json` ensemble. Les six repères sont des points XYZ à relever en mètres dans le repère du proxy, en respectant la gauche et la droite du sujet. Le centre des épaules et les deux hanches donnent les axes du torse. Le sternum indique l’avant. Les deux limites règlent la hauteur de la transition poitrine-abdomen et abdomen-bassin. Les coordonnées ci-dessous illustrent le format sur le gabarit neutre. Relever les points sur le proxy à contrôler et renseigner son empreinte.

```json
{
  "schema": "gs.torso_landmarks.v1",
  "proxy_sha256": "remplacer_par_l_empreinte_sha256_en_minuscules",
  "marks_m": {
    "left_hip": [0.112, 0.94, 0.04],
    "right_hip": [-0.112, 0.94, 0.04],
    "shoulder_center": [0, 1.42, 0.04],
    "sternum": [0, 1.32, 0.161],
    "chest_boundary": [0, 1.22, 0.08],
    "pelvis_boundary": [0, 1.04, 0.08]
  },
  "blend_width_m": 0.035,
  "young_kpa": {
    "thorax": 40, "left_chest": 20, "right_chest": 20,
    "abdomen": 27, "pelvis": 35, "left_hip": 22, "right_hip": 22
  }
}
```

```powershell
(Get-FileHash -LiteralPath 'C:\chemin\physics_proxy.npz' -Algorithm SHA256).Hash.ToLowerInvariant()
python tools/unreal/physics/torso_region_weights.py `
  --proxy 'C:\chemin\physics_proxy.npz' `
  --landmarks 'C:\chemin\torso_landmarks.json' `
  --out 'C:\chemin\torse-controle-01'
```

La sortie doit être un nouveau dossier. Ouvrir `torso_preview.ply` comme maillage à couleurs de sommets et vérifier la pose, le profil et le dos. Examiner `report.json` pour vérifier que les sept zones ont un poids cumulé positif. Ce total dépend de la densité du maillage et ne représente pas une surface anatomique. La largeur de 35 mm est un choix de démonstration. La limite avant se trouve à mi-distance du plan des hanches au sternum. Le seuil latéral des hanches se trouve à 70 % de la demi-largeur entre les repères de hanche. Ces seuils géométriques peuvent déborder sur une épaule ou sous le bassin selon la pose et le masque du Baker. Examiner en particulier où ce masque s’arrête vers les épaules et les cuisses.

Les modules de Young représentent des réglages illustratifs de résistance à la déformation. Le contrôle porte sur la surface. Le passage au volume demande de reporter les poids sur les tétraèdres avec des ancrages distincts pour le thorax et le bassin, puis de mesurer l’affaissement et le retour après pression sous la même gravité. La validation de ce comportement reste à effectuer sur une reconstruction et dans Chaos Flesh.

### Poitrine et fessiers par morphologie

Le profil `gs.torso_landmarks.v2` ajoute quatre enveloppes localisées, modifiables indépendamment à gauche et à droite. Chaque enveloppe est définie par un centre dans le repère du proxy et trois demi-axes en mètres, dans l’ordre latéral, vertical et avant-arrière du torse. Son poids décroît progressivement jusqu’à zéro à sa limite. Le champ interdit qu’une enveloppe traverse le plan médian ou change de côté avant/arrière. La poitrine reste sur le torse. Chaque fessier est autorisé à se prolonger vers sa cuisse pour représenter le raccord inférieur. Les distances et l’étendue doivent être revues pour chaque pose et morphologie, en particulier en position assise. Sur le gabarit neutre MHR LOD2, les quatre empreintes ont respectivement 37, 37, 73 et 73 sommets à poids positif.

Pour utiliser ce profil avec la même commande, garder les six repères `marks_m` du format précédent, renseigner l’empreinte du proxy à contrôler, prendre le schéma `gs.torso_landmarks.v2` et ajouter `envelopes`. Le `core_fraction` règle la part centrale de chaque enveloppe à poids plein. Les coordonnées suivantes servent d’exemple sur le gabarit neutre.

```json
"envelopes": {
  "left_breast":  {"center_m": [ 0.085, 1.30,  0.134], "radii_m": [0.074, 0.095, 0.085], "core_fraction": 0.46},
  "right_breast": {"center_m": [-0.085, 1.30,  0.134], "radii_m": [0.074, 0.095, 0.085], "core_fraction": 0.46},
  "left_glute":   {"center_m": [ 0.103, 0.939, -0.100], "radii_m": [0.098, 0.140, 0.120], "core_fraction": 0.45},
  "right_glute":  {"center_m": [-0.103, 0.939, -0.100], "radii_m": [0.098, 0.140, 0.120], "core_fraction": 0.45}
}
```

Dans `young_kpa`, remplacer `left_chest` et `right_chest` par `left_breast` et `right_breast`, puis ajouter `left_glute`, `right_glute`, `left_upper_leg` et `right_upper_leg`. Renseigner les mêmes clés dans `density_kg_m3` et `damping_pa_s` si ces deux champs optionnels sont utilisés. Dans le NPZ v2, `material_mask` couvre le torse et les hauts de cuisse au sens du Baker. `torso_mask` garde le masque du torse. Vérifier les quatre valeurs de `localized_vertices` et inspecter la continuité à la limite du masque de chaque cuisse dans le PLY. Le lissage de l’enveloppe ne supprime pas les limites de classification du Baker.

| Facteur | Application au volume de simulation |
|---|---|
| **Morphologie et appuis profonds** | Pour la poitrine, placer l’attache profonde sur la paroi thoracique et répartir le soutien le long du contour, avec une transition vers le sternum, l’aisselle et le pli sous-mammaire. Pour les fessiers, utiliser le bassin et le fémur proximal comme supports, puis raccorder progressivement au sacrum, au côté de la hanche et au pli inférieur. La position et la surface des attaches changent avec la personne et la pose. |
| **Distance au support** | Le NPZ exporte `core_depth_m` à partir de la couche interne estimée du Baker et `rig_anchor_distance_m` à partir des centres articulaires pondérés par le skinning, si ces données existent. Pour établir une distance à l’os, relever la distance à une surface rigide appariée et vérifier la direction locale des attaches. La distance ne détermine pas seule la fermeté. |
| **Masse et fermeté** | La masse de chaque tétraèdre se calcule par densité × volume au repos. Deux formes de même matériau peuvent donc avoir des masses et des réponses différentes. Régler la fermeté intrinsèque par le module de Young, puis mesurer la fermeté apparente par le déplacement sous une même force. La profondeur du tissu, sa forme et ses ancrages changent aussi cette mesure. |
| **Retour, rebond et contact** | Mesurer le retour vers le repos sous gravité et la décroissance des oscillations séparément. Pour les fessiers, vérifier aussi la compression en position assise, le frottement et le déplacement latéral du tissu. Le soutien d’un vêtement et l’appui sur un siège sont des contraintes à part entière. |

Les champs surfaciques restent des priors de simulation. Une reconstruction vêtue permet de contrôler le contour observé, avec incertitude sur le relief couvert, les tissus profonds et leurs propriétés. Une mesure de pression ou une séquence de relâchement à part est nécessaire pour estimer les paramètres du sujet. Les quatre zones sont prévues pour des tissus passifs sur un squelette figé.

### Effet mesuré de la profondeur et de la masse

Quatre blocs synthétiques de section 60 × 60 mm, chacun avec 48 tétraèdres, ont été testés sur CPU dans Newton VBD 1.8.0. Pour reproduire le montage, prendre `compression_case(steps=300, cells=2)`, ajuster sa hauteur à 30 ou 60 mm, fixer uniquement sa face `Y = 0`, choisir une région uniforme et appliquer la gravité suivant −Y. Le pas est de 1/300 s, le coefficient de Poisson de 0,4 et le coefficient visqueux de 40 Pa·s. Le tableau donne le déplacement vertical moyen de la face libre après 1 seconde. La base a dérivé de moins de 2 nm.

| Épaisseur | Densité | Masse totale | Module de Young | Affaissement |
|---:|---:|---:|---:|---:|
| 30 mm | 1 000 kg/m³ | 108 g | 20 kPa | 0,157 mm |
| 60 mm | 1 000 kg/m³ | 216 g | 20 kPa | 0,661 mm |
| 60 mm | 1 200 kg/m³ | 259 g | 20 kPa | 0,792 mm |
| 60 mm | 1 000 kg/m³ | 216 g | 40 kPa | 0,332 mm |

Le premier changement augmente simultanément la profondeur libre et le volume de tissu. Les deux autres variantes isolent la densité et le module de Young, à géométrie fixe. Ce montage contrôle la compression axiale sous le poids propre. Le test anatomique doit aussi mesurer le cisaillement, le déplacement latéral et la réponse au relâchement autour des attaches prévues.

### Forme sous gravité et réponse temporelle

Wang et Kesavadas (2022) entraînent un réseau sur des simulations par éléments finis issues d’une reconstruction IRM. Les entrées annoncées sont la direction de la gravité et le ratio entre tissu glandulaire et graisse. Les auteurs annoncent 5 ms de prédiction et un écart moyen de 0,013 mm aux déplacements de référence de leur simulation sur la surface. Dans l’étude de validation qui suit, sur un fantôme physique de sein, ils rapportent un écart de 0,19 ± 0,12 mm par rapport à la simulation et une distance moyenne du point le plus proche de 2,69 ± 0,70 mm par rapport à la surface reconstruite par IRM à 50°. Ces mesures ont des références et des métriques différentes. Les 5 ms correspondent à l’inférence décrite dans l’article, avec une forme de référence propre au cas étudié. [Étude initiale](https://doi.org/10.1016/j.cmpbup.2022.100052) · [Validation sur fantôme](https://doi.org/10.1016/j.imu.2022.101044)

La direction de la gravité et la composition des tissus permettent d’estimer une forme d’équilibre. Pour obtenir le rebond, le retard et le retour, le solveur doit aussi connaître l’état de déplacement et de vitesse, les mouvements des attaches, les contacts et les forces. Le pilote Newton peut d’abord fournir des trajectoires sous gravité et après un relâchement. SoftSMPL propose une référence pour la dynamique des tissus dépendante de la morphologie et du mouvement. *Latent Dynamics for Full Body Avatar Animation* (2026) illustre la mise à jour d’un état qui dépend du mouvement récent et de l’état précédent, avec une démonstration portant sur les vêtements amples. [SoftSMPL](https://arxiv.org/abs/2004.00326) · [Latent Dynamics](https://arxiv.org/abs/2605.21478)

Sur un volume avec squelette figé, mesurer d’abord le repos sous gravité, puis appliquer le même déplacement local avec deux vitesses ou durées de maintien distinctes. Comparer les trajectoires au même instant après relâchement, le pic, le dépassement et le temps de retour. Pour identifier l’effet de la durée sous une compression fixe, mesurer aussi la force de réaction pendant le maintien. Une relaxation lente vérifiée sur cette mesure justifie d’évaluer une loi avec un état viscoélastique interne. Comparer les courbes sur une sollicitation réservée. Pour un premier aperçu UE5, rejouer les positions validées sur le maillage et transporter les splats liés. Envisager ensuite un modèle réduit si le coût d’exécution le justifie, avec des trajectoires de référence à plusieurs vitesses pour apprendre la dépendance temporelle. [Rejeu UE](NewtonUE.md)

### Compression et retrait à deux vitesses sur le volume thoracique

Le [générateur](thoracic_press_fixture.py) produit une enveloppe courbe synthétique de 55 mm de profondeur, montée sur une paroi verticale fixe. La variante nominale contient 343 nœuds, 1 296 tétraèdres et 49 nœuds d’ancrage à X = 0. Le matériau est uniforme, à 1 000 kg/m³, avec un module de Young de 20 kPa et un coefficient de Poisson de 0,4. Newton utilise un contact sphérique unidirectionnel sans frottement et un pas de 1/300 s. Les positions et les vitesses du tissu évoluent pendant et après le retrait. [Runner Newton](newton_xr_press.py)

| Phase | Commande de la sonde |
|---|---|
| 0 à 0,60 s | La sphère de rayon 1,2 cm reste à X = 7,1 cm et laisse le volume se stabiliser sous gravité. |
| 0,60 à 0,75 s | Approche progressive jusqu’à X = 6,1 cm, au niveau Y = Z = 0 dans le repère UE du montage. |
| 0,75 à 0,85 s | Maintien à X = 6,1 cm. |
| Dès 0,85 s | Retrait sur 40 ms ou 180 ms vers X = 7,1 cm, puis observation sur 0,70 s. |

Les mesures portent sur le repère antérieur au repos, à X = 5,5 cm. À 30 itérations VBD, les deux retraits à 40 Pa·s donnent 2,06 mm d’affaissement sous gravité et 4,73 mm de compression avant-arrière maximale au repère. Le retour durable à moins de 0,2 mm du repos intervient 6,7 ms après la fin du retrait rapide et dès la fin du retrait lent. Le dépassement après retrait est inférieur à 0,001 mm dans les deux cas. Avec le coefficient visqueux ramené à zéro, le retrait rapide donne un dépassement de 0,138 mm et un retour en 53,3 ms. Les trois calculs terminent sans inversion d’élément détectée et la dérive maximale des nœuds fixes reste inférieure à 2 nm.

L’affaissement dépend du budget d’itérations. À 90 itérations, il passe à 1,74 mm dans les deux variantes de retrait rapide, avec ou sans 40 Pa·s. Le dépassement sans amortissement explicite reste à 0,133 mm et le délai de retour reste à 53,3 ms. À 180 itérations avec 40 Pa·s, l’affaissement varie de moins de 0,007 mm par rapport à 90 itérations et la compression maximale reste à 4,79 mm sur la grille nominale. Le rapport du pilote mesure des positions et une pénétration échantillonnée des nœuds, avec un maximum de 0,107 mm dans les essais nominaux à 30 itérations. Une mesure de force pendant le maintien serait nécessaire pour qualifier la relaxation de contrainte.

Pour reproduire la référence, lancer les commandes ci-dessous dans l’environnement Newton 1.8.0, depuis la racine du dépôt. Remplacer `rapide` par `lent` dans les chemins et l’argument `--speed` pour la seconde trajectoire. [Dépendances du candidat Newton](requirements-newton-candidate.txt)

```powershell
python tools/unreal/physics/thoracic_press_fixture.py --out cas-commun
python tools/unreal/physics/newton_xr_press.py --device cpu --case cas-commun/volume.npz --region 0 --contact-point 0.055 0 0 --sphere-trajectory cas-commun/sonde-rapide-si.csv --gravity 9.81 --damping 40 --out newton-rapide
python tools/unreal/physics/measure_thoracic_press.py --fixture cas-commun --speed rapide --newton newton-rapide --out mesures-rapide
```

Dans UE5.9, créer un Flesh Asset à partir de `volume-ue-cm.obj` et conserver X vers l’avant et Z vers le haut. Confirmer l’emprise de 5,5 cm en profondeur, 11,2 cm en largeur et 10 cm en hauteur. `nodes-ue-cm.csv` et `tetrahedres.csv` donnent l’indexation de référence. Fixer la paroi X = 0 et désactiver le sol et les collisions étrangères au test. Configurer la gravité suivant −Z à 981 cm/s², puis brancher la sphère au gestionnaire de collisions Flesh et rejouer les trajectoires `sonde-*-ue-cm.csv`. La densité équivalente est de 0,001 kg/cm³ si le réglage demande des kg/cm³. Consigner les réglages Chaos et ajuster son amortissement à partir des courbes. Étiqueter un calcul réalisé avec remaillage Dataflow comme une comparaison des deux chaînes de préparation. [Quickstart Chaos Flesh](https://dev.epicgames.com/documentation/en-us/unreal-engine/chaos-flesh-quickstart?application_version=5.9)

Pour une comparaison chiffrée, enregistrer le point déformé correspondant au repère X = 5,5 cm, Y = Z = 0 au repos et la dérive maximale des attaches. Le CSV attend l’en-tête `time_s,x_cm,y_cm,z_cm,max_fixed_drift_cm`, le même instant zéro et la durée complète de la trajectoire jouée. Dans l’idéal, relever l’état simulé à chaque pas de 1/300 s. À une cadence plus basse, garder les vrais horodatages et relever un dernier échantillon qui couvre la fin prévue du protocole. Une capture à 60 Hz a une résolution temporelle d’environ 17 ms et ne permet pas de confirmer un délai de retour de 6,7 ms. La scène OpenUSD de référence rejoue les positions de Newton. La qualification native de Chaos Flesh et le transfert du mouvement aux splats restent à effectuer.

Utiliser `--reference` avec le CSV Newton de la même trajectoire et `--trace` avec le CSV du repère Chaos. La comparaison utilise les horodatages partagés, sur la grille mesurée la moins dense, sans recaler le moment du retrait. Le rapport donne l’écart de position au repos, l’écart absolu, l’écart dynamique par phase autour du repos propre à chaque solveur, le pic observé et la dérive des attaches. Le plus grand intervalle entre relevés aide à interpréter un pic ou un délai de retour. Garder la mention `diagnostic_comparison` tant que le maillage, la sonde, la cadence et les attaches n’ont pas été contrôlés dans l’éditeur.

```powershell
python tools/unreal/physics/measure_thoracic_press.py --fixture cas-commun --speed rapide --reference mesures-rapide/repere.csv --trace chaos-rapide.csv --out comparaison-chaos
```

#### Résolution du maillage et symétrie du contact

Le retrait rapide à 40 Pa·s a été rejoué sur quatre résolutions à 180 itérations VBD. La trajectoire et le rayon de la sonde, la densité, la gravité et les dimensions nominales sont identiques. Le maillage approxime la courbure, de sorte que son volume et sa masse varient légèrement. Le même repère repose à X = 5,5 cm sur le plan de symétrie latérale. La colonne latérale correspond à l’axe Y dans UE.

| Tétraèdres | Volume au repos | Affaissement vertical | Compression maximale | Déplacement latéral en fin de maintien |
|---:|---:|---:|---:|---:|
| 384 | 316,0 cm³ | 1,69 mm | 3,88 mm | +2,11 mm |
| 1 296 | 323,2 cm³ | 1,74 mm | 4,79 mm | +2,71 mm |
| 3 072 | 325,8 cm³ | 1,76 mm | 5,54 mm | +1,70 mm |
| 6 000 | 327,0 cm³ | 1,81 mm | 5,80 mm | +1,04 mm |

L’écart entre les deux grilles les plus fines est de 0,26 mm sur la compression maximale, soit environ 5 % de la valeur à 3 072 tétraèdres. La variation de masse entre ces deux grilles est inférieure à 0,4 %. Les quatre calculs achèvent leurs 477 pas et la dérive des attaches reste sous 2,1 nm. La convergence du contact reste ouverte. Le contact Newton de ce pilote échantillonne des particules devant une sphère avec un réglage de pénalité fixé. Le raffinement modifie à la fois la surface discrète et les points vus par la sonde. Garder la connectivité et l’implantation exactes pour comparer les moteurs. Si Dataflow recompose le maillage, documenter sa résolution et sa propre sensibilité avant d’interpréter l’écart comme une différence de matériau.

Sur la grille à 1 296 tétraèdres, réfléchir uniquement la connectivité autour du plan médian, en conservant les positions, les attaches et la sonde, inverse le déplacement latéral en fin de maintien à 90 itérations. Il passe de +2,704 à −2,703 mm, tandis que la compression est pratiquement identique. Ce déplacement latéral s’explique par la discrétisation du pilote. Avec la variante `--symmetric` à 90 itérations, le pic latéral reste inférieur à 0,001 mm pendant la charge. L’affaissement vertical vaut 1,70 mm, la compression maximale 4,81 mm et le délai de retour 6,7 ms. Utiliser cette variante pour le premier essai contrôlé dans Chaos Flesh. Si l’import reconstruit les tétraèdres, mesurer le déplacement latéral dans UE et contrôler la symétrie du nouveau maillage avant d’interpréter l’écart entre solveurs.

#### Import sans remaillage et vérification après sauvegarde

[L’exporteur](export_flesh_import.py) prend le volume Newton, convertit les axes et unités vers le repère Unreal, puis garde l’ordre des sommets et des tétraèdres, les indices de paroi et l’identifiant du repère. Le [commandlet](ue_import/LISEZ-MOI.md) construit le `FleshAsset` directement avec ces tableaux, applique les indices cinématiques et contrôle les positions float32 et la connectivité avant sauvegarde. Un second processus UE relit l’asset et refait les mêmes vérifications. Le script Windows crée un projet de contrôle autonome pour cette opération.

L’export du pilote symétrique a été vérifié sur CPU. Les API ont été recoupées avec la documentation UE5.9 et un exemple source récent. Le scénario PowerShell de création et de relecture a été exercé avec des exécutables simulés. La compilation du module, la sauvegarde native, le chargement du résultat et le calcul physique restent à vérifier dans UE5.9 Windows. [Construction de la collection](https://dev.epicgames.com/documentation/en-us/unreal-engine/API/Plugins/ChaosFlesh/FFleshCollection/NewFleshCollection?application_version=5.9) · [Exemple d’utilisation des API](https://github.com/ChiR24/Unreal_mcp/blob/c745adfbc1af8bcfb7dbf2d9260cb1841ab0c982/plugins/EngineWireFlesh/Source/EngineWireFlesh/Private/Flesh/McpFleshMake.cpp)

#### Essai natif sous gravité seule avant la sonde

Le lanceur Windows accepte `-RunGravity` après l’import et la relecture. Il prépare deux exécutions indépendantes du même volume symétrique, l’une avec le poids activé et l’autre avec le poids coupé. Le pilote crée un monde transitoire, demande 180 pas de 1/300 s, puis relève le compteur du solveur et les positions dynamiques du volume. Les rapports exigent un pas publié par tick, une dérive des attaches au plus égale à 0,01 mm, un volume signé positif pour chaque tétraèdre et un mouvement détectable du repère suivant −Z avec la gravité. Le témoin sans gravité exige que tous les sommets restent à moins de 0,01 mm de leur repos. [Lanceur et format des relevés](ue_import/LISEZ-MOI.md) · [API du solveur UE5.9](https://dev.epicgames.com/documentation/en-us/unreal-engine/API/Plugins/ChaosFleshEngine/UDeformableSolverComponent?application_version=5.9)

Newton a terminé les deux contrôles sur CPU à 90 itérations, avec le matériau du pilote et 40 Pa·s. Le repère s’affaisse de 1,703 mm en 0,60 s avec la gravité. Le déplacement maximal sans gravité vaut environ 0,000011 mm. Ces valeurs servent à lire les futures courbes natives et à vérifier les unités. Les essais natifs Windows sont requis pour obtenir des mesures Chaos Flesh. La comparaison de fermeté et d’amortissement reposera ensuite sur un montage de pression avec des propriétés de matériau contrôlées.

#### Compression verticale et expansion latérale

Un matériau presque incompressible peut se déformer tout en gardant un volume proche du repos. Sous un appui vertical, il s’étale dans les directions que les attaches et les contacts laissent libres. Le champ `IncompressibilityMultiplier` existe dans `FBodyForcesGroup` en UE5.9. Le tutoriel Emil en UE5.5 fournit un exemple de préparation de muscles et de graisse. Pour notre essai UE5.9, contrôler séparément l’appui de collision, l’attache et la conservation du volume. Pour des fessiers sur un siège, prévoir le contact sous la région et mesurer l’étalement, avec le bassin posé et ses attaches en place. [Incompressibilité dans UE5.9](https://dev.epicgames.com/documentation/en-us/unreal-engine/API/Plugins/ChaosFleshEngine/FBodyForcesGroup?application_version=5.9) · [Tutoriel Emil](https://dev.epicgames.com/community/learning/tutorials/W4mV/unreal-engine-chaos-flesh-muscle-simulation-tutorial-5-5)

Contrôle Newton CPU sur un bloc de 60 mm, faces haute et basse contraintes et faces latérales libres, comprimé verticalement de 15 %. À module de Young égal (20 kPa), la largeur à mi-hauteur passe de 60 à 64,42 mm avec un coefficient de Poisson de 0,40 et à 67,27 mm avec 0,48. Le volume final vaut respectivement 93,40 % et 97,50 % du volume initial. Les deux axes transversaux donnent la même largeur à l’arrondi indiqué. Pour reproduire le contrôle, utiliser `compression_case(steps=120, cells=4, strain=.15)`, un matériau uniforme de 1 000 kg/m³, 60 itérations, 40 Pa·s et zéro gravité. L’essai vertical du runner est en Y, qui correspond à Z dans le repère Unreal. Le maintien du volume et l’élargissement sous contact restent à mesurer dans Chaos Flesh.

Le script suivant rejoue les deux cas Newton et écrit `lateral-bulge.csv` avec la hauteur, les deux largeurs à mi-hauteur et le volume conservé. Pour le futur essai UE5.9, comparer les mêmes mesures aux mêmes déplacements imposés sur les faces, avant d’ajouter un appui courbe ou le frottement d’un siège.

```powershell
python tools/unreal/physics/lateral_bulge_benchmark.py --out compression-laterale
```

#### Rebond libre après retrait de l’appui

Le bloc synthétique est comprimé de 15 % en 0,40 s, puis maintenu 0,40 s avec les deux faces contraintes. Le calcul de référence utilise 20 kPa, une densité de 1 000 kg/m³, un coefficient de Poisson de 0,48 et un amortissement de 40 Pa·s. Au retrait de la face supérieure, les deux variantes reprennent les mêmes positions et les mêmes vitesses estimées à partir des deux derniers pas du maintien. Seule la base reste fixe. Le relâchement est calculé sans gravité ni collision pendant 0,60 s, à 300 Hz, avec 40 puis 160 Pa·s pour isoler l’effet de l’amortissement.

```powershell
python tools/unreal/physics/lateral_bulge_benchmark.py --release --out rebond-libre
```

`release-curves.csv` donne le déplacement vertical moyen de la face libérée par rapport au repos, les deux largeurs à mi-hauteur et le volume total. `release-summary.json` ajoute le dépassement maximal du repos, l’écart final, la vitesse initiale maximale, la plus petite fraction de volume conservée par un tétraèdre et la dérive maximale des attaches. La fraction de volume par tétraèdre révèle une compression locale que le volume total peut masquer. Cet essai Newton CPU prépare une mesure de référence pour Chaos Flesh. L’appui est imposé pendant la compression, puis retiré instantanément. Le contact avec un siège, la morphologie et les tissus propres à un sujet demandent un autre montage.

Au retrait, le bloc est raccourci de 9,00 mm, élargi à 67,34 mm à mi-hauteur et conserve 97,56 % de son volume initial. La vitesse maximale au retrait est de 0,0025 mm/s. À 40 Pa·s, la face libérée dépasse son niveau de repos de 0,075 mm après 40 ms. Aucun dépassement n’est mesuré avec 160 Pa·s. Après 0,60 s, l’écart absolu est inférieur à 0,001 mm dans les deux cas. Pendant le relâchement, le ratio local minimal de volume atteint 90,36 % et 89,80 % respectivement. Les deux calculs passent le contrôle des tétraèdres et des attaches.

## Montage Emil d’Epic et application au pilote

Le tutoriel UE 5.6 décrit une simulation de l’intérieur vers l’extérieur. Le squelette pilote des cibles cinématiques dont les positions proviennent des poids de skinning. Des ressorts entre muscles jouent le rôle d’attaches de type fascia. Des ressorts distincts relient la face interne de la graisse aux muscles. Les cibles sommet-triangle et sommet-tétraèdre utilisent une interpolation barycentrique. Epic montre aussi comment retirer des liaisons précises lorsque la recherche par distance crée un raccord indésirable. [Tutoriel Chaos Flesh 5.6](https://dev.epicgames.com/community/learning/tutorials/RZwB/unreal-engine-chaos-flesh-muscle-simulation-tutorial-5-6)

| Étape Emil | Application au pilote |
|---|---|
| `CreateTetrahedron` puis `FleshAssetTerminal` | Sauvegarder la connectivité et réutiliser l’asset pour stabiliser les indices. Le pilote dispose déjà d’un export exact et d’un contrôle de relecture. |
| `SetFleshBonePositionTargetBinding` puis `SetVertexTrianglePositionTargetBinding` | Avec le squelette figé, tester un support fixe et une couche passive à attaches souples. Mesurer la dérive au support et le déplacement transmis à la couche externe. Sélectionner les deux surfaces de liaison explicitement avant la recherche de voisins. |
| `ComputeFiberField` et `SetMuscleActivationParameter` | Pour un futur muscle actif, placer les origines et insertions sur le maillage source, puis les transférer vers les tétraèdres. `Contraction Volume Scale` règle le volume lors d’une **contraction active**. La conservation du volume sous pression passive reste une mesure distincte. |
| Sélection partielle des muscles, ajout de la graisse, puis `GenerateSurfaceBindings` | Développer sur un volume régional. Utiliser le pont barycentrique du dépôt pour contrôler d’abord la transmission jusqu’à la surface sur CPU. Le cache de peau et les plugins ML Deformer interviennent ensuite pour le rejeu ou l’apprentissage. |

L’exemple du curl utilise le mode quasi-statique, gravité coupée, avec cinq sous-pas et vingt itérations. Il sert à produire des poses pour l’apprentissage du ML Deformer. Le rebond, l’amortissement et l’affaissement sous gravité exigent un essai dynamique. Les valeurs de densité, de raideur et de rayon de recherche du tutoriel sont des réglages de scène. Pour toute transposition, identifier l’unité et la définition du paramètre dans le moteur, puis mesurer la réponse du montage. [Pont tétraédrique](tet_bridge.py) · [Feuille de route Flesh du Baker](../../sapiens_physics_baker/docs/CHAOS_FLESH_ROADMAP.md)

## État du test natif Chaos Flesh

La copie locale de `Fleshtutorials-ExampleContent.7z` contient 25 fichiers `.uasset` dans `5_5_ChaosFlesh` et un FBX. Les assets Emil comprennent notamment les maillages `SKM_skeleton_upper_body`, `SKM_Emil_upperBodyMuscles`, `SM_EmilFat` et `SKM_skin_coarse`, ainsi que les animations du curl et d’amplitude articulaire. L’inventaire contient zéro `.uproject` et zéro `.umap`. Une recherche de marqueurs littéraux Dataflow et FleshAsset dans les 25 paquets n’en a repéré aucun. Le graphe simulé doit être constitué à partir des étapes du tutoriel. [Archive d’exemple Epic](https://d1iv7db44yhgxn.cloudfront.net/post-static-files/Fleshtutorials-ExampleContent.7z)

Le premier contrôle natif sous UE5.9 consiste à confirmer que le volume de référence se déforme avec les ancres immobiles. Le projet peut ensuite rejouer la sonde de comparaison, avec captures au repos, en compression et après retrait.

[Exemple et instructions officiels d’Epic](https://dev.epicgames.com/documentation/en-us/unreal-engine/chaos-flesh-quickstart?application_version=5.9) · [Pilote de pression et protocole Newton / Chaos Flesh](RegionalBoundaryPilot.md)
