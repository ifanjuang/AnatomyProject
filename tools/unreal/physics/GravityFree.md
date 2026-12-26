# Forme sans gravité

`gravity_free.py` retrouve la forme au repos d'une poitrine synthétique à partir de sa forme debout :

1. Équilibre statique calculé directement (Newton-Raphson, tétraèdres linéaires, néo-hookéen stable, NumPy seul).
2. Point fixe : on corrige la forme au repos par l'écart à la forme observée, jusqu'à moins de 0,01 mm.
3. La raideur n'est pas donnée par une seule pose : plusieurs valeurs sont essayées et la pose allongée les départage.

```
python gravity_free.py --out <nouveau_dossier> --noise-mm 1 --seed 1
```

## Résultats (raideur vraie 10 000 Pa, 25 décembre 2026)

- Sans bruit : raideur retrouvée, forme au repos à 0,006 mm. Avec une raideur fausse de ±20 à 25 %, la pose debout est toujours reproduite (< 0,01 mm) mais la forme au repos est fausse de 0,5 à 0,7 mm et la pose allongée le révèle.
- Erreur de scan lisse de 1 mm RMS, graines 1 à 5 : 10 000 Pa choisi dans les 4 cas résolus ; forme au repos à environ 1 mm, pose allongée à 1,3 à 1,5 mm. La graine 2 échoue : le scan bruité contient déjà un élément retourné.
- Avec bruit, les raideurs voisines (8 000 et 12 500 Pa) ne diffèrent que de 0,03 à 0,25 mm sur la pose allongée : la sélection est peu tranchée.
- Contrôle indépendant : Newton VBD convergé (pas 1/480 s, 48 itérations) retombe à 0,002 mm de l'équilibre direct.

## Portée

Même maillage, même loi et mêmes ancrages pour la vérité et l'inversion : c'est le cas le plus favorable. Matériau uniforme, ν = 0,45, sans peau ni ligaments ni contact. Le maillage grossier a sa propre erreur, d'environ 2 mm (voir BlindRecovery.md).
