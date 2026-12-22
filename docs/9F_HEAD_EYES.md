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

## Troisième passe : jonction entre la paupière et l'œil

Les bandes plates posées devant l'œil sont remplacées par une surface continue, hors du dépôt pour l'instant :

- coupe du bord : peau, arête arrondie (0,28 mm de relief), puis contact avec le globe ; 0,62 mm visibles en bas, 0,3 mm en haut ;
- couleur continue : peau, muqueuse rose, puis creux sombre au contact ; en haut, ligne sombre à la racine des cils ;
- un seul fond opaque dans l'ouverture, avec la même image que le globe, ce qui supprime la couture ;
- l'image du globe est lue le long du regard de la photo principale (à 70 %), sinon l'iris s'évase sous la paupière ;
- ombre de contact effacée en 1 à 2 mm, blanc plus rosé vers les coins, petits vaisseaux, ligne humide irrégulière visible seulement en rendu éclairé.

La position du bord vient des photos ; son relief, ses vaisseaux et sa ligne humide sont plausibles, pas mesurés.
Les dimensions sont réglées à l'œil. Si le regard change plus tard, ce fond doit être recalculé.

## Sujet de contrôle

Le sujet 4 n'a servi à aucun réglage. Résultat après la troisième passe, sans rien ajuster (œil droit / œil gauche) :

| Mesure | Sujet 4 | Seuil |
|---|---:|---:|
| Largeur du contour | −5 / −1 % | 8 % |
| Hauteur du contour | **+17 / +21 %** | 15 % |
| Inclinaison | **−4,3 / +3,2°** | 2,5° |
| Rayon de l'iris | +3 / +8 % | 10 % |
| Clarté de l'iris / blanc | +8 / **−26 %** | 25 % |
| Clarté du sourcil / peau | −16 / −16 % | 25 % |

L'œil est donc trop ouvert et trop incliné sur ce sujet, et son iris bicolore sort d'une seule teinte.

## Quatrième passe : causes trouvées et corrections

- **Ouverture.** Le contour est juste avec l'expression de la photo (+4 %), mais la tête affichée est au repos, et
  le repos invente une ouverture plus grande. Le repos reprend maintenant l'ouverture de la photo principale.
- **Yeux presque fermés.** Une photo dont l'ouverture est sous 18 % de la largeur ne sert plus au recalage.
- **Regard.** Le repos regardait droit devant. Chaque globe vise maintenant l'iris de la photo. Un écart de plus de
  4° entre les deux yeux est traité comme un globe mal centré : déplacement latéral de 1,6 mm au plus.
- **Iris bicolore.** Une grande zone claire et colorée était effacée comme un reflet, puis remplie avec la teinte
  dominante. Elle est gardée, et les trous prennent la couleur du même côté.
- **Faux pli dans le blanc.** Le fond remonte près des paupières pour ne pas laisser de trou ; éclairé tel quel, il
  dessinait un pli. Il est maintenant éclairé comme une sphère lisse.
- **Cils du haut.** La courbure faisait rentrer les pointes jusqu'à 1,5 mm dans la peau. Elle est réduite, la longueur
  passe à 6,4 mm au moins, les cils s'ouvrent vers le coin extérieur et une ligne sombre couvre leur racine.
- **Cils du bas.** Ils pointaient vers l'objectif et ne se voyaient pas de face. Ils descendent maintenant le long de la
  peau (3,4 à 4,4 mm), moins denses que ceux du haut. Longueurs et densités sont un choix visuel, pas une mesure.
- **Coins de l'œil.** Les deux paupières se rejoignent en pointe. Le coin intérieur reçoit une caroncule rose en
  relief ; au coin extérieur, la paupière du haut se prolonge de 1,6 mm par-dessus celle du bas.
- **Pli de la paupière du haut.** Il est cherché sur la photo principale : ligne plus sombre que ses deux côtés, près
  de l'anneau du détecteur, racine des cils exclue. Il est ensuite gravé dans la normal map (creux et bourrelet).
  Sa position est mesurée ; sa profondeur (0,45 mm) est un choix visuel. Le maillage ne change pas : la silhouette
  de profil reste lisse.

Les parties générales sont dans `tools/head_eyes/rest_gaze.py`. Mesures sur l'image affichée (droit / gauche) :

