# Manifeste de run et registre de statuts (9F)

Un manifeste (`run-manifest.example.json`) décrit les choix d'un run ; `run_manifest.py` le valide et produit un **plan**. Rien n'est exécuté : aucun modèle n'est importé, aucune inférence n'est lancée, `executes_inference` vaut toujours `false`.

## Choix
- `outputs` : sous-ensemble de `gs`, `mesh`, `metahuman`.
- `uv` : `mhr` ou `metahuman`.
- `zoom` : oui/non, avec des régions carrées (`x0`, `y0`, `size` entiers, `size >= 64`).
- `extra_photos` : oui/non, photos référencées **uniquement par SHA-256** (jamais de chemin ni de nom de photo).
- `enlargement` : méthode de base, facteur 2 ou 4, couche de détail optionnelle (force dans `(0, 0.75]`, 0,25 proposé), toujours marquée `derived_sr`.
- `allow_experimental` : faux par défaut.
- `flags` : `metric_validated`, `independent_view_validated`, `geometry_published`, `F_ready` ne peuvent pas être vrais dans un manifeste.

## Statuts (`method-status.json`)
| statut | décision du plan |
|---|---|
| `qualified` | `run` |
| `experimental`, `unverified` | `test` si `allow_experimental`, sinon `skipped_needs_opt_in` |
| `rejected` | `set_aside`, avec la raison documentée |

L'agrandissement est au choix de l'utilisateur ; sans choix, le défaut du registre est Kandinsky créativité 4 (décision du 15 décembre 2026). Les méthodes génératives (rôle `generative_sr`) ne peuvent jamais être `qualified` : elles restent expérimentales, demandent `allow_experimental`, produisent une couche `derived_sr` et le plan ajoute un avertissement qu'elles inventent du détail. Elles ne peuvent pas servir de base au mélange atténué (réservé aux méthodes de régression et à Lanczos). Seuls Lanczos et bicubique sont `qualified`, comme références d'agrandissement mesurées ; tout le reste est expérimental, non vérifié ou écarté. Mesures de la suite locale de 26 cas : Lanczos gagne en PSNR sur tous, les modèles DAT gagnent en LPIPS ; Kandinsky 4 et 8 dégradent les deux métriques (voir la note de recherche). Les statuts résument des preuves locales limitées (une photo à vérité connue, une sans vérité, pas de LPIPS) et ne valent pas disponibilité d'exécution. Les licences ne servent pas de critère de tri (essais expérimentaux) ; la règle du dépôt reste de ne copier aucun poids ni asset externe. `honestface` est écarté faute de code lors de la lecture ; `refstar`, `freeuv` (complétion d'UV de visage, code public vérifié le 15 décembre 2026) et `avatartex` restent non vérifiés (dépendances incompatibles avec le runtime figé, workers séparés). Seules les méthodes de rôle `baseline`, `base_regression` ou `generative_sr` peuvent servir d'agrandissement ; ces trois lignes viennent d'une recherche web de décembre 2026 non revérifiée.

## Notes de plan (à vérifier, non bloquantes)
- sortie `metahuman` avec UV `mhr` : compatibilité avec le gabarit UV MetaHuman non vérifiée ici ;
- UV `metahuman` sans sortie `metahuman` : aucun consommateur déclaré ;
- facteur 2 : seul le facteur 4 a été mesuré.

Usage : `python run_manifest.py run-manifest.example.json`. Étapes suivantes (non faites) : brancher le plan sur les runners existants, sans activer 9F.

## Composition du détail dérivé (`region_crops.py --compose`)
Les modèles d'agrandissement tournent dans leurs workers séparés ; le dépôt ne fait que composer leurs sorties PNG : `base + force × passe-haut(détail)` (gaussienne σ = 3 px de sortie). `compose_detail` refuse les paires de méthodes absentes du registre, les méthodes écartées, une force hors `(0, 0.75]` et toute sortie dans le dépôt ou dans le dossier de la base. Le rapport (`kind: derived_sr`) ne contient que les SHA-256 des deux entrées, les noms de méthodes, la force et σ, jamais de chemin. Vérifié : sur les 6 crops de visage à vérité connue, la fonction reproduit à l'identique l'essai local (force 0,25 : 31,78 dB / 0,705). Ce n'est pas une observation : le détail génératif peut redessiner un trait réel.

