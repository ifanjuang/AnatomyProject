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

Une méthode générative ne peut jamais être `qualified` comme base : elle n'entre que par la couche de détail atténuée. Seuls Lanczos et bicubique sont `qualified`, comme références d'agrandissement mesurées ; tout le reste est expérimental, non vérifié ou écarté. Les statuts résument des preuves locales limitées (une photo à vérité connue, une sans vérité, pas de LPIPS) et ne valent pas disponibilité d'exécution. Les écarts `honestface`, `refstar` et `avatartex_freeuv` viennent d'une recherche web de décembre 2026 non revérifiée.

## Notes de plan (à vérifier, non bloquantes)
- sortie `metahuman` avec UV `mhr` : compatibilité avec le gabarit UV MetaHuman non vérifiée ici ;
- UV `metahuman` sans sortie `metahuman` : aucun consommateur déclaré ;
- facteur 2 : seul le facteur 4 a été mesuré.

Usage : `python run_manifest.py run-manifest.example.json`. Étapes suivantes (non faites) : brancher le plan sur les runners existants, sans activer 9F.
