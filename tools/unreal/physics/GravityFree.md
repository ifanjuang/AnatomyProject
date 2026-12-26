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

## De la forme apparente à une hypothèse de fermeté

Une géométrie photographiée est en équilibre sous son poids, ses attaches, son éventuelle précontrainte et ses contacts. L’utiliser directement comme géométrie déchargée puis appliquer le poids risque de compter deux fois l’affaissement. Une configuration sans gravité peut conserver des tensions internes. Le pilote suppose un repos sans contrainte.

Trois grandeurs demandent des mesures différentes.

| Grandeur | Information nécessaire | Limite |
|---|---|---|
| Forme apparente | Profils visibles, projection, plis, courbure à une échelle donnée | La silhouette dépend aussi de la caméra et de la pose |
| Réponse gravitationnelle | Déplacement relatif au rig entre équilibres, orientation de la gravité locale et supports | Dépend simultanément du volume, de la masse, des attaches et de la loi mécanique |
| Fermeté au contact | Pente locale Δforce/Δenfoncement à profondeur, vitesse et aire spécifiées | Une pente en N/mm ne donne pas directement un module en Pa |

Même dans un modèle linéaire à un degré de liberté, la position observée vérifie `x = x0 + m g_local / k`. À une seule orientation, chaque raideur positive permet une autre origine x0. Deux orientations permettent d’estimer le rapport m/k si l’origine, le support et l’activation restent fixes. La masse totale de la personne ne donne pas la masse de cette région. Une série d’équilibres ne permet pas de mesurer l’amortissement.

### Entrées proposées pour l’atlas corps entier

- **Une vue.** Conserver contours, repères et profils en pixels avec confiance et visibilité. Afficher « fermeté non identifiée ». Le modèle générique reste une hypothèse. Comparer plusieurs formes au repos compatibles.
- **Plusieurs vues de la même pose.** Reconstruire la surface, puis calculer courbures principales, directions, distance au rig et projection locale à échelle déclarée. Une rotation de la caméra apporte de la géométrie sans changer la charge. Masquer les axes de courbure indéterminés et les zones occultées. Un pli ne prouve pas une faible raideur.
- **Plusieurs orientations du segment.** Reporter dans le même atlas les déplacements U/V/N après retrait du mouvement rigide et des correctifs articulaires. Calculer la gravité locale avec la rotation inverse du segment. Stocker séparément les profils observés, l’affaissement prédit par rapport au repos estimé, le résidu et l’ensemble des paramètres compatibles. Ne pas peindre un module à partir de la seule courbure.
- **Contrôle de la contribution morphologique.** Comparer un modèle générique et un modèle à géométrie personnalisée à paramètres mécaniques inchangés. Tester ensuite l’apport d’un a priori de raideur lié à la forme sur des personnes exclues de l’apprentissage. Sans gain reproductible au-delà du bruit, conserver uniquement la personnalisation géométrique.

### Protocole proposé pour une prise réelle

1. Reprendre la [fiche des conditions](../../motion_tracker/protocol/VALEURS.md). Mesurer un premier équilibre et sa répétition. Noter le temps depuis le changement de pose, la respiration, l’activation, la tenue et les contacts. Vérifier la stabilité des repères avant de retenir un plateau.
2. Choisir la prochaine orientation en simulant les candidats encore plausibles. Privilégier celle qui sépare le plus leurs projections visibles par rapport au bruit de répétition. Écarter les poses qui introduisent des appuis inconnus. Garder une autre orientation hors de cette sélection pour le test final.
3. Pour l’épaule et le bras, surveiller le mouvement de la scapula et la contraction lors de l’élévation. Pour le tronc, comparer les inclinaisons à phase respiratoire proche. Pour la hanche et le fessier, isoler les essais assis avec appui mesuré. Pour la jambe, séparer relâchement et charge sur le pied. Un changement de contact exige un modèle de contact.
4. Estimer une seule forme déchargée par hypothèse, commune à toutes les poses. Comparer les simulations aux surfaces visibles ou aux images reprojetées. Rejeter les inversions et les solutions non convergées. Fixer la marge à partir des répétitions et de la précision numérique avant sélection. Si tous les écarts dépassent le budget d’erreur absolu, refuser le modèle même avec un minimum unique.
5. Geler les candidats et publier toutes leurs prédictions sur la pose réservée. Si les écarts restent indiscernables, rechercher une mesure indépendante (épaisseur ou force connue). Réserver les mouvements rapides au calage dynamique ultérieur.

## Essai CPU reproductible sur trois volumes synthétiques

Depuis ce dossier, avec NumPy, choisir des répertoires de sortie neufs.

~~~sh
for shape in arm shoulder chest; do
  OPENBLAS_NUM_THREADS=1 python gravity_free.py --shape "$shape" --out "essai-$shape" \
    --young 11000 --candidates-pa 8000 10000 12500 15000 --noise-mm 1 --seed 1 --margin-mm 0.25
done
python -m unittest test_gravity_free
~~~

La gravité vaut 9,81 m/s² suivant −Y pour retrouver le repos, −Z pour comparer les candidats, puis +X pour tester les prédictions. Les ancrages restent fixes. Les noms historiques standing et supine désignent ces deux premiers chargements locaux. La vérité synthétique de 11 kPa est volontairement absente de la grille. Sans grille explicite, le mode historique centre les essais sur la vérité connue. Sans marge, il n’y a pas de troisième chargement.

| Volume | Candidats compatibles sur −Z (kPa) | RMSE de surface sur +X en mm, même ordre |
|---|---|---|
| Bras | 8 / 10 / 12,5 / 15 | 1,512 / 1,351 / 1,367 / 1,448 |
| Épaule | 10 / 12,5 | 1,627 / 1,744 |
| Dôme thoracique | 10 / 12,5 / 15 | 1,517 / 1,448 / 1,608 |

Dans `report.json`, `chosen_young_pa` conserve le minimum numérique sur −Z pour compatibilité. Lire `holdout.compatible_pa` pour tous les candidats à moins de 0,25 mm du meilleur score, borne incluse. Cette marge illustrative n’est pas un intervalle de confiance. `selection` indique zéro, un ou plusieurs candidats numériques. La troisième orientation n'intervient pas dans le classement. Les essais sans bruit avec 10 kPa présents dans la grille historique ont retenu 10 kPa seuls sur les trois volumes à cette même marge.

**Limite majeure.** Le pilote connaît la position de tous les nœuds, y compris internes, pour l’inversion. Il évalue les autres orientations sur la surface externe. Le bruit spatial est normalisé avant immobilisation des ancrages. Une seule graine, un même solveur et des formes idéalisées ne suffisent pas à valider une estimation humaine. La prochaine étape est l’inversion à partir des seules observations visibles, avec répétitions et maillage de référence distinct.
