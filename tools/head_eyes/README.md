# head_eyes — contour, couleur et contrôle des yeux d'une tête ajustée

Fonctions indépendantes du moteur de forme (FLAME, GNM converti, autre) et des chemins du
poste. Le worker externe fournit le détecteur de repères, le maillage et le rendu.

| Module | Rôle |
|---|---|
| `landmark_refine.py` | reprend les repères du visage sur des recadrages serrés, tête redressée, et garde la médiane |
| `eyelid_fit.py` | un seul déplacement 3D des repères de paupières, commun à toutes les photos, puis champ lisse sur la peau |
| `rest_gaze.py` | donne à la tête au repos l'ouverture et le regard d'une photo ; recentre les globes ; repère un iris bicolore |
| `iris_detail.py` | ajoute des fibres plausibles à l'iris, redessine la pupille en cercle, donne au blanc la teinte de la photo sans bleu, lit l'œil sur un globe lisse |
| `skin_cleanup.py` | cils peints dans la peau, comblement par la peau voisine, fondu du relief au bord de la zone vue, grain sans trait entre deux photos, lumière colorée réduite, grain borné, faux bord aplani dans le relief |
| `groom_alembic.py` | écrit des mèches dans un fichier Alembic pour l'importeur Groom d'Unreal Engine 5 |
| `nose_ridge.py` | avancée du dos du nez lue sur le contour d'une photo de profil |
| `held_out.py` | choisit la force d'une correction de forme en cachant une photo à la fois |
| `eye_check.py` | mesure l'œil de la photo et celui du rendu avec les mêmes fonctions et signale les écarts |
| `chin_height.py` | hauteur du menton calée sur plusieurs photos par un juge de repères indépendant ; consensus des photos et photo cachée avant de bouger |
| `photo_blend.py` | pose une photo projetée sur la texture complète sans raccord visible ; remet à l'endroit les triangles d'un œil miroir |

`eye_check.measure` compare deux images prises avec la même caméra. Il juge l'image affichée, pas les
repères du maillage. `hidden_opening` complète ce contrôle quand la peau bouche le coin de l'œil. Les seuils sont des réglages de contrôle ; ils ne valident pas une mesure
métrique.

```bash
python -m pytest -q tools/head_eyes/tests
```

## Correction des paupières et de la texture sur le pilote GNM

[Recette détaillée et réglages du pilote](GNM_PILOTE_METHODE.md)

Deux défauts se superposaient. La peau du maillage masquait une partie du globe visible sur la photo. En parallèle, la projection de la photo reportait du blanc de l’œil et de l’iris sur la peau. Le pilote local a corrigé la forme et la projection séparément.

1. **Mesurer l’ouverture sans texture.** Affiner les repères 2D avec le travail 9F et former un polygone par œil à partir des contours supérieur et inférieur. Garder la pose et la caméra du portrait fixes. Rasteriser séparément la peau et chaque globe, puis comparer leurs profondeurs pour isoler le globe visible. Écarter la cornée transparente de ce calcul. Comparer les masques par leur intersection divisée par leur union (IoU), œil par œil.
2. **Ouvrir les paupières sur le maillage.** Tester d’abord le champ lisse de `eyelid_fit.py` à partir de correspondances entre les contours 2D. Sur ce GNM, certaines amplitudes de cette adaptation repliaient des triangles. Le pilote a retenu un déplacement vertical progressif des sommets de peau autour de chaque œil, plus fort au milieu et atténué aux coins, converti des pixels vers les unités du maillage avec la profondeur et la focale. Choisir une amplitude qui améliore les deux IoU et rejeter les variantes qui retournent un triangle déplacé ou réduisent trop son aire. Reporter le déplacement dans le repère du maillage au repos par une rotation locale et y vérifier aussi les triangles.
3. **Réserver la couleur de l’œil au globe.** Reprojeter la photo sur le maillage corrigé avec les contrôles de visibilité de `observed_uv_bake.bake_mesh_only`. Dilater les polygones d’ouverture de 2 px pour exclure leur voisinage du prélèvement de peau. Pour l’intérieur de chaque globe, éroder son polygone de 1 px et prélever uniquement dans la zone restante de l’œil correspondant. Cette marge réduit les mélanges au bord lors du prélèvement bilinéaire.
4. **Raccorder les texels manquants.** Au bord de l’ouverture, prolonger la couleur voisine sur le globe avant de la fondre vers une teinte neutre. Un remplissage uniforme jusqu’au bord créait un filet clair le long de la paupière. Conserver les couleurs observées et leur masque. Les vues en argile, en texture observée et en texture complète permettent de contrôler séparément la forme, la provenance de la couleur et le raccord.

