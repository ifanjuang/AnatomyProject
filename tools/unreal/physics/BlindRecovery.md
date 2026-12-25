# Épreuve à l'aveugle : retrouver raideur et amortissement

`blind_recovery.py` simule une « vérité » (paramètres tirés au hasard, maillage fin, pas plus petit, bruit de 1 mm par axe sur 25 marqueurs), ajuste un maillage plus grossier sur un mouvement, puis juge sur un autre. Newton 1.8.0 / Warp 1.20.0, CPU, environnement isolé.

```
python blind_recovery.py --out <nouveau_dossier> --seed 7 --noise-mm 1.0
```

## Résultats, graine 7 (25 décembre 2026) — NON VALIDES

**Ces chiffres sont retirés.** Ils ont été obtenus avec 8 itérations (ajustement) et 16 pas × 12 itérations (vérité), réglages non convergés : sur la poitrine, l'écart à une solution fine atteint 5 à 6 mm sur le mouvement réservé. Une nouvelle série est en cours.

| Forme | Raideur retrouvée / vraie | Amortissement retrouvé / vrai | Erreur réservée | Vrais paramètres | Skinning seul |
|---|---|---|---|---|---|
| Bras | 1,05 | 1,20 | 1,80 mm | 1,87 mm | 2,51 mm |
| Épaule | 0,83 | 0,66 | 1,71 mm | 1,74 mm | 3,01 mm |
| Poitrine | 0,67 | 0,51 | 2,91 mm | 2,50 mm | 5,70 mm |

Le bruit seul donne environ 1,73 mm : bras et épaule sont au niveau du bruit.

## Portée

- Une seule graine : aucune statistique.
- Forme au repos, Poisson, densité et ancrages supposés connus.
- Géométries simplifiées, sans os réel, contact ni couches ; aucune valeur humaine.
- Vérité et modèle partagent le même solveur : l'écart avec la réalité serait plus grand.
- L'erreur de maillage n'est pas encore mesurée séparément ; elle est la cause probable du biais sur la poitrine.
