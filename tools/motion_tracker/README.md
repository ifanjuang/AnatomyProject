# Suivi de mouvement

**Test sur PC, pas à pas : [TEST_PROTOCOL.md](TEST_PROTOCOL.md).**

[Protocole proposé pour les mesures vidéo 3D du corps entier](VIDEO_3D.md)

Suit des points et des zones sur une vidéo, et mesure leur mouvement par rapport à un repère (thorax, lombes). Moteur sans interface, interface PySide6, export JSON et CSV.

## Installation et lancement (Windows, Python 3.11 ou plus)

```
.\run_windows.ps1          # suivi de points seul
.\run_windows.ps1 -Pose    # avec la détection de pose
```

Le modèle de pose n'est pas dans le dépôt : télécharger [pose_landmarker_heavy.task](https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_heavy/float16/1/pose_landmarker_heavy.task) et le choisir avec « Détecter la pose ». La vidéo est traitée en local.

## Utilisation

1. Dans **Vidéo**, ouvrir le fichier et glisser les deux poignées sous le lecteur pour choisir un extrait. Vérifier la cadence affichée.
2. Dans **Repères**, choisir une série et cliquer sur **Détecter et placer la série**. Les positions proposées à partir du squelette sont approximatives. Vérifier chaque point. On peut aussi nommer et placer ses propres références, points et zones. Une référence suffit pour mesurer un déplacement relatif.
3. Vérifier l’échelle estimée par la pose. Pour la calibrer, cliquer sur **Mesurer avec une règle…** puis sur deux graduations dans le plan du mouvement.
4. Cliquer sur **Suivre**. Afficher au choix noms, repères, traces, déplacements et squelette. Recliquer pour corriger un point puis relancer le suivi.
5. Dans **Analyse**, choisir les segments si nécessaire, les moteurs, puis analyser et exporter.

### Extraits

Le nom accepte espaces et accents. Si seul le code sujet est rempli, les extraits prennent automatiquement des noms distincts comme `s03`, `s03 (2)`.

- Sujet : un **nom de code** (`S01`), jamais le vrai nom. Lettres, chiffres, tirets ; pas d'espace. La table de correspondance reste hors de l'outil et du dépôt.
- Pose, suivi, analyse et export ne portent que sur l'extrait en cours. Chaque extrait demande ses propres repères : au moins un placement de chacun dans l'extrait.
- Changer les bornes efface le suivi et la pose déjà calculés, pas les placements.
- La limite de 6000 images vaut par extrait : une vidéo plus longue s'ouvre, il suffit d'en choisir une partie.
- « Enregistrer le projet » garde les extraits. Dans le projet, `last` est exclu.

### Plusieurs tests à la suite

« Ajouter à la file » retient l'extrait affiché avec les réglages cochés (moteurs, caméra, TAPIR, pose, courbure). On peut :

- ajouter plusieurs fois **le même extrait** avec d'autres réglages, pour les comparer ;
- « Ajouter tous les extraits » de la vidéo ;
- ouvrir une **autre vidéo** et continuer à remplir la même file, ou « Ajouter d'autres projets » déjà enregistrés.

« Lancer la file » traite les tests l'un après l'autre : un dossier par test et `comparaison.csv` (une ligne par repère : fréquence, amortissement, amplitude, articulation, remarques). Un test en échec est noté et n'arrête pas les autres. Un même extrait n'est lu qu'une fois s'il est testé plusieurs fois de suite. La file n'est pas gardée à la fermeture. En ligne de commande : `--project a.json b.json --out <nouveau_dossier>`.

Les **segments** servent ensuite à n'analyser que certains moments à l'intérieur de l'extrait. Après détection de pose, choisir la vue et cliquer sur **Détecter et remplacer les segments**. La détection utilise les axes des épaules et des hanches, exige 0,8 s de même orientation et tolère les interruptions brèves (jusqu’à 0,1 s). Elle ne détecte pas les répétitions d’un exercice. Si aucune plage ne convient, les anciennes sont conservées.

Sélectionner une ligne pour aller au début du segment et le supprimer individuellement. Effacer tous les segments de l’extrait rétablit l’analyse de l’extrait entier. Les portions extérieures sont conservées. Relancer l’analyse et enregistrer le projet. Les suggestions de pose restent indicatives.

En ligne de commande, un projet avec extraits produit un dossier par extrait ; `--clip "Nom"` n'en traite qu'un.

En ligne de commande :

```
python -m motion_tracker --project projet.json --out <nouveau_dossier> --pose-model pose_landmarker_heavy.task --auto-segments --engines ballottement rebond
```

