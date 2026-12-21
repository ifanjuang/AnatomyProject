# 9F — Yeux de la tête : contour, coin interne, iris, contrôle

Statut : expérimental. Réglé sur deux sujets, puis corrigé après un troisième ; noms et
images non versionnés. Le code générique est
dans [tools/head_eyes](../tools/head_eyes/README.md) ; le rendu, le maillage et les couches
de cils restent dans le worker externe. Les flags `metric_validated`,
`independent_view_validated`, `geometry_published` et `F_ready` restent à `false`.

## Causes trouvées

| Défaut visible | Cause | Correction |
|---|---|---|
| Repères posés à côté de l'œil sur certaines photos | détection sur la photo entière, qui glisse | 12 recadrages serrés, tête redressée, médiane, deux passes |
| Paupières trop basses | la forme de base ne suit pas exactement le contour | un déplacement 3D par repère, commun à toutes les photos, plafonné à 3 mm, puis champ lisse sur la peau |
| Œil trop rond et trop court | le globe ne va pas jusqu'au coin interne et la peau le bouche | l'ouverture suit le contour jusqu'aux deux coins ; une couche ajoute le blanc et la caroncule |
| Recalage qui éloigne la photo principale | trop de photos écartées, dont la principale | la photo principale est toujours gardée, seules les photos nettement hors du lot sont écartées, et le dosage baisse si une photo est dégradée |
| Blanc de l'œil trop vif, regard fixe | pas d'ombre de la paupière ni des cils | ombre dégradée sur le globe, plus forte en haut |
| Iris trop sombre | clarté plafonnée lors du retrait des reflets | rapport iris / blanc de l'œil mesuré sur la photo |
| Sourcils et cils trop noirs et réguliers | couleur, longueur et densité fixes | teinte du sourcil relative à la peau voisine ; longueur et densité des cils lues sur la photo |

## Valeurs mesurées

Décalage des repères corrigé, en % de la distance entre les coins externes des yeux, sur
sept photos : 3,9 ; 3,3 ; 1,3 ; quatre photos entre 0,3 et 0,4. Dispersion entre
recadrages : 0,2 à 0,7 %.

Rendu comparé à la photo principale avec la même caméra, sans éclairage ajouté (œil droit / œil gauche) :

| Mesure | Sujet 1 avant | Sujet 1 après | Sujet 2 avant | Sujet 2 après | Sujet 3 avant | Sujet 3 après |
|---|---:|---:|---:|---:|---:|---:|
| Largeur de l'ouverture bouchée par la peau | 20 / 17 % | 0 / 0 % | 21 / 21 % | 0 / 0 % | 20 / 18 % | 0 / 0 % |
| Largeur du contour | −2,6 / −3,4 % | −0,4 / −1,5 % | −0,7 / −0,8 % | −0,5 / +0,3 % | −3,9 / −0,4 % | −1,1 / +1,1 % |
| Hauteur du contour | +3,9 / −3,1 % | +1,1 / −5,2 % | +3,1 / +2,0 % | −0,9 / −0,3 % | +5,7 / +4,6 % | +0,5 / +0,7 % |
| Inclinaison | +1,6 / −1,4° | +0,1 / 0,0° | +1,1 / −1,0° | +0,8 / −0,6° | −0,6 / +0,3° | −0,2 / +0,3° |
| Clarté de l'iris / blanc | −11 / 0 % | −19 / +2 % | −60 / −57 % | −8 / −6 % | +17 / +23 % | −7 / +15 % |
| Clarté du sourcil / peau | +5 / −19 % | +28 / −1 % | +12 / +7 % | +19 % / caché | −23 / −35 % | +12 / −2 % |

Recalage du sujet 3 sur les repères (écart moyen des paupières, en % de la distance entre les yeux), photo
principale en premier :

| Version | Photo 1 | Photo 2 | Photo 3 | Photo 4 | Photo 5 |
|---|---:|---:|---:|---:|---:|
| Avant recalage | 0,84 | 1,01 | 2,47 | 2,33 | 4,21 |
| Première règle (photos 3 et 5 seules gardées) | 1,94 | 2,06 | 0,79 | 3,56 | 5,12 |
| Règle actuelle (photo 5 écartée) | 0,55 | 0,53 | 2,22 | 1,68 | 4,61 |

La photo principale du sujet 2 a changé entre les deux versions, car les repères corrigés
modifient ce choix : ses colonnes avant et après ne sont pas mesurées sur la même photo. Le
0 % d'ouverture bouchée après correction vient de la construction de la couche des coins ;
il vérifie sa présence, pas sa ressemblance.

## Deuxième passe : iris coupé et raccords de couleur

L'iris paraissait trop petit. Mesuré par un cercle sur son bord, son rayon était déjà juste à 5 % près :
c'est le haut qui était caché.

| Défaut visible | Cause | Correction |
|---|---|---|
| Haut de l'iris coupé à plat | la couche de blanc des coins passait devant l'iris | cette couche porte la même image que le globe |
| Bande claire entre cils et œil | bord de paupière rose posé dans l'ouverture | ligne sombre à la racine des cils, hors de l'ouverture |
| Trait noir sous un seul œil en rendu éclairé | triangles de l'œil miroir vus de dos | `orient_faces` les retourne vers leur normale |
| Taches aux tempes et traits au bord de la photo | un seul gain de couleur et un fondu de 6 pixels | `blend_photo` : rapport de couleur lisse, prolongé au-delà du bord |
| Peau trop jaune sur deux sujets | la texture photo venait d'une autre vue que le contrôle | la photo principale de la forme est utilisée partout |

Mesures après cette passe (œil droit / œil gauche), sur la même photo que la colonne « après » plus haut :

| Mesure | Sujet 1 | Sujet 2 | Sujet 3 |
|---|---:|---:|---:|
| Rayon de l'iris | +2 / +4 % | +6 / +2 % | +2 / +2 % |
| Clarté de l'iris / blanc | −26 / −7 % | −13 / −17 % | −10 / +1 % |
| Hauteur du contour | +10 / +5 % | +3 / +10 % | +6 / +9 % |
| Inclinaison | −0,2 / 0,0° | −0,8 / +1,6° | −0,8 / +0,7° |
| Clarté du sourcil / peau | +8 / −17 % | −10 % / caché | +4 / −2 % |

La hauteur dépasse volontairement le contour détecté : le bord supérieur est relevé de 0,3 mm, car le
détecteur le place sous la limite visible de l'iris. Cette valeur a été réglée à l'œil sur les trois sujets.

## Leçon du contrôle

Un détecteur de repères devine le coin de l'œil même quand la peau le recouvre : les
écarts de contour restaient sous 4 % alors qu'un cinquième de l'œil était caché. Le
contrôle combine donc deux mesures : `measure` sur les images et `hidden_opening` sur les
masques de profondeur du maillage.

## Limites

- Longueur des cils : la mesure sur photo est instable quand ils sont clairsemés ou
  maquillés ; elle n'est pas bloquante.
- Sourcil caché par une mèche : non jugé, la teinte de l'autre est utilisée.
- Le pli de la paupière supérieure manque encore de relief.
- En rendu éclairé, l'iris paraît plus sombre qu'en rendu sans éclairage ajouté.
- Le sujet 3 a servi à corriger la règle de choix des photos : il n'est plus un contrôle indépendant.
- En rendu éclairé, le blanc de l'œil reste un peu gris.
- L'albédo garde de légers traits au menton et au crâne ; seule la texture photo utilise le nouveau raccord.
- Aucune photo de contrôle indépendante n'a encore servi à juger ces réglages.