| Mesure | Sujet 1 | Sujet 2 | Sujet 3 | Sujet 4 | Seuil |
|---|---:|---:|---:|---:|---:|
| Largeur du contour, % | 0 / +1 | +2 / +2 | −1 / +2 | −2 / +2 | 8 |
| Hauteur du contour, % | +8 / +4 | +7 / +9 | +8 / +10 | +9 / +11 | 15 |
| Inclinaison, ° | −0,1 / −0,1 | −1,1 / +1,3 | −1,4 / +0,9 | −1,7 / +1,3 | 2,5 |
| Rayon de l'iris, % | +2 / +4 | +6 / +3 | +2 / +4 | +3 / +4 | 10 |

L'œil reste donc un peu trop haut sur les quatre sujets. Le sujet 4 a servi à ces corrections : il n'est plus un
contrôle indépendant. La teinte mesurée de son iris bicolore dépasse encore le seuil. L'ouverture au repos est celle
de la photo, pas une ouverture neutre mesurée.

## Cinquième passe : iris, cornée, blanc et photos neuves

- **Fibres de l'iris.** Une photo montre l'iris sur 20 à 90 pixels : assez pour sa couleur, pas pour ses fibres. Un
  motif calculé (fibres, collerette, petits creux) est posé dessus. Il est plausible, pas mesuré.
- **Rondeur.** L'image de l'œil était lue en suivant le relief du fond, qui remonte vers les paupières : l'iris se
  déformait. Elle est lue sur un globe lisse. La pupille est redessinée en cercle.
- **Deux couches.** Dans la visionneuse, l'iris est un disque en retrait, vu à travers un dôme de cornée (rayon
  7,8 mm, indice 1,336). De biais, il reste un ovale régulier. Les exports gardent l'iris à plat.
- **Blanc.** Il prend la teinte du blanc de la photo, sans jamais passer du côté bleu. En rendu éclairé, une part de
  lumière diffusée évite l'effet gris.
- **Cils.** Courts côté nez, groupés vers l'extérieur, racine plus dense ; ceux du bas sont plus fins et plus clairs.

Trois photos jamais utilisées pour les réglages (sujets déjà connus) ont montré des défauts que les quatre têtes cachaient :

- sourcils posés au-dessus du vrai sourcil : ils sont maintenant guidés par les repères de la photo ;
- iris bicolore détecté à tort dans une lumière chaude : écart de teinte de 0,16 à 0,33 pour les faux cas, 0,59 pour le
  vrai. Le seuil passe de 0,14 à 0,36 ;
- deux iris de clarté différente quand le visage est à cheval entre ombre et lumière : ils partagent leur couleur, ce qui
  crée un écart de clarté voulu avec la photo ;
- un très gros plan, menton et front coupés, fait échouer la génération.

Mesures sur l'image affichée (droit / gauche). « Neuve » : photo unique jamais utilisée. Le quatrième sujet n'a pas pu être
jugé sur photo neuve.

| Mesure | Sujet 1 | Sujet 2 | Sujet 3 | Sujet 4 | Sujet 1, neuve | Sujet 2, neuve | Seuil |
|---|---:|---:|---:|---:|---:|---:|---:|
| Largeur, % | −1 / 0 | +2 / +2 | −1 / +1 | −1 / +3 | +4 / +2 | +1 / +3 | 8 |
| Hauteur, % | +6 / +2 | +6 / +9 | +6 / +9 | +9 / +12 | +13 / +7 | +12 / +12 | 15 |
| Inclinaison, ° | −0,5 / +0,4 | −1,7 / +2,0 | −1,6 / +1,2 | −1,8 / +1,1 | −0,3 / +0,8 | −0,3 / −0,5 | 2,5 |
| Rayon de l'iris, % | −1 / +2 | +3 / 0 | −3 / −1 | 0 / +1 | −5 / −2 | −9 / −7 | 10 |
| Clarté de l'iris, % | −21 / −10 | **−25** / +21 | −18 / +4 | +1 / **−36** | **−25** / +22 | **−45** / **+58** | 25 |

La hauteur des cils dépasse encore son seuil sur les sujets 2, 3 et 4 (+46 à +229 %). Cette mesure suit surtout la
bande sombre à la racine ; le réglage est visuel.

## Sixième passe : la peau autour des yeux

