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
| `photo_blend.py` | pose une photo projetée sur la texture complète sans raccord visible ; remet à l'endroit les triangles d'un œil miroir |

`eye_check.measure` compare deux images prises avec la même caméra. Il juge l'image affichée, pas les
repères du maillage. `hidden_opening` complète ce contrôle quand la peau bouche le coin de l'œil. Les seuils sont des réglages de contrôle ; ils ne valident pas une mesure
métrique.

```bash
python -m pytest -q tools/head_eyes/tests
```