```powershell
python region_crops.py --compose BASE.png DETAIL.png 4xNomos8kHAT-L-otf kandinsky_imagesr_2_creativity0 --out SORTIE_HORS_DEPOT --strength 0.25
```

## Exécuteur du plan (`run_plan.py`)
Exécute un manifeste : recadrages natifs tracés (`observed_native`), couche d'agrandissement, mélange de détail optionnel. Tout est dérivé (`derived_interpolated` pour l'interpolation, `derived_sr` pour les modèles) ; la photo source est seulement lue.
- **Essai à blanc par défaut** : sans `--execute`, il décrit les étapes et n'écrit rien.
- **GPU jamais implicite** : les méthodes qui demandent un worker (DAT/HAT, Kandinsky) exigent `--allow-gpu` en plus de `--execute` ; sans cela l'exécuteur s'arrête avant d'écrire quoi que ce soit.
- **Workers séparés** : le dépôt ne contient que deux scripts génériques (`workers/dat_worker.py`, `workers/kandinsky_worker.py`) lancés en sous-processus dans leurs propres environnements, hors ligne, avec TEMP sur le dossier de sortie. Les chemins des interpréteurs et des modèles vivent dans un fichier local hors dépôt (modèle : `workers.example.json`). Aucun poids dans le dépôt.
- **Sortie** : un dossier daté neuf par exécution, hors dépôt et hors dossier de la photo ; `run_report.json` avec le plan, le SHA-256 de la source, les transformations directe et inverse de chaque recadrage, l'aller-retour (PSNR, SSIM) de chaque couche, jamais de chemin ni de nom de photo. Les méthodes écartées ou sans opt-in ne sont pas lancées et le rapport le dit.
- **Vérifié** : 11 tests CPU, dont le chemin complet avec de faux workers (aucun modèle chargé) ; un essai réel en CPU (Lanczos x2, deux régions d'une photo réelle). **Essai GPU réel (15 décembre 2026)** : deux exécutions de bout en bout sur une région de 512 px, ×4, avec les vrais workers (RTX 4090, hors ligne) : Kandinsky créativité 4 (défaut, 15 s, aller-retour 31,3 dB) et FFHQDAT avec détail Kandinsky 0 à force 0,25 (25 s, aller-retour 35,5 dB pour FFHQDAT, 35,9 dB après mélange). Sorties 2048 px, rapports sans chemin. À l'œil, Kandinsky 4 est le plus photoréaliste mais invente cils et taches de rousseur plus marqués que la source ; FFHQDAT reste lisse et fidèle. **Non vérifié** : une seule région d'une seule photo ; l'aller-retour reste nécessaire mais pas suffisant.

```powershell
python run_plan.py MANIFEST.json --execute --source PHOTO --out DOSSIER_HORS_DEPOT [--workers workers.json --allow-gpu]
```

## Atlas UV0 partiel par couche (`regional_uv_bake.py`, CPU)
Prend un dossier de sortie de `run_plan.py` et cuit chaque couche (recadrage natif, agrandissement, mélange) dans **son propre** atlas partiel, avec `observed_uv_bake.bake` : mêmes tests de caméra, profondeur, occlusion et admission des faces que pour la photo entière. Le cadre de chaque couche est l'inverse de sa transformation de recadrage enregistrée (`layer_to_native`, ajouté à `bake`, sans effet quand il est absent).
- Seul l'atlas du recadrage natif est `observed_native`. Les autres restent dérivés et ne sont que **comparés** à lui (texels communs, écart moyen, PSNR) ; aucune fusion, aucun remplissage, aucun padding, aucune complétion. Les texels sans support restent inconnus.
- Sortie dans un dossier neuf hors dépôt et hors dossier du run ; rapport sans chemin ; quatre drapeaux faux.
- **Vérifié (tests synthétiques, CPU)** : le recadrage natif cuit exactement les texels correspondants de la photo entière ; des décalages non alignés (17,9 ×2 ; 5,3 ×4 ; 20,12 ×3) donnent les mêmes texels supportés et un accord > 38 dB ; une fausse transformation est détectée. **Non vérifié** : aucun maillage réel aligné sur une photo réelle n'a été cuit ici ; l'ancrage anatomique reste non qualifié.
