# Test sur PC : mesure du mouvement

But : vérifier que l'outil s'installe et que **deux prises identiques donnent le même résultat**. Ce test ne valide pas l'exactitude : aucune mesure de référence (capture de mouvement) n'est disponible.

## 0. Avant de filmer

- Personne **majeure** ayant donné son accord écrit pour être filmée et mesurée, avec une durée de conservation convenue ; elle peut arrêter à tout moment.
- Vidéos, projets et exports restent sur le PC, **hors du dépôt** (public). L'export JSON contient la pose du corps : c'est une donnée personnelle.
- Arrêter en cas de gêne ou de douleur. Séries courtes.

## 1. Installation (une fois)

Prérequis : Windows 64 bits, Python 3.11 à 3.13 dans le PATH, Git.

```
git checkout main
git pull --ff-only
cd tools\motion_tracker
powershell -ExecutionPolicy Bypass -File .\run_generator_windows.ps1 -Check
```

Attendu : `"ok": true`. Sinon, transmettre `%LOCALAPPDATA%\AnatomyProject\motion-selftest\selftest_report.json` (versions et erreur, sans donnée personnelle) et s'arrêter là.

Puis ouvrir le générateur, onglet **Mouvement** :

```
powershell -ExecutionPolicy Bypass -File .\run_generator_windows.ps1
```

Le premier lancement télécharge le modèle de pose (environ 30 Mo).

## 2. Marques

Pastilles sombres mates d'environ 1 cm, ou points au crayon cosmétique.

| Vue | Références, **à créer dans cet ordre** | Points étudiés |
|---|---|---|
| Face | `sternum` (creux en haut du sternum), `cote_d`, `cote_g` (bas des côtes) | `sein_d`, `sein_g`, `nombril` |
| Dos | `sacrum`, `fossette_d`, `fossette_g` (bas du dos) | `fesse_d`, `fesse_g` (point le plus saillant), `hanche_d`, `hanche_g` |

Le premier repère de référence est l'origine ; l'axe vertical va de lui au milieu des deux suivants (ou l'inverse s'il est en dessous).

## 3. Tournage

- Téléphone ou caméra **sur pied**, fixe, à hauteur de la zone, à 2 ou 3 m, zoom léger.
- 1080p, **60 images/s minimum** pour la poitrine (recherche jusqu'à 15 Hz), **120 minimum et de préférence 240** pour ventre et membres (jusqu'à 30 Hz). Le mode ralenti est utilisable si l'on saisit ensuite la cadence de prise de vue dans « Corriger la cadence du ralenti… ». Noter la cadence réglée.
- Lumière forte et diffuse, fond texturé et immobile.
- Une règle ou un mètre visible, **dans le plan du corps**.
- Le sujet reste de face (ou de dos), **sans tourner**.
- Extraits de **2 000 images maximum** (une vidéo plus longue se découpe dans l'outil) : 30 s à 60 images/s, 16 s à 120, 8 s à 240. Essai en 1080p avec la pose : 1 200 images en moins de 2 minutes et 3,7 Go de mémoire.
- Dans l'outil, choisir « Caméra fixe (sur pied) » ; il signale un appareil qui a bougé.

| Prise | Mouvement | Répétitions |
|---|---|---|
| A | Immobile 3 s, puis 6 chutes sur les talons (monter sur la pointe des pieds, relâcher), 2 s de pause entre chacune | 2 prises |
| B | Sauts à 100 puis 120 puis 140/min (métronome), 10 s chacun | 2 prises |

Faire A et B de face, puis de dos. Nommer `face_A1`, `face_A2`, `dos_B1`, etc.

### Prise C : ventre, fesses et membres, muscle relâché puis contracté

Cadrer **serré sur la zone** (1 m environ, 120 à 240 images/s) : les déplacements attendus sont de quelques millimètres. Mouvement : les chutes sur les talons de la prise A, 6 par clip à 120 images/s, 3 à 240. Deux prises **relâché**, deux prises **contracté** (effort tenu, constant).

| Zone | Vue | Références (os, sous la peau) | Points étudiés |
|---|---|---|---|
| Ventre | face | `sternum`, `cote_d`, `cote_g` | `ventre`, `nombril` |
| Fesses, hanches | dos | `sacrum`, `fossette_d`, `fossette_g` | `fesse_d`, `hanche_d` |
| Cuisse | face | `rotule`, `crete_iliaque` | `cuisse` (milieu) |
| Mollet | profil | `malleole`, `genou_externe` | `mollet` |
| Bras pendant | profil | `acromion`, `coude` | `triceps` |

Pour la cuisse, le mollet et le bras, laisser « Orienter les axes avec 3 références » décoché. La pose n'est pas nécessaire sur un cadrage serré. Nommer `cuisse_relache1`, `cuisse_contracte1`, etc.

### Prise D : tissus selon les articulations

Un seul membre à la fois, le reste immobile, sans tourner le corps. Lever puis baisser un bras (ou une jambe) sur toute l'amplitude confortable : 5 fois lentement (4 s par aller-retour), 2 s de pause, 5 fois vite. Garder le corps entier dans l'image pour la pose. Moteur : `articulations`.

## 4. Dans le générateur

1. « Ouvrir une vidéo ». Vérifier la cadence affichée ; si elle diffère de la cadence filmée, « Corriger la cadence du ralenti… ».
2. « Détecter la pose ».
3. Choisir `reference`, cocher « Marque sombre », créer les trois références **dans l'ordre**, cliquer chacune sur la même image.
4. Choisir `point`, créer les points étudiés.
5. Cocher « Orienter les axes avec 3 références ».
6. « Mesurer avec une règle… » sur la règle, origine `mesuree`.
7. « Détecter et remplacer les segments », ou début et fin de segment à la main.
8. « Suivre ». **Contrôler à la lecture** que chaque croix reste sur sa marque ; recliquer là où elle glisse ; relancer.
9. Vérifier dans le résultat `frequence_max_recherchee_Hz` (15 à 60 images/s, 30 à partir de 120). Cocher `ballottement`, `rebond`, `cycle`, `amplitudes`, `geometrie`, puis « Analyser ».
10. « Enregistrer le projet » et « Exporter JSON + CSV ».

Option : « Lancer Sports2D » demande `pip install sports2d` dans un environnement à part ; TAPIR est décrit dans le [README](README.md). Ni l'un ni l'autre n'est nécessaire à ce test.

## 5. Critères (proposés, à ajuster après le premier essai)

Entre deux prises identiques, pour un même point (calculé par « Bilan par sujet », voir le [README](README.md)) :

| Grandeur | Écart acceptable |
|---|---|
| Fréquence propre | 0,5 Hz |
| Amortissement | 0,1 |
| Creux à crête vertical | 15 % |

Et `exploitable: true`, `part_expliquee` supérieure à 0,5. Comparer aussi la valeur principale à `avec_lissage_0_1s` : un écart de plus de 0,25 Hz signale une fréquence incertaine. Un échec est un résultat utile : noter quelle prise, quel point, et ce qu'on voyait à l'écran.

Pour comparaison seulement : Chen et al. 2025 (6 femmes, 80C, sans soutien, 140 sauts/min) donnent environ 64 mm en vertical et 14 mm en latéral pour le mamelon.

## 6. Ce qu'il faut renvoyer

- `selftest_report.json`.
- Le tableau des écarts entre prises, avec les valeurs `ballottement` (dont `avec_lissage_0_1s`) et `amplitudes`.
- Les messages d'erreur et les étapes de l'interface qui ont gêné.

**Pas de vidéo, d'image du corps ni d'export complet** dans GitHub.