### Bilan par sujet

Compare les prises d'un même geste et dit si elles concordent. Deux conditions : le **même sujet** et un nom qui ne change que par son numéro (`face_A1`, `face_A2`). Il se fait tout seul à la fin d'une file, ou par « Bilan par sujet (dossier) » sur un dossier d'exports, ou `--report <dossier>`. Sorties : `bilan.html` à lire, `bilan.csv` pour un tableur.

| Mesure | Moteur à cocher | Écart accepté |
|---|---|---|
| Fréquence | `ballottement` | 0,5 Hz |
| Amortissement | `ballottement` | 0,1 |
| Creux à crête vertical | `amplitudes` | 15 % |
| Déplacement pour 10° | `articulations` | 25 % (proposé) et même articulation |

L'écart va de la plus petite à la plus grande prise. Seules des prises aux mêmes réglages sont comparées ; le même extrait analysé deux fois ne compte que pour une prise. Une mesure non exploitable donne « non mesurable », jamais un accord. Des prises qui concordent montrent que la mesure se répète, **pas qu'elle est exacte**.

## Repère sur trois marques

Cocher « Orienter les axes avec 3 références » (projet : `"frame": "marques"`). La première référence est l'origine, l'axe vertical va vers le milieu des deux suivantes (orienté vers le bas de l'image). Les axes ne dépendent plus de la pose. Une rotation hors du plan de l'image n'est pas corrigée.

## Avec la pose

Chaque repère est suivi dans le repère du segment le plus proche (tronc, cuisses, bras) : déplacement, inclinaison et distance à la caméra sont retirés avant le suivi. La position relative et le mouvement de la référence (dont `reference_height_mm`) sont projetés sur le même axe du tronc.

## Moteurs

| Moteur | Effet mesuré | Condition |
|---|---|---|
| `ballottement` | Fréquence propre (1 Hz à images/s ÷ 4, entre 10 et 30 Hz) et amortissement | Référence, échelle, mouvement assez vif |
| `rebond` | Amplitude et fréquence dominante, sans modèle | Référence, échelle |
| `cycle` | Mouvement moyen d'un saut ou d'un pas | Au moins quatre cycles |
| `amplitudes` | Creux à crête par cycle (vertical et latéral), accélération maximale, avec et sans filtre 6 Hz | Référence, échelle, cycles |
| `geometrie` | Distances aux articulations et entre repères, allongement | Échelle ; pose pour les articulations |
| `surface` | Surface apparente d'une zone | Zones ; ce n'est **pas un volume** |
| `pose` | Inclinaison, orientation, segments stables | Pose |
| `articulations` | Déplacement, surface et courbure de chaque repère selon l'angle des épaules, coudes, hanches et genoux | Pose ; au moins 15° de mouvement et 1,5 s |
| `courbure` | Bombé ou creux au repère, inclinaison de la surface par rapport aux références | Fichier `.npz` de l'atelier |
| `camera` | Déplacement, rotation et zoom de l'appareil dans l'image ; images où le décor n'a pas pu être suivi | Au moins un repère suivi |

### Cadence

C'est le premier réglage qui compte. Essai de synthèse (oscillateur de 5,5 Hz, amortissement 0,30, bruit de 0,5 mm, pose d'un quart d'image, 10 tirages) :

| Images/s | Fréquence trouvée | Amortissement trouvé |
|---|---|---|
| 24 | 5,0 Hz | 0,20 |
| 30 | 5,25 Hz | 0,20 à 0,25 |
| 60, 120, 240 | 5,5 Hz | 0,30 |

Prévoir environ 10 images par oscillation : `frequence_max_conseillee_Hz` vaut images/s ÷ 10. 120 images/s laissent de la marge et réduisent le flou.

Les téléphones filment souvent à cadence **variable**. Les instants réels sont lus dans le fichier ; si le pas est irrégulier, les mesures sont remises à pas régulier avant l'analyse. Une image manquante est interpolée, pas retrouvée. `cadence` dans l'analyse signale les trous et les images répétées. Pour un ralenti, saisir la cadence de prise de vue dans « Corriger la cadence du ralenti… ».

### Caméra fixe ou non

- **Automatique** (par défaut) : une vingtaine d'images sont comparées à la première, sans la personne. Si le décor ne bouge pas (1 pixel, ou 0,1 % de la largeur), rien n'est compensé ; sinon le mouvement est retiré.
- **Fixe** : rien n'est compensé. À choisir sur pied : le bruit de suivi du décor n'entre plus dans les mesures. Si le décor bouge quand même, le moteur `camera` et le tableau le disent.
- **En mouvement** : toujours compensée.

Le choix est gardé dans le projet (`camera`). En ligne de commande : `--camera auto|fixe|mobile`.

### Tissus et articulations

`articulations` cherche, pour chaque repère, l'articulation qui explique le mieux son mouvement : variation pour 10°, retard, courbe angle → écart (utile pour les formes correctives d'un rig), et `reste_p95_p5`, ce que l'angle n'explique pas (rebond et bruit). `part_expliquee` est jugée sur des morceaux de vidéo laissés de côté ; sous 0,5, ne pas s'en servir. Si deux articulations bougent ensemble, l'outil le dit au lieu de choisir. Pour les séparer, filmer un membre à la fois, lentement, puis vite.

