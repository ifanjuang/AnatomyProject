# Suivi de mouvement

Suit des points et des zones sur une vidéo, et mesure leur mouvement par rapport à un repère (thorax, lombes). Moteur sans interface, interface PySide6, export JSON et CSV.

## Installation et lancement (Windows, Python 3.11 ou plus)

```
.\run_windows.ps1          # suivi de points seul
.\run_windows.ps1 -Pose    # avec la détection de pose
```

Le modèle de pose n'est pas dans le dépôt : télécharger [pose_landmarker_heavy.task](https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_heavy/float16/1/pose_landmarker_heavy.task) et le choisir avec « Détecter la pose ». La vidéo est traitée en local.

## Utilisation

1. Ouvrir la vidéo, puis (conseillé) détecter la pose.
2. Poser les repères : au moins un de type `reference`, puis des `point` ou des `region` (cliquer les coins, « Fermer la zone »). « Proposer les repères ici » en place d'approximatifs selon la pose, de face ou de dos : **à vérifier un par un**.
3. Cocher « Marque sombre » pour un grain de beauté, un tatouage ou une pastille.
4. « Suivre », puis contrôler à l'image. Recliquer un point sur une autre image le corrige ; clic droit supprime un placement. Un point perdu reste vide, il n'est pas deviné.
5. Définir l'échelle (deux clics sur une règle), et les segments à analyser.
6. Choisir les moteurs, analyser, exporter.

En ligne de commande :

```
python -m motion_tracker --project projet.json --out <nouveau_dossier> --pose-model pose_landmarker_heavy.task --auto-segments --engines ballottement rebond
```

## Avec la pose

Chaque repère est suivi dans le repère du segment le plus proche (tronc, cuisses, bras) : déplacement, inclinaison et distance à la caméra sont retirés avant le suivi. La position relative est projetée sur l'axe du tronc.

## Moteurs

| Moteur | Effet mesuré | Condition |
|---|---|---|
| `ballottement` | Fréquence propre et amortissement | Référence, échelle, mouvement assez vif |
| `rebond` | Amplitude et fréquence dominante, sans modèle | Référence, échelle |
| `cycle` | Mouvement moyen d'un saut ou d'un pas | Au moins quatre cycles |
| `surface` | Surface apparente d'une zone | Zones ; ce n'est **pas un volume** |
| `pose` | Inclinaison, orientation, segments stables | Pose |

## Format JSON (`gs.motion_tracks.v1`)

`fps`, `frames`, `scale` (valeur et origine), `segments`, `tracks.<nom>` (`role`, `position_px`, `relative_mm`, `error_px` ou `area_ratio`, `body_segment`), `camera_cumulative`, `reference_height_mm`, `analysis`, `pose` (33 points en pixels et en mètres estimés). `null` = non mesuré. Seul le nom du fichier vidéo est écrit, pas son chemin.

## Limites

- Une caméra : mouvement dans le plan de l'image ; la profondeur n'est pas mesurée.
- Pas de mesh ni de volume ; le mesh du Human Asset Baker n'est pas encore relié (« Exporter l'image » sert à l'alimenter à la main).
- Une échelle `estimee` donne des millimètres indicatifs. Fréquence et amortissement n'en dépendent pas, mais supposent une vidéo à vitesse réelle.
- Un oscillateur à une masse ne décrit qu'un mouvement vertical dominant. Regarder `part_expliquee` et `exploitable`.
- Sans pastilles ni marques, la peau lisse se suit mal.
- Outil de diagnostic : aucune valeur n'est validée métrologiquement.

## Données personnelles

Ne filmer que des personnes majeures ayant consenti à cet usage. Vidéos, projets et exports restent **hors du dépôt**, qui est public. Les tests n'utilisent que des images synthétiques.

## Tests

```
python -m unittest discover -s tests
```
