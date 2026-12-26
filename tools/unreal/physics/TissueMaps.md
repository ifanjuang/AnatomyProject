# Cartes de tissus sur le proxy : distance à l'os, épaisseurs, ancrages

`tissue_maps.py` calcule, à partir du mesh et du rig seuls, des cartes par sommet du `physics_proxy.npz` du Baker. Diagnostic : épaisseurs illustratives, aucune mesure, aucune activation de `.sphys`.

```
python tools/unreal/physics/tissue_maps.py --proxy <dossier>/physics_proxy.npz --out <nouveau_dossier>
```

Options : `--settings reglages.json` (réglages et repères), `--fat graisse.npz` (tableau `fat_m` par sommet et `proxy_sha256`, par exemple issu d'un transfert HIT, non fourni ici).

## Sorties

- `tissue_maps.npz` : `bone_distance_m`, `bone_segment`, `soft_depth_m`, `skin_m`, `fat_m`, `muscle_m`, `bony_weight`, `retaining_weight`, `anchor_weight`, `mobility`.
- `soft_depth_preview.ply` (bleu 0, jaune 60 mm et plus) et `mobility_preview.ply` (bleu tenu, jaune libre), à ouvrir dans Blender ou MeshLab.
- `report.json` : réglages utilisés, sommets plafonnés ou écrêtés, repli sur tous les os.

## Calcul

- Os = segments entre articulations structurelles. Un sommet ne mesure que les os de son membre (sa région et les voisines de la chaîne) : un bras ne s'ancre pas au thorax.
- `soft_depth` = distance moins rayon d'os, plafonnée par région. Peau et graisse en mètres, muscle = reste.
- `mobility` = (1 − ancrage) × rampe de profondeur (pleine à 30 mm). Valeur relative, pas un paramètre mécanique.

## Repères (reliefs osseux et lignes d'accroche)

Points en mètres dans le repère du proxy, relevés sur le mesh. Aucun repère n'est fourni par défaut.

```json
{
  "schema": "gs.tissue_features.v1",
  "proxy_sha256": "<empreinte du physics_proxy.npz>",
  "priors": {"upper_leg": {"fat_m": 0.018}},
  "features": [
    {"name": "tibia_gauche", "kind": "bony", "regions": ["left_lower_leg"],
     "points_m": [[0.10, 0.45, 0.03], [0.10, 0.12, 0.03]], "inner_m": 0.01, "outer_m": 0.03},
    {"name": "pli_fessier_gauche", "kind": "retaining", "regions": ["left_upper_leg", "torso"],
     "points_m": [[0.05, 0.80, -0.12], [0.16, 0.82, -0.10]], "inner_m": 0.005, "outer_m": 0.025, "strength": 0.8}
  ]
}
```

Les coordonnées de l'exemple sont fictives.

## Limites

- Cage thoracique, bassin et crâne ne sont pas des segments : le plafond de profondeur et les repères les approchent grossièrement. Le ventre et le dos sont les zones les moins fiables. Une surface osseuse estimée (OSSO, SKEL) serait l'étape suivante.
- La distance suit une ligne droite, pas l'intérieur du volume.
- Testé sur fixtures synthétiques seulement. Aucun proxy réel n'a été traité.