Les angles sont estimés en 3D par la pose. Une rotation du corps devant l'appareil imite une déformation.

### Courbure

Dans l'atelier, Analyse, cocher « Courbure » et les données brutes sur la **même vidéo**, puis ici « Importer la courbure (.npz) » ou `--curvature`. Le recalage se fait sur les instants du fichier, y compris pour un extrait. À 5 images/s (réglage courant de l'atelier), elle suit la posture, pas le rebond.

L'accélération imposée est lissée sur 33 ms. La version précédente lissait sur 0,1 s : sur signal synthétique à réceptions brèves, elle trouvait 4,75 Hz au lieu de 5,25. Le résultat de l'ancien lissage reste affiché sous `avec_lissage_0_1s` ; un écart entre les deux mesure l'incertitude. Au-dessus de 10 Hz, les essais synthétiques sous-estiment la fréquence d'environ 1 Hz et deviennent peu fiables avec un bruit de suivi d'1 mm.

## TAPIR (suivi alternatif)

Sous Windows, lancer une première fois `run_generator_windows.ps1`, fermer le générateur puis exécuter `.\install_tapir_windows.ps1` depuis ce dossier. Le script installe les dépendances dans le Python du générateur et vérifie le modèle téléchargé. Relancer le générateur et cocher TAPIR dans Analyse avant de suivre les points.

BootsTAPIR ([google-deepmind/tapnet](https://github.com/google-deepmind/tapnet), Apache-2.0, poids compris). Non inclus :

```
pip install torch einshape dm-tree
pip install git+https://github.com/google-deepmind/tapnet
```

Télécharger [bootstapir_checkpoint_v2.pt](https://storage.googleapis.com/dm-tapnet/bootstap/bootstapir_checkpoint_v2.pt) (environ 220 Mo), cocher « Suivre avec TAPIR » ou passer `--tapir`. Utilise CUDA si présent. Sur processeur (4 cœurs, Linux), compter environ 80 s par point pour 96 images ; sur un segment essayé, l'écart avec le suivi par défaut était de 1,3 px en médiane.

## Sports2D et OpenCap

- [Sports2D](https://github.com/davidpagnon/Sports2D) (BSD-3) : `pip install sports2d`, de préférence dans un environnement séparé, puis « Lancer Sports2D » ou `--sports2d`. Ses angles (`.mot`) et points (`.trc`) sont joints à l'export sous `external`, avec leurs propres instants et unités. La convention de signe des angles change avec le côté présenté à la caméra.
- [OpenCap](https://github.com/opencap-org/opencap-core) et [OpenCap Monocular](https://github.com/utahmobl/opencap-monocular) : lancés à part (Monocular : carte NVIDIA, Ubuntu documenté, usage **non commercial**), puis « Importer .mot / .trc » ou `--import-motion`. Lecture seule : ils ne sont ni installés ni lancés d'ici.

## Dans Human Asset Baker

L'interface du Baker a un onglet « Mouvement » : `pip install -e ".[ui,motion]"` dans `tools/sapiens_physics_baker`. L'exécutable PyInstaller ne l'inclut pas encore.

## Format JSON (`gs.motion_tracks.v1`)

`fps`, `frames`, `scale` (valeur et origine), `segments`, `tracks.<nom>` (`role`, `position_px`, `relative_mm`, `relative_lateral_mm`, `error_px` ou `area_ratio`, `courbure`, `inclinaison_deg`, `body_segment`), `camera_cumulative`, `times_s` (instants réels, si le pas est irrégulier), `reference_height_mm`, `analysis`, `pose` (33 points en pixels et en mètres estimés). `null` = non mesuré. Seul le nom du fichier vidéo est écrit, pas son chemin. Pour un extrait, `clip` donne nom, sujet, détail et bornes ; les images et les temps se comptent alors depuis son début. Les fichiers `external` (Sports2D, OpenCap) gardent les temps de la vidéo entière.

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
