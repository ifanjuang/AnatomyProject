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

Une méthode générative ne peut jamais être `qualified` comme base : elle n'entre que par la couche de détail atténuée. Seuls Lanczos et bicubique sont `qualified`, comme références d'agrandissement mesurées ; tout le reste est expérimental, non vérifié ou écarté. Les statuts résument des preuves locales limitées (une photo à vérité connue, une sans vérité, pas de LPIPS) et ne valent pas disponibilité d'exécution. Les licences ne servent pas de critère de tri (essais expérimentaux) ; la règle du dépôt reste de ne copier aucun poids ni asset externe. `honestface` est écarté faute de code lors de la lecture ; `refstar`, `freeuv` (complétion d'UV de visage, code public vérifié le 15 décembre 2026) et `avatartex` restent non vérifiés (dépendances incompatibles avec le runtime figé, workers séparés). Seules les méthodes de rôle `baseline` ou `base_regression` peuvent servir d'agrandissement ; ces trois lignes viennent d'une recherche web de décembre 2026 non revérifiée.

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
