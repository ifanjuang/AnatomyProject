# Splats multi-vues (vidéo, photos tout autour, 360)

Construit un splat 3D d'un **sujet fixe** avec [Nerfstudio](https://github.com/nerfstudio-project/nerfstudio) (Apache 2.0). Différent de Sharp2, qui prédit les splats d'une image, ou d'une vidéo image par image.

```bash
python tools/splats_multivues/gs_multivues.py tour.mp4 D:/sorties/sujet
python tools/splats_multivues/gs_multivues.py D:/photos/sujet D:/sorties/sujet
python tools/splats_multivues/gs_multivues.py camera360.mp4 D:/sorties/piece --360
```

Dans le menu de génération (`generation/sharp2/menu.ps1`) : choisir la source et le dossier de sortie, cocher « 360° » au besoin, puis **Multi-view splat**. Le PLY obtenu s’ouvre dans le visualiseur.

`--simuler` affiche les trois commandes Nerfstudio sans les lancer. Nerfstudio, COLMAP et ffmpeg s'installent dans un environnement séparé, avec des versions fixées ; `NERFSTUDIO_BIN` désigne le dossier de ses commandes. Un GPU NVIDIA est nécessaire.

Prise de vue : sujet immobile, lumière constante, fort recouvrement, un à deux tours à des hauteurs différentes. Une personne doit rester parfaitement immobile.

Limites : repère et échelle arbitraires (le splat n'est pas calé sur la tête de l'atelier), fond reconstruit avec le sujet, rien de métrique. Vérifié avec des commandes simulées seulement : ni Nerfstudio ni COLMAP n'ont été exécutés.

```bash
python -m pytest -q tools/splats_multivues/tests
```
