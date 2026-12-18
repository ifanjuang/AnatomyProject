# 9F — Worker tête FLAME (expérimental)

Statut : contrat seulement. Aucun moteur ML n'est importé dans ce dépôt ; le worker
tourne dans des environnements locaux séparés, déclarés dans une configuration non
suivie. Les flags `metric_validated`, `independent_view_validated`,
`geometry_published` et `F_ready` restent à `false` ; le contrat refuse toute valeur
différente.

## But

À partir de quelques photos d'une même personne, produire une tête FLAME au repos
(5023 sommets, 9976 faces) avec ses cartes UV : albedo, normales, spéculaire,
rugosité, SSS et provenance des texels. Cette tête sert de pont vers SMPL-X pour le
corps, puis vers le gabarit MetaHuman (9G), et de remplissage pour les splats.

## Chaîne (worker externe)

1. **Forme** — Pixel3DMM (normales et UV par pixel) ajusté sur FLAME, au repos.
2. **Relief** — Face Anything sur la photo principale ; option `relief_median` :
   médiane des vecteurs de relief sur trois photos au plus.
3. **Texture** — bake UV des photos (incidence, provenance), remplissage FreeUV des
   zones non vues.
4. **Peau détaillée** — plis réels tirés des normales Pixel3DMM (haute fréquence
   seulement, fusion pondérée par l'incidence), éclairage retiré par harmoniques
   sphériques, carte spéculaire tirée des reflets observés, carte SSS par région.
   En mode `skin_color: base`, la teinte d'ensemble reste celle de l'albedo
   harmonisé et seule la variation fine des photos est ajoutée.
5. **Visionneuse** — export WebGL local (unlit par défaut côté UE, rendu peau
   optionnel dans la visionneuse).

La géométrie n'est pas modifiée par l'étape 4 : les plis sont dans la carte de
normales. Les reporter dans le maillage demanderait subdivision et déplacement,
étape non commencée.

## Contrat

Module : `tools/sapiens_physics_baker/sphysics/workers/head_contract.py`.
Exemple de job : `tools/sapiens_physics_baker/head.example.json`.

- Job `sphysics.head.job.v1` : photos en chemins relatifs au dossier du job, focale
  par photo (`manual`, `exif` en pixels de la photo d'origine, ou `estimated`),
  index de la photo principale, options.
- Manifeste `sphysics.head.manifest.v1` : maillage FLAME au repos, cartes requises,
  fractions de texels observés / inférés / générés, une caméra par photo utilisée.

Options et valeurs par défaut :

| Option | Défaut | Notes |
|---|---|---|
| `shape_engine` | `pixel3dmm` | seul moteur retenu |
| `relief` | `1.0` | 0 à 2 |
| `relief_median` | `false` | demande 3 photos ; défaut à revoir après la campagne |
| `uv_fill` | `freeuv` | ou `none` |
| `skin_detail` | `true` | stable sur les 4 sujets de test |
| `skin_color` | `base` | `photos` dépend trop de la balance des blancs |
| `viewer` | `true` | |
| `turntable_video` | `false` | |
| `render_size` | `540` | |

## Relief (module `head_relief.py`)

`tools/sapiens_physics_baker/sphysics/workers/head_relief.py`, numpy et scipy seulement :

- `ray_relief` : déplace les sommets **le long de leurs rayons caméra**, donc la projection
  sur la photo ne change pas. Les sommets mesurés suivent l'écart de profondeur, les
  autres sont lissés par le laplacien du maillage (1.5), chaque œil (globe et anneau de
  paupière) bouge d'un bloc, déplacement borné à 25 mm.
- `median_relief` : médiane par sommet des vecteurs de relief de plusieurs photos ; sur
  une zone, une photo à plus de max(0.8 mm, 2 × l'écart médian) de la médiane y est
  écartée, et l'effet du rejet est lissé pour ne pas créer de marche au bord de la zone.
  Le rejet demande au moins trois photos.

Les indices de régions (yeux, front, nez, lèvres) sont fournis par l'appelant : aucune
ressource FLAME n'est incluse. Contrôle de parité hors dépôt : sur une tête réelle,
`ray_relief` redonne le résultat de l'implémentation d'atelier à 0.000 mm près
(déplacement maximal 6.8 mm). `median_relief` reprend la même règle ; sa parité n'a pas
été mesurée sur données réelles.

## Splats de tête

Peau sur le maillage recalé, juge de profondeur, corrections des rideaux et valeurs
mesurées : [9F_HEAD_SPLATS.md](9F_HEAD_SPLATS.md).

## Suite prévue (PR courtes)

1. Contrat et options.
2. Relief et médiane (module numpy, cette PR) ; l'appel des réseaux reste dans le worker externe.
3. Peau détaillée.
4. Juge de profil et tests sur fixtures synthétiques.
5. Visionneuse WebGL.
6. Résultats chiffrés anonymisés et limites.

Ressources FLAME, Pixel3DMM, Face Anything et FreeUV : non redistribuées, à obtenir
séparément selon leurs conditions.