Le chevauchement avec le contour de la photo a augmenté pour les deux yeux sur la vue de face du pilote. Les vues à ±45° servent à l’inspection du volume et des raccords. La mesure utilise la photo qui a servi à la correction. La fidélité sur une autre photo, le contact paupière–globe, les clignements et la conservation de la forme après transfert MetaHuman restent à vérifier. Les scripts d’adaptation GNM ont été exécutés dans le pilote local. Le dépôt fournit les briques 9F et les outils de contrôle, et cette section documente leur adaptation.

## Comparer la ressemblance après transfert MetaHuman

Pour chaque vue, exporter la photo orientée et les deux rendus de tête au même cadrage. Le stade `source` reçoit le rendu de la tête corrigée, par exemple GNM. Le stade `metahuman` reçoit le rendu du visage préparé via **From Template**. Le worker externe donne, pour chaque image, un tableau NPY de 478 repères MediaPipe en coordonnées pixel XY. Utiliser les mêmes conventions de repères et la même caméra pour les trois images. Appliquer l’orientation EXIF avant de produire les images et les repères.

```json
{
  "views": [
    {
      "id": "face",
      "eye_appearance": true,
      "photo": {"image": "photo.png", "landmarks": "photo.npy", "pose": "pose-photo", "camera": "face"},
      "source": {"image": "gnm.png", "landmarks": "gnm.npy", "pose": "pose-photo", "camera": "face"},
      "metahuman": {"image": "mh.png", "landmarks": "mh.npy", "pose": "neutre-rig", "camera": "face"}
    }
  ]
}
```

```powershell
python tools/head_eyes/metahuman_likeness.py --manifest vues.json --out diagnostic-ressemblance
```

- Les chemins relatifs partent du dossier du manifeste. Ajouter une entrée pour chaque angle, une fois les images et repères préparés. Chaque paire est mesurée quand ses identifiants de caméra et de pose correspondent. Dans l’exemple, les mesures vers le neutre MetaHuman sont laissées de côté. Pour mesurer la perte de transfert au neutre, utiliser le même neutre sur la tête source et sur MetaHuman. Les identifiants déclarent un appariement vérifié par l’opérateur.
- Pour les profils et les occultations, ajouter `visible` à chaque stade concerné. Le fichier NPY contient 478 booléens. Sans ce masque, les points à l’intérieur de l’image sont considérés comme visibles. Activer `eye_appearance` pour une vue sans occultation des yeux, avec les deux rendus sans éclairage ajouté. Les mesures d’iris et de sourcil du contrôle 9F sont alors disponibles selon les pixels valides.
- Pour vérifier une paupière qui couvre le globe, un rendu peut renseigner par exemple `"eye_masks": {"right": {"visible": "oeil-droit-visible.npy", "opening": "oeil-droit-ouverture.npy"}}`. Ces masques de profondeur booléens ont les dimensions de l’image. Le rapport donne la part de la largeur de l’ouverture masquée.

`report.json` sépare l’écart photo → tête corrigée, l’écart photo → MetaHuman et le changement tête corrigée → MetaHuman. Les déplacements par région sont en pixels et, lorsque les deux coins externes sont visibles, en pourcentage de leur distance sur la photo. Les régions comptent seulement les repères visibles dans les deux images. Chaque `view-*.png` juxtapose les trois sources avec leur pose et leur caméra. Les résultats restent des diagnostics d’image à vérifier sur des vues réservées. [Préparation du maillage MetaHuman](../../docs/9G_METAHUMAN_UV.md)