| Défaut | Cause | Correction |
|---|---|---|
| Halo sombre au coin de l'œil | les cils noirs de la photo étaient pris pour de l'ombre, puis étalés sur la tempe | cils retirés de la photo projetée **avant** de mesurer la lumière |
| Traces claires ou orange à la tempe | mèche de cheveux cuite dans la peau | teinte trop éloignée de la peau voisine : retirée et comblée |
| Deux sourcils superposés | sourcil peint encore visible autour des poils | sourcil peint effacé, voile régulier sous les poils |
| Bord net sur la paupière en rendu éclairé | le relief lu sur la photo s'arrêtait d'un coup | fondu progressif vers la peau simple |

Un cil part de l'œil, un pli en fait le tour : c'est ce qui permet d'effacer l'un et de garder l'autre.

Limites :

- un trait d'eye-liner au coin de l'œil est effacé avec les cils ;
- sur les deux photos neuves, la hauteur d'œil mesurée passe à +15 à +17 % d'un ou des deux côtés, pour un seuil de 15.

## Septième passe : la peau du visage

- **Coutures entre photos.** Le grain de peau était calculé après la fusion : chaque frontière entre deux photos donnait
  un trait. Il est maintenant mesuré photo par photo, puis fondu.
- **Lumière colorée.** Les grandes taches lilas ou jaunes et la moitié sombre du visage viennent de l'éclairage. Les
  deux côtés sont rapprochés et la teinte adoucie, sauf sur les lèvres, les yeux et les sourcils. La couleur moyenne ne
  change pas : une photo très chaude donne toujours une peau trop orange.
- **Mèches fines.** Les traits longs et fins des joues et des tempes sont effacés, pas ceux du centre du visage.

Une vraie différence entre les deux côtés (rougeur, tache étendue) est atténuée aussi.

## Nez

- **Forme.** Les ailes, la base et la pointe sont calées sur les repères de toutes les photos, avec un seul déplacement
  (5 mm au plus, profondeur tenue). Écart aux repères sur la photo principale : 2,3–3,2 % avant, 0,6–1,2 % après,
  en pourcentage de l'écart entre les yeux.
- **Dos du nez.** Le calage sur repères tient la profondeur : un nez droit pouvait rester creux. Une photo tournée d'au
  moins 40° donne le contour. Sujet 3 : écart moyen 3,5 mm avant, 1,6 mm après lissage (échelle du modèle, une seule
  photo). Les sujets 1, 2 et 4 n'ont pas de profil lisible : leur dos du nez reste une estimation.
- **Couleur.** Le grain ajoutait des traînées rouges et vertes : sa teinte et sa clarté sont bornées.
- **Pli de l'aile.** L'ombre de la photo peignait un second bord à côté du relief, dans la couleur et dans la carte de
  relief. Les deux sont aplanies autour du pli ; pores et narines restent.

Un côté du nez dans l'ombre sur toutes les photos (sujet 4) reste plus sombre.

## Contour du visage et lèvres

Front, joues, mâchoire et menton suivent le bord du visage dans toutes les photos à la fois : un seul déplacement lisse,
en partie symétrique, 5 mm au plus. Yeux, nez, oreilles et lèvres sont tenus. Un bord caché par les cheveux ne compte pas.

`held_out.py` cache une photo à la fois. Écart moyen du contour sur la photo cachée, en mm (échelle du modèle) :

| Sujet | Avant | Après | Photos lisibles |
|---|---|---|---|
| 1 | 3,4 | 2,1 | 4 |
| 2 | 3,5 | 2,3 | 3 |
| 3 | 2,1 | 1,4 | 5 |
| 4 | 2,1 | 1,4 | 2 |

La force est choisie sur ces mêmes photos cachées : le gain réel peut être un peu plus faible. La pose de chaque photo
n'est pas recalculée.

Les lèvres suivent la même règle avec les repères. La correction tient pour les sujets 2, 3 et 4 ; elle est refusée pour
le sujet 1.

Volume contrôlé avec le relief que Sapiens2 lit sur chaque photo, jamais utilisé pour ce calage (cheveux exclus, écart
quadratique en mm, avant puis après) : sujet 1 1,33 puis 1,31 ; sujet 2 1,62 puis 1,60 ; sujet 3 3,28 puis 3,32 ; sujet 4
2,34 puis 2,26. Le volume n'est donc ni dégradé ni nettement amélioré. Sapiens2 lit partout un nez moins avancé, y compris
pour le sujet 3 dont le profil confirme l'avancée : ce n'est pas une vérité de référence. Le nez du sujet 4 reste incertain.

