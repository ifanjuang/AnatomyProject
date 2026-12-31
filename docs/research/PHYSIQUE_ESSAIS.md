# Physique des tissus : essais, méthodes, résultats et réflexions

Contrôles réalisés le 31/12/2026 par Claude, sur processeur seul (conteneur Linux, 4 cœurs, sans GPU). Complète [PHYSIQUE_AVIS.md](PHYSIQUE_AVIS.md). Aucun flag de qualification ne change. Aucune donnée personnelle ni sortie d'essai n'est ajoutée au dépôt.

## 1. Versions examinées

| Objet | Version | Environnement |
|---|---|---|
| Essais physiques de Codex | commits jusqu'à `2c612ab`, puis `fa364aa` (volume Anny) | NumPy, SciPy ; Anny 0.6.2 et PyTorch CPU pour les corps |
| [evolved-bra](https://github.com/Yu-muimi/evolved-bra) (MIT) | `6668001` | Python, Warp 1.19.0 sur CPU, NumPy 2.2.6, SciPy 1.15.3 |
| [tayunamics](https://github.com/Yu-muimi/tayunamics) (MIT) | `fa4dd4a` | Python, NumPy |

Les deux dépôts externes restent hors de ce dépôt.

## 2. Essais de Codex : reproductions

- 34 tests passent sur les modules physiques ajoutés jusqu'à `2c612ab` et sur les tours en hauteur ; 2 tests sur `test_anny_closed.py`.
- Contact symétrique : forces et J reproduits. Dynamique : 40,57 / 12,83 / 10,07 N (bras, fessier, poitrine) et inversion du fessier à 16 kHz reproduits.
- Pas de temps : 32 et 64 kHz donnent les mêmes forces (écart d'amplitude ≤ 0,01 mm).
- Amortissement : sur la poitrine, rebond de 0,27 mm à 18 s⁻¹ et 0,44 mm sans amortissement.

### 2.1 Fréquence propre des proxies `paired_press`

Méthode : élasticité linéaire P1, masse concentrée, mêmes attaches, modules et densités ; plus petite valeur propre de (K, M) par `scipy.sparse.linalg.eigsh(..., sigma=0)`.

| Proxy | f1 base | maillage fin | Poisson 0,49 | E / 5 |
|---|---|---|---|---|
| Poitrine, 519 g | 15,8 Hz | 15,6 | 16,1 | 7,1 |
| Fessier, 1299 g | 12,7 Hz | 12,5 | 12,9 | 5,7 |
| Bras, 1100 g | 16,2 Hz | 14,3 | 20,8 | 7,2 |

### 2.2 Volume fermé Anny (`ANNY_VOLUME_FERME.md`)

Corps regénérés avec `anny_corps.py` : `{"anny_genre":0,"anny_age":30}` et `{"anny_genre":1,"anny_age":30,"anny_poitrine":1}`, `--stature-cm 175`.

Reproduits à l'identique : f1 = 1,99 / 4,97 / 13,45 Hz selon la profondeur du support ; 4,97 / 4,63 / 4,49 Hz au raffinement ; reconstruction 6,08 → 0,021 mm ; réactions 0,385 / 1,606 / 4,594 N.

Effet du bord du patch, libre dans le modèle. Le « bord tenu » fixe aussi les nœuds du contour à toutes les profondeurs :

| Fraction de contraction | Bord libre : f1, flèche | Bord tenu : f1, flèche |
|---|---|---|
| 0,25 | 1,99 Hz, 75,5 mm | 8,32 Hz, 5,6 mm |
| 0,50 | 4,97 Hz, 11,4 mm | 9,24 Hz, 4,6 mm |
| 0,75 | 13,45 Hz, 1,8 mm | 14,97 Hz, 1,7 mm |

Deux contrôles ne peuvent pas échouer, à corriger :
- `linear_reload_error_m` : `recovered = -sag`, puis comparaison de `recovered + solve(k, load)` avec zéro. Toujours nul.
- Cas `translation` de `motion()` : état initial nul et accélération nulle, la sortie reste nulle par construction. Le cas `free_fall` est un lâcher depuis la flèche, pas un essai indépendant avec attaches mobiles.

## 3. evolved-bra

- `test_fem.py` : 10 / 10 (dont fréquence propre d'une poutre à 4,2 %, rotation rigide sans force).
- `test_evolve.py` : 10 / 10.
- Coût mesuré : 41 250 nœuds, environ 41 ms par pas de 40 µs sur processeur. Un lâcher avec forme sans gravité prend 58 minutes. La recherche et les courses complètes n'ont pas été lancées.

| Poitrine nue | Obtenu | Référence du dépôt |
|---|---|---|
| Affaissement au bout sous le poids | 33,0 mm | 32 mm, cible de réglage |
| Amortissement réduit au lâcher | 0,205 | 0,20 à 0,27, cible de réglage |
| Fréquence au lâcher | 5,4 Hz | 5 Hz (Zhou et al., une personne) |

Forme sans gravité (`run.zero_g`) : écart maximal sur la peau 33,2 → 7,7 → 1,4 → 0,9 → 0,8 mm. L'affaissement et l'amortissement étant des cibles de réglage, ceci confirme la reproduction, pas la prédiction.

Script, avec le chemin du clone en argument :

```python
import sys, json
sys.path.insert(0, sys.argv[1]); sys.dont_write_bytecode = True
import model as M, run
b = M.Body()
X = run.reference(b, log=print)              # forme sans gravité (écrit dans cache/)
print((b.stand[b.tip] - X[b.tip]) * 1000)    # affaissement, mm
print(json.dumps(run.free_drop(b, X, X)))    # zeta, fréquence
```

## 4. tayunamics

Modèle d'équations ajustées sur éléments finis : thorax en entrée, 2 255 points de surface en sortie, 200 à 1 200 mL, sans soutien-gorge, courant ou de sport.

Méthode : `Tayunamics(mL, "none")`, bout = point d'indice radial minimal côté gauche, 120 images/s.
- Invariance : thorax à 0,8 m/s constant → 0,000 mm.
- Lâcher : descente de 5 cm en 0,2 s puis arrêt ; fréquence et décrément sur les premiers pics.
- Mouvements : `web/data/motions.json`, 8 cycles, amplitude sur le dernier.

| Volume | Lâcher : fréquence, ζ | Course : latérale / verticale / avant-arrière | Saut |
|---|---|---|---|
| 200 mL | non mesurable | non calculé | non calculé |
| 500 ou 515 mL | 7,1 Hz, 0,28 | 37 / 59 / 27 mm | 15 / 49 / 8 mm |
| 728 mL | non calculé | 52 / 80 / 34 mm | 21 / 64 / 11 mm |
| 850 mL | 5,0 Hz, 0,36 | 57 / 88 / 38 mm | 24 / 67 / 11 mm |
| 1 200 mL | 3,2 Hz, 0,40 | non calculé | non calculé |

Mesures citées par evolved-bra, course sans soutien-gorge, 24 personnes : 77 / 85 / 60 mm. Temps : 0,26 ms par image en Python.

Les ζ reposent sur peu de pics de faible amplitude : ordre de grandeur seulement. Le modèle est ajusté sur un FEM lui-même réglé sur des mesures : ce n'est pas une validation indépendante.

## 5. Recherche bibliographique

Aucune méthode trouvée ne fait tout (corps humain, vidéo simple, raideur et amortissement), dans les limites de cette recherche.

| Source | Intérêt | Lu |
|---|---|---|
| [Zhou et al.](https://openaccess-api.cms-conferences.org/articles/download/978-1-4951-2094-7_17) | lâcher : 5 Hz, ζ 0,20, une personne | texte |
| [Forme sans gravité et matériaux](https://arxiv.org/abs/2609.18109) | identification conjointe depuis plusieurs configurations | résumé de recherche |
| [SOMA](https://arxiv.org/abs/2606.09246) | muscles depuis vidéos multi-vues | début de l'article |
| [Vid2Sim](https://arxiv.org/abs/2506.06440) | propriétés depuis vidéo, objets | début de l'article |
| [HeSIV](https://arxiv.org/pdf/2612.06279) | matériaux hétérogènes, multi-vues | résumé de recherche |
| [FreeForm](https://arxiv.org/abs/2605.29318) | simulation réduite sans maillage | début de l'article |

Non essayées : GPU ou vidéos multi-vues nécessaires.

## 6. Réflexions

1. **Correction de mon avis précédent.** J'avais déduit des 16 Hz une rigidité 10 à 16 fois trop forte. Ce facteur n'est pas établi : la géométrie et les attaches suffisent à déplacer f1 de 2 à 13 Hz (§ 2.2). La fréquence seule ne permet pas de caler la raideur.
2. **Les attaches d'abord.** Une paroi thoracique et un contour d'attache réalistes précèdent tout calage de matériau.
3. **Deux références plutôt qu'un nouveau modèle.** `tayunamics` comme témoin rapide, `evolved-bra` comme référence volumique. Un développement maison doit faire mieux qu'eux sur des mesures non utilisées pour le réglage.
4. **Contrôles capables d'échouer.** Chaque invariant doit passer par le solveur réel, avec attaches mobiles, et avoir un cas qui le met en échec.
5. **Prise de vue.** Deux poses immobiles (debout, penché à 90°) pour la raideur, puis cinq sauts et un arrêt net à 120 images/s pour l'amortissement ; une cadence réservée à la validation.
6. **Autres régions.** Rien ici ne renseigne le fessier, le bras ou le ventre.

## 7. Étapes suivantes

- Sur PC avec GPU : `compare_markers.py` puis `export.py` d'evolved-bra.
- Vérifier que `motion_tracker` fournit translations **et** rotations du thorax pour alimenter `tayunamics`.
- Corriger les deux contrôles du § 2.2 et ajouter l'essai « bord tenu ».
- Vérifier les intersections globales du volume Anny.
