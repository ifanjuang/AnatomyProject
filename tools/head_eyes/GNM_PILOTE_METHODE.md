# Refaire le diagnostic et la correction des yeux sur GNM

Cette recette décrit le pilote local GNM V4. Elle part d’une tête ajustée à un portrait et de sa version au repos. Les coefficients ci-dessous décrivent l’essai réalisé. Ils doivent être requalifiés si la résolution, la caméra, la morphologie ou le maillage changent.

## Entrées et conventions

- Portrait orienté, repères MediaPipe affinés par 9F dans ses coordonnées pixel, et matrice intrinsèque `K` du recalage GNM. Garder la même photo, la même pose et la même caméra pour chaque variante.
- Sommets au repos et en pose photo dans le même ordre, triangles communs et UV par coin. En pose photo, `X` pointe à droite, `Y` vers le bas et `Z` vers l’avant de la caméra dans la scène. Les déplacements du pilote sont en mètres côté maillage.
- Identifier séparément la peau, l’intérieur de chaque globe et les cornées transparentes. Dans l’UV GNM du pilote, la peau utilise l’UDIM 1001, le globe gauche le 1002, le droit le 1004 et les cornées les 1003 et 1005. Gauche et droite désignent les côtés du sujet.

## Mesure et déformation

1. Pour chaque œil, fermer le polygone des repères `UPPER` et `LOWER` de [eye_check.py](eye_check.py). Limiter le raster au recadrage des yeux et décaler le point principal de `K` de l’origine du recadrage. Avec [raster_envelope](../../generation/sharp2/mhr_evidence.py), calculer séparément les profondeurs de la peau et de chaque globe. Un pixel dont le globe est rencontré est visible si la peau est absente ou si `z_globe < z_peau + 0,0001 m`. Exclure les cornées de ce test. Conserver l’aire du globe visible et l’IoU avec le polygone photo.
2. Tester deux champs. Le premier utilise [eyelid_fit.smooth_field](eyelid_fit.py), avec des ancrages barycentriques sur les triangles visibles près des bords supérieur et inférieur. Le second ouvre progressivement la peau autour du milieu de l’œil. Pour ce dernier, utiliser les bornes du masque photo `x0, x1, y0, y1`. Limiter le champ aux sommets de peau dans une fenêtre élargie de 5 px à gauche et à droite, 15 px en haut et 12 px en bas. Pour un sommet projeté en `(x, y)`, calculer

   ```text
   u = clamp((x - x0) / (x1 - x0), 0, 1)
   t = (y - (y0 + y1) / 2) / ((y1 - y0) / 2)
   dy_px = 5 * sin(pi * u)^1.35 * exp(-0.5 * ((abs(t) - 0.65) / 0.55)^2) * tanh(2 * t)
   dy_m = clamp(force * dy_px * z / fy, -0.0025, 0.0025)
   ```

   Le signe de `t` éloigne les deux paupières l’une de l’autre. Le sinus ramène le déplacement à zéro aux extrémités horizontales. `fy` et `z` convertissent ce déplacement écran en déplacement du sommet le long de l’axe vertical caméra.
3. Balayer les forces `0.12, 0.25, 0.5, 0.75, 1, 1.25, 1.5` pour chaque champ avec et sans l’option [slide_on_globe](eyelid_fit.py). Sur les triangles déplacés d’aire initiale significative, rejeter un produit scalaire nul ou négatif entre les normales avant/après, ou une aire finale inférieure à 30 % de l’aire initiale. Garder les candidats qui améliorent les deux IoU et choisir celui dont la somme des IoU est la plus haute. Le pilote a retenu le champ progressif à **0,75**, sans glissement. Le champ par ancrages repliait des triangles à certaines amplitudes.
4. Reporter les déplacements sur les mêmes indices dans le maillage au repos. Estimer par SVD, pour chaque œil, la rotation locale entre pose photo et repos à partir de sommets voisins immobiles. Appliquer cette rotation aux vecteurs de déplacement et vérifier les normales et les aires au repos. Ce contrôle géométrique ne teste pas toutes les auto-intersections ni le contact en mouvement.

## Projection et raccord des couleurs

1. Recalculer les normales et projeter l’image sur le maillage corrigé via [observed_uv_bake.bake_mesh_only](../../generation/sharp2/observed_uv_bake.py). Le pilote utilise 1 024² texels pour la peau, 512² par globe, `min_cos=0.18` et `occlusion_tol=0.0035` (tolérance relative de profondeur). La cornée transparente est écartée de l’enveloppe. Appliquer le masque du portrait qui exclut le fond et les vêtements.
2. Pour **la peau**, exclure les prélèvements dans l’union des polygones d’ouverture dilatée par un noyau 5 × 5. Pour **chaque globe**, conserver uniquement les prélèvements à l’intérieur du polygone de l’œil correspondant érodé par un noyau 3 × 3. Appliquer les marges dans l’image source, avant de déclarer les texels observés. Conserver un masque d’observation distinct.
3. Pour éviter le filet clair créé par le premier remplissage uniforme, prolonger sur les texels manquants de chaque globe la couleur du texel observé le plus proche dans l’UV. Lisser cette extension avec un filtre gaussien de 2 texels, puis la fondre vers une teinte neutre avec le poids `exp(-0.5 * (distance_uv / 24)^2)`, où `distance_uv` se mesure en texels de l’atlas 512². Restaurer exactement les RGB observés après le mélange. Sur la peau, remplir les zones manquantes à partir des 20 texels observés les plus proches sur le maillage au repos, puis fondre vers une couleur de peau de référence avec la distance 3D. Ces extensions restent des couleurs estimées.

## Contrôle et limites

Comparer d’abord la géométrie seule en argile, puis la texture observée avec son masque et enfin la texture complète. Noter l’aire visible, l’IoU par œil, les tests de triangles et le nombre de texels exclus du prélèvement de peau. Examiner le bord des paupières dans la vue de face et à ±45°. Le portrait de face a servi à la fois au réglage et au score. Les vues réservées, le clignement et le transfert MetaHuman demandent leurs propres contrôles. Les scripts qui orchestrent ce pilote restent locaux. Les fonctions partagées sont accessibles depuis le [README du module](README.md).