## Cheveux en mèches

Un modèle externe (SAFE-Hair) propose environ 24 000 mèches à partir d'une photo. Elles sont posées sur la tête par les
repères des yeux et du nez, puis leur contour est calé sur celui des cheveux de la photo.

| Sujet | Haut avant | Haut après | Côtés avant | Côtés après |
|---|---|---|---|---|
| 1 | −4,8 % | +0,2 % | −12,5 % | −0,1 % |
| 2 | −7,7 % | −0,8 % | +1,2 % | +0,2 % |
| 3 | +4,5 % | +0,5 % | −6,9 % | −0,2 % |
| 4 | +3,4 % | −0,1 % | −0,4 % | +0,1 % |

Écart moyen du contour, en pourcentage du rayon, sur la photo qui a servi au calage : ce n'est pas un contrôle
indépendant. L'arrière n'est vu sur aucune de ces photos : forme et couleur y sont devinées.

`groom_alembic.py` écrit le fichier pour Unreal. Vérifié une fois dans l'éditeur 5.9 en ligne de commande : 24 140 mèches
et 511 guides reçus. L'attache à un MetaHuman et le rendu dans Unreal ne sont pas vérifiés.

`hair_adjust.py` règle la coiffure sans toucher à l'original : teinture, teinte, saturation, clarté, épaisseur, frisottis,
longueur et nombre de segments, avec trois courbes de Bézier de la racine à la pointe (épaisseur, frisottis, clarté).
L'aperçu et le fichier Unreal suivent les mêmes formules. Une mèche rallongée est prolongée vers le bas : c'est une
invention, pas une mesure.

## Expression : comparer à la bonne

Une tête au repos paraît moins ressemblante qu'une photo souriante, même quand sa forme est juste : comparer avec
l'expression mesurée sur la photo affichée. Le fondu qui immobilise le cou doit suivre la distance au cou, pas une hauteur :
la nuque monte plus haut que la bouche, et un seuil de hauteur figeait tout le bas du visage.

## Leçon du contrôle

Un détecteur de repères devine le coin de l'œil même quand la peau le recouvre : les
écarts de contour restaient sous 4 % alors qu'un cinquième de l'œil était caché. Le
contrôle combine donc deux mesures : `measure` sur les images et `hidden_opening` sur les
masques de profondeur du maillage.

## Limites

- Longueur des cils : la mesure sur photo est instable quand ils sont clairsemés ou
  maquillés ; elle n'est pas bloquante.
- Sourcil caché par une mèche : non jugé, la teinte de l'autre est utilisée.
- Le pli de la paupière supérieure est un relief d'éclairage, pas de géométrie.
- Les cils du bas commencent trop brusquement côté nez.
- En rendu éclairé, l'iris paraît plus sombre qu'en rendu sans éclairage ajouté.
- Le sujet 3 a servi à corriger la règle de choix des photos : il n'est plus un contrôle indépendant.
- En rendu éclairé, les reflets voilent un peu l'iris.
- La profondeur de l'iris n'existe que dans la visionneuse.
- L'albédo garde de légers traits au menton et au crâne ; seule la texture photo utilise le nouveau raccord.
- Le seul sujet indépendant dépassait plusieurs seuils et a depuis servi aux corrections : il n'y a plus de contrôle indépendant.

## Un modèle par photo, puis un vote : essai

Une identité GNM est ajustée sur chaque photo seule. Les têtes sont alignées, la plus éloignée des autres est écartée, le reste est moyenné. On compare à l'ajustement commun sur une photo cachée (repères rigides du visage, pose recalculée, erreur en % de la largeur du visage).

| Sujet | Photos | Ajustement commun | Vote | Vote meilleur |
|---|---|---|---|---|
| 1 | 4 | 1,04 | 1,10 | 1 sur 4 |
| 2 | 3 | 1,01 | 1,05 | 0 sur 3 |
| 3 | 5 | 2,00 | 1,78 | 5 sur 5 |
| 4 | 3 | 2,19 | 2,18 | 2 sur 3 |

Avec deux photos restantes il n'y a rien à écarter : le vote est alors une moyenne. Le gain ne se voit que sur un seul sujet, celui qui a cinq photos. Il n'est donc pas activé par défaut.

## Lumière par photo et peau commune

