# Physique des tissus : avis et méthode proposée

Suite expérimentale CPU, réalisée avant le complément evolved-bra : [volume fermé Anny et limites](ANNY_VOLUME_FERME.md).

Note de relecture du 31/12/2026, écrite par Claude à la demande de l'utilisateur, à partir des commits jusqu'à `90edf55`. Elle ne modifie aucun code. Les seuils et l'ordre proposés sont des recommandations, pas des décisions.

## Ce qui est établi

- Les 34 tests CPU des modules physiques ajoutés jusqu'à `2c612ab` et des tours en hauteur passent. `90edf55` n'a pas été relancé.
- Les forces et les J du [contact symétrique](FEM_UE5.md#contact-symétrique-multicouche-et-frises) et les forces dynamiques (40,57 / 12,83 / 10,07 N) sont reproduits, comme l'inversion du fessier à 16 kHz.
- À 64 kHz, forces et amplitudes sont les mêmes qu'à 32 kHz (écart ≤ 0,01 mm) : le pas de temps n'est pas la limite.

## Le point principal : les volumes vibrent trop vite

Première fréquence propre, calculée en élasticité linéaire (P1, masse concentrée, mêmes attaches, modules et densités que `paired_press.proxy`) :

| Proxy | Dimensions, masse | f1 base | maillage fin | Poisson 0,49 | E / 5 |
|---|---|---|---|---|---|
| Poitrine | 130 × 130 × 60 mm, 519 g | 15,8 Hz | 15,6 | 16,1 | 7,1 |
| Fessier | 188 × 179 × 75 mm, 1299 g | 12,7 Hz | 12,5 | 12,9 | 5,7 |
| Bras | 200 × 90 × 90 mm, 1100 g | 16,2 Hz | 14,3 | 20,8 | 7,2 |

Ordres de grandeur publiés pour la poitrine nue, sur très peu de sujets :

| Source | Fréquence | Amortissement réduit ζ |
|---|---|---|
| [Zhou et al., chute libre, une personne](https://openaccess-api.cms-conferences.org/articles/download/978-1-4951-2094-7_17) (texte lu) | 5 Hz | 0,20 |
| [Chen et al. 2013, éléments finis et mesures, 80B](https://www.tandfonline.com/doi/abs/10.1080/00140139.2013.777798) (résumé de recherche seulement) | amplification maximale vers 4 Hz | 0,215 |
| [Modèle masse-ressort par morceaux, 2017, 32C](https://www.sciencedirect.com/science/article/abs/pii/S0021929017306826) (résumé de recherche seulement) | non relevée | 0,475 ± 0,062 |

La fréquence varie comme la racine de la raideur. Passer de 16 à 4 ou 5 Hz demande une **rigidité effective 10 à 16 fois plus faible** (ou une géométrie et des attaches différentes). Avec un oscillateur simple, la flèche sous gravité g/ω² passe alors d'environ 1 mm à 10-16 mm. Cela explique en partie les rebonds de 0,1 à 0,4 mm. Aucune valeur de référence n'a été vérifiée pour le fessier ni le bras.

Ce contrôle prend quelques secondes et devrait précéder toute nouvelle démonstration.

## Autres remarques

1. **Amortissement.** `-damping*v` dans `paired_motion.py` freine la vitesse absolue : un corps qui se déplace d'un bloc est freiné comme dans un fluide. 18 s⁻¹ vaut ζ ≈ 0,09 à 16 Hz. Sur la poitrine, le supprimer fait passer le rebond de 0,27 à 0,44 mm. Amortir le taux de déformation (`k_damp` existe dans `newton_case_runner.py`) ou la vitesse relative aux attaches.
2. **Gravité.** Le maillage d'un corps debout est déjà déformé par la gravité. Avec des modules réalistes, appliquer la gravité dessus double l'affaissement. Retrouver d'abord la forme sans contrainte (`gravity_free.unload`).
3. **Couches par décalage de normales.** Les refus sur poitrine augmentée viennent de la construction, et `90edf55` montre que changer les normales ne suffit pas. Une poitrine n'est pas une coque d'épaisseur constante : définir un volume fermé entre la peau et une paroi thoracique, le tétraédriser, puis attribuer les matériaux par distance à ces deux surfaces.
4. **Indentation de 0,1 mm.** Elle vérifie le code, pas le comportement. Aller à des déplacements de l'ordre du centimètre.
5. **Maillage.** Forces et J changent encore au raffinement (bras : 40,3 puis 43,8 N). Trois niveaux, et contrôle du verrouillage à Poisson élevé.

## Comment je ferais

Une seule région, la poitrine, et une seule chaîne jusqu'au bout avant d'en ajouter une autre.

1. **Contrôle de fréquence** sur le proxy. Il doit tomber dans la plage attendue avec des modules déclarés.
2. **Forme sans gravité**, puis retour vérifié à la forme observée sous gravité.
3. **Attaches mobiles** pilotées par une trajectoire du thorax. Deux invariants : translation à vitesse constante → aucune déformation ; chute libre → la flèche disparaît progressivement.
4. **Amortissement interne** à la place de l'amortissement de masse, avec un témoin à zéro pour mesurer celui du solveur.
5. **Deux paramètres identifiés seulement** : un facteur de raideur (par la fréquence) et l'amortissement (par la décroissance libre). Les rapports entre couches restent fixés : ils ne sont pas identifiables depuis la surface.
6. **Témoin simple** : un masse-ressort-amortisseur à un degré de liberté. Si le FEM ne fait pas mieux que lui sur un mouvement réservé, garder le simple.
7. **Mesure.** Caméra fixe, au moins 120 images/s, échelle connue, repères sur le thorax (fixes) et sur la poitrine (mobiles). Cinq sauts puis arrêt net de 2 s, trois répétitions, une cadence différente réservée à la validation. Le signal attendu (de l'ordre du centimètre) dépasse le bruit de 1,73 mm. Données hors dépôt, avec accord des personnes.
8. **Seuils fixés avant l'essai**, sur le mouvement réservé. Proposition : fréquence ±10 %, ζ ±25 %, amplitude ±20 %, phase ±20° ; moins de 5 % d'écart entre les deux maillages les plus fins.
9. **Unreal ensuite.** Rejouer le même cas en Chaos Flesh avec les mêmes repères. Pour le temps réel sur le mesh, prévoir un modèle réduit (modes ou os ressorts) ajusté sur le FEM.

Les étapes 1 à 4 se font sur CPU sans aucune donnée réelle. Les étapes 5 à 8 dépendent de la prise de vue.

## Complément : [evolved-bra](https://github.com/Yu-muimi/evolved-bra)

Lu le 31/12/2026 (version `6668001`), sans l'exécuter. Ce complément **remplace le point de départ** de « Comment je ferais » : ne pas reconstruire la poitrine à partir des proxies actuels avant d'avoir évalué ce banc. Les contrôles de la méthode (invariants, témoin simple, mouvement réservé, seuils fixés d'avance) restent valables.

### Ce qu'il apporte

- Éléments finis sous NVIDIA Warp, intégration explicite, licence MIT (conserver la mention, voir aussi leur `THIRD_PARTY.md`).
- Hexaèdres à 8 nœuds, déviatorique en 2×2×2 points et volume moyenné par élément (Q1/P0), pour éviter le verrouillage volumique.
- Viscosité proportionnelle à la vitesse de déformation de Green : sans effet sur un mouvement rigide. 30 Pa·s (plage 22 à 40), réglée sur un amortissement réduit de 0,20 à 0,27 (essai de lâcher).
- Fibres actives en traction seule pour les ligaments de Cooper, membrane de peau à deux raideurs.
- Graisse : 0,235 × coefficients de Mooney-Rivlin à 5 termes, soit environ 0,2 kPa en petite déformation (calculé d'après `materials.py`), contre 8 kPa dans les essais d'ici. La peau (7 à 39 kPa) et les ligaments assurent une bonne part du maintien : ne pas reprendre la valeur de la graisse seule.
- Sources par valeur dans `materials.py` et `docs/REFERENCES.md`, avec le niveau de lecture (texte, résumé, hypothèse).

### Chiffres annoncés par les auteurs (non reproduits)

| Course sans soutien-gorge, bout du sein, amplitude | latérale | verticale | avant-arrière |
|---|---|---|---|
| Calcul | 66 mm | 77 mm | 51 mm |
| Mesure (24 personnes) | 77 mm | 85 mm | 60 mm |

En moyenne sur 19 points : 27 / 32 / 21 mm calculés contre 39 / 42 / 37 mm mesurés.

### Limites

- Un seul corps, à forte poitrine.
- `docs/RESULTS.md` indique que les mesures de course ont servi à choisir la forme et les matériaux, alors que `materials.py` dit ne pas les utiliser pour les valeurs. Ne pas les compter comme validation indépendante. La mesure de saut avec brassière (58 % calculé, 56 % mesuré) est annoncée comme non utilisée.
- GPU NVIDIA requis d'après le README (testé par l'auteur sur RTX 4070 SUPER, Windows 11, Python 3.10).
- Traitement de la forme sans gravité : non vérifié dans cette lecture.
- Rien sur les autres régions (fessier, bras, ventre).

### Ordre proposé

1. Sur PC avec GPU : `test_fem.py`, puis `compare_markers.py`, pour retrouver leurs chiffres avant toute modification. Garder le dépôt à part, en notant la version.
2. Remplacer leur mouvement de course (`MOVES` et `pose` dans `model.py`) par un thorax mesuré. Vérifier que `motion_tracker` fournit les translations **et** les rotations nécessaires.
3. Comparer à des mesures de poitrine non utilisées pour le réglage.
4. Ensuite seulement : maillage cible, puis Unreal.

[tayunamics](https://github.com/Yu-muimi/tayunamics) (même auteur, modèle léger, thorax en entrée et surface en sortie d'après sa description) n'a pas été lu.

Essais, résultats et une correction du facteur de rigidité annoncé plus haut : [PHYSIQUE_ESSAIS.md](PHYSIQUE_ESSAIS.md).

## Suivi

Sur `main`, le suivi est dans `docs/SUIVI.md` ; `docs/REPRISE.md` et `atelier/SUIVI.md` y ont été regroupés puis supprimés. Avant fusion de cette branche, reporter les ajouts de `REPRISE.md` dans `docs/SUIVI.md`.
