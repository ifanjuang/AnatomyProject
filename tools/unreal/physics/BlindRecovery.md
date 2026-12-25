# Épreuve à l'aveugle : retrouver raideur et amortissement

`blind_recovery.py` simule une « vérité » (paramètres tirés au hasard, maillage fin, pas plus petit, bruit de 1 mm par axe sur 25 marqueurs), ajuste un maillage plus grossier sur un mouvement, puis juge sur un autre. Newton 1.8.0 / Warp 1.20.0, CPU, environnement isolé.

```
python blind_recovery.py --out <nouveau_dossier> --seed 7 --noise-mm 1.0
```

## Convergence du solveur (poitrine)

Écart RMS des marqueurs à un réglage fin (16×16×7, 32 pas par image, 24 itérations), sans bruit :

| Réglage | Calibration | Réservé |
|---|---|---|
| 8 pas, 8 itérations, maillage d'ajustement (ancien) | 2,9 mm | 6,6 mm |
| 8 pas, 48 itérations, maillage d'ajustement (retenu) | 2,0 mm | 2,0 mm |
| Maillage fin, 48 itérations au lieu de 24 | 1,3 mm | 1,5 mm |

Au réglage retenu, pas et itérations ne pèsent plus que 0,05 mm face à 32 pas × 24 itérations ; les quelque 2 mm restants viennent du maillage. Le réglage fin lui-même n'est convergé qu'à environ 1,5 mm. Les chiffres publiés d'abord (8 itérations) sont retirés.

## Résultats au réglage retenu (25 décembre 2026)

| Forme, graine | Raideur / vraie | Amortissement / vrai | Erreur réservée | Vrais paramètres | Skinning seul |
|---|---|---|---|---|---|
| Bras, 7 | 0,81 | 1,06 | 1,73 mm | 1,82 mm | 2,57 mm |
| Épaule, 7 | 0,80 | 0,60 | 1,70 mm | 1,80 mm | 2,92 mm |
| Épaule, 8 | 0,76 | 0,94 | 1,80 mm | 2,06 mm | 5,45 mm |
| Épaule, 9 | 0,78 | 0,98 | 1,74 mm | 1,88 mm | 3,67 mm |
| Poitrine, 7 | 0,86 | 0,58 | 3,16 mm | 2,10 mm | 4,42 mm |
| Poitrine, 8 | 0,97 | 0,35 | 1,82 mm | 1,81 mm | 2,06 mm |
| Poitrine, 9 | 0,80 | 0,38 | 3,42 mm | 2,03 mm | 3,56 mm |

Le bruit seul donne environ 1,73 mm. Le maillage d'ajustement, plus raide, est compensé par une raideur sous-estimée (3 à 24 %). Sur la poitrine, l'amortissement retrouvé est faux d'un facteur 2 à 3 et la prédiction reste au-dessus de ce que donnent les vrais paramètres dans deux cas sur trois.

## Portée

- Une à trois graines par forme : pas de statistique.
- Convergence vérifiée sur la poitrine seulement.
- Forme au repos, Poisson, densité et ancrages supposés connus.
- Géométries simplifiées, sans os réel, contact ni couches ; aucune valeur humaine.
- Vérité et modèle partagent le même solveur : l'écart avec la réalité serait plus grand.
- Le maillage d'ajustement de la poitrine est trop grossier ; un maillage intermédiaire reste à essayer.