Chaque photo reçoit sa propre lumière (neuf harmoniques sphériques par couleur). À partir de quatre photos, la peau est commune : teinte accordée entre les photos, grain pris sur la meilleure. Écart de couleur moyen (Lab) entre la photo et le rendu, simple gain de teinte puis lumière par photo :

| Sujet | Gain simple | Lumière par photo |
|---|---|---|
| 1 | 10,2 | 5,5 |
| 2 | 12,5 | 5,3 |
| 3 | 10,5 | 7,7 |
| 4 | 12,7 | 9,9 |

La peau commune baisse encore l'écart des deux sujets qui ont assez de photos : 8,16 → 7,45 (sujet 1) et 8,78 → 7,65 (sujet 3). La mesure porte sur les photos utilisées, pas sur des photos cachées.

## Correction de forme par Sapiens2, au choix

Le relief Sapiens2 de chaque photo est aligné sur la tête, et l'écart le long de la normale est moyenné entre les photos, réduit là où elles se contredisent, lissé et borné à 5 mm. L'utilisateur choisit la force de 0 à 100 % ; 0 % par défaut. La correction part aussi dans l'export.

Essai : la correction est calculée sans une photo, puis comparée au relief Sapiens2 de cette photo (écart moyen en mm).

| Sujet | 0 % | 50 % | 100 % |
|---|---|---|---|
| 1 | 0,85 | 0,66 | 0,67 |
| 2 | 0,85 | 0,59 | 0,59 |
| 3 | 0,91 | 0,78 | 0,84 |
| 4 | 0,85 | 0,79 | 0,92 |

Autour de 50 % est le meilleur compromis. L'essai montre que les reliefs Sapiens2 s'accordent d'une photo à l'autre, pas qu'ils sont justes. Le nez est exclu : la correction l'aplatissait et éloignait ses repères de la photo dans la plupart des vues.

## Yeux : iris de référence, pupille, voile

- Le dessin de l'iris vient de huit iris réels ; la teinte reste celle des photos. L'utilisateur peut changer d'iris, de couleur et de taille de pupille.
- La pupille passe de 0,32 à 0,38 du rayon de l'iris, valeur fixe : sa mesure sur photo variait de 0,20 à 0,54 pour une même personne.
- L'iris paraissait trop clair à cause de la couche de cornée, qui ajoutait un voile gris uniforme, et non à cause de sa texture. Seuls les reflets francs restent.
- Le bord de l'iris est fondu sur environ un dixième du rayon.
- Le pli de la paupière est repéré et protégé du retrait des cils peints.

## Méthode du pilote GNM, essayée sur quatre sujets

**Couleur de l'œil réservée au globe : reprise.** La segmentation compte l'œil dans la peau. La projection posait donc du blanc et de l'iris sur la paupière, surtout au coin interne. L'ouverture de la photo, élargie de 1,2 % de la distance entre les pupilles, est maintenant exclue pour les texels de peau : 2 400 à 3 200 texels par photo en 1024.

**Ouverture des paupières sur le maillage : non reprise.** Le recouvrement (IoU) entre le globe visible et le contour de la photo est de 0,72 à 0,86 sur les vues principales. Une ouverture propre à chaque photo l'améliore. Une ouverture commune, choisie sans la photo jugée, le laisse en moyenne au même niveau, et le dégrade pour l'œil droit du sujet 3 (0,62 → 0,50) : l'ouverture change avec l'expression. La méthode convient à une tête faite d'une seule photo.

## Couleur de la peau, au choix

GNM ne fournit pas de texture de peau. Trois couleurs sont proposées, à l'écran et dans l'export : l'albédo (photos sans leur lumière, par défaut), la photo directe (sa lumière comprise, aucune autre n'est ajoutée) et un teint uni pour juger la forme.

## Joues et sourire

Sur le sujet 3, les photos souriantes gonflent les joues de 2,5 à 5 mm par rapport au repos. Sapiens2 ne trouve pourtant pas d'excès qui suive le sourire : sur les vues lisibles des quatre sujets, la corrélation entre le gonflement et l'écart demandé est de 0,06. Aucune correction du sourire n'est donc ajoutée.

## Contour de chaque élément, photo contre rendu

Le même analyseur de visage lit la photo et le rendu pris avec la même caméra ; les contours sont comparés élément par élément. Sur la vue de face du sujet 1 : yeux 0,4 mm, lèvres 0,6 mm, sourcils 0,6 à 1,1 mm, visage 1,4 mm. Trois causes de perte de ressemblance ont été trouvées :

- **Visage trop étroit.** Les bords touchés par les cheveux étaient ignorés. Or une peau visible hors du maillage prouve que celui-ci est trop étroit ; l'inverse ne prouve rien. Ces points comptent maintenant, dans ce seul sens. L'écart de contour baisse sur 13 photos cachées sur 15, et la force reste choisie en cachant une photo à la fois.
- **Peau trop lisse.** L'accord entre photos effaçait plis, rougeurs et grains de beauté. La photo principale compte maintenant trois fois plus.
- **Queue des sourcils coupée** quand elle est pâle dans la texture : sa longueur vient des repères de la photo.

L'analyseur voyait aussi le nez 3 mm trop étroit. Les repères des ailes le situent à 0,5 mm près : c'est le pli de l'aile, effacé de la texture, qui trompait la mesure. La forme n'est pas changée.

## Trois juges indépendants, puis le menton

Le calage de la forme suit déjà les repères MediaPipe à moins d'un demi-pixel : ils ne peuvent pas juger le résultat. Trois juges qui ne servent pas au calage ont été comparés sur cinq sujets (17 photos) :

- **DenseMarks** retrouve chaque point de peau sur les autres photos ; on vérifie que la 3D le place au même endroit. Haut de la pommette : 0,9 à 1,2 % de l'écart entre les yeux sur les cinq sujets, soit moins de 1 mm. Une correction de la hauteur des pommettes ne se justifie donc pour aucun sujet.
- **face-alignment** (68 points) sur la photo, contre les mêmes points de la 3D : yeux, nez et bouche à 1–3 %. Les sourcils (2 à 6 %) et le bout du nez (9 %) sont décalés sur tous les sujets dans le même sens : le juge et la 3D ne définissent pas ces points au même endroit. Ces zones ne sont jamais corrigées.
- **Deep-MVLM** place ses repères sur la 3D seule (erreur propre de 6 à 10 mm). Il confirme le sens des écarts, pas leur valeur.

Le menton est la seule zone où des juges s'accordent sur un écart : sur les sujets 1 et 5, le menton de la photo est plus bas que celui de la 3D.

**Correction du menton.** Un seul déplacement vertical du bas du visage, commun à toutes les photos (`chin_height.py`). Il n'est appliqué que si au moins deux photos lisibles sont d'accord sur le sens de l'écart, et si chaque photo cachée à tour de rôle est améliorée par la valeur tirée des autres. Résultat : sujet 5, −2,75 mm (écart 5,6 % → 0,3 %) ; sujet 3, +1,75 mm (3,3 % → 0,5 %). Sujets 1, 2 et 4 : inchangés (photos en désaccord, ou photo cachée non améliorée).

**Limites de cette correction.** La limite de rotation des photos lisibles est passée de 0,6 à 0,8 après un premier essai qui écartait le sujet 5 faute de photos ; elle n'a pas été vérifiée sur un sujet neuf. Le sujet 5 n'a que deux photos lisibles : la preuve y est faible. Sur le sujet 3, quatre photos sur cinq vont dans le même sens.

**Allers-retours entre corrections.** Contrôle par sommet sur les étapes de forme (paupières, nez, dos du nez, contour, lèvres, menton) : il y en a, petits et localisés. Sujet 3 : le contour reprend jusqu'à 1,0 mm aux paupières (11 sommets sur 751). Sujet 4 : les lèvres reprennent jusqu'à 0,7 mm au contour (3 sommets par zone). Aucun sur les sujets 1, 2 et 5. Le contour atteint par ailleurs son plafond de 5 mm sur les sujets 3 et 4. Un premier contrôle, fait sur des moyennes par zone, ne voyait rien de tout cela.

**Dans l'interface.** Un bouton lance le juge : tableau des écarts par zone, accord entre photos, et chaque photo avec les repères du juge et ceux de la 3D en traits fins. Un curseur règle la hauteur du menton ; sa valeur de départ est celle que le juge a validée.

## Raccord tête–corps

`tools/head_body/neck_join.py` raccorde la tête sur un corps au repos : jointure oblique sous la mâchoire, cou du corps posé sur le col de la tête (jusqu'à 5 mm dessous, jamais au-dessus), col de la tête rangé sous la peau du corps plus bas. Le corps reste debout ; seule la tête penche.
