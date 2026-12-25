# head_body — raccord tête / corps

`neck_join.py` raccorde une tête ajustée (FLAME ou GNM converti) sur un corps au repos, dans le repère de la tête.

1. `fit_body_to_head` : similitude corps -> tête sur quelques points communs, affinée sur la surface du visage. Le corps reste debout.
2. `oblique_cut` : jointure oblique sous la mâchoire, la nuque plus haute que la gorge.
3. `hug_neck` : le cou du corps épouse le col de la tête au-dessus de la jointure, jusqu'à 5 mm dessous, jamais au-dessus (pas de jour). La déformation s'éteint vers les épaules.
4. `tuck_collar` : sous la jointure, le col de la tête passe sous la peau du corps.

Tailles relatives à la tête, rien n'est mesuré. Sous les habits : sous-couche unie, jamais d'anatomie inventée.

```bash
python -m pytest -q tools/head_body/tests
```

## Morphs Daz

`daz_morph.py` reporte un ou plusieurs morphs d'une figure Daz (Genesis 9 par exemple) sur un autre maillage OBJ, dont la topologie et les UV sont conservées.

```bash
python tools/head_body/daz_morph.py g9_base.obj tete.obj tete_morph.obj --morph monmorph.dsf=0.8 --paires paires.txt
```

La base Daz s'exporte en OBJ à résolution de base, sans morph. `paires.txt` pose la base sur le maillage : au moins quatre lignes « sommet_base sommet_cible », par exemple coins des yeux, bout du nez, menton, coins de la bouche. Les déplacements d’un `.dsf` sont en centimètres : ajouter `--unites 0.01` si l’OBJ de la base est en mètres. Pour un détail fin, donner en `--morph` deux exports à la même subdivision (base et morphée) : les fichiers HD `.dhdm` ne sont pas lus, et le détail ne passe que si le maillage cible est assez dense. Vérifié sur maillages synthétiques seulement, pas sur des fichiers Daz réels. Les fichiers Daz ne sont pas ajoutés au dépôt.

## Textures d’un maillage à l’autre

`texture_transfer.py` reporte les textures d’un maillage (FLAME de l’atelier, Genesis) sur les UV d’un autre (MetaHuman).

```bash
python tools/head_body/texture_transfer.py tete.obj metahuman.obj --paires paires.txt --carte tete_albedo.png couleur.png peau_metahuman.png --normale tete_normal.png normale.png --sortie-directx
```

- Source : l’export OBJ de l’atelier, ou un export Daz avec `<UDIM>` dans le nom des textures et `--materiaux-source` pour écarter yeux et bouche.
- Cible : un OBJ avec UV. Pour la sortie de `topos_flame.py`, sans UV, ajouter `--uv-de` avec le gabarit dans le même ordre de sommets.
- Le troisième fichier, facultatif, est la texture de la cible gardée là où la source ne couvre pas (cou, arrière du crâne).
- `--sortie-directx` : normales pour Unreal. L’atelier les produit en convention OpenGL.
- Couleur et rugosité sont recopiées sans conversion de teint ni de matériau ; l’éclairage présent dans les photos reste.

Vérifié sur maillages synthétiques seulement. Temps mesuré sur 4 cœurs avec deux cartes, 10 000 faces source et 48 000 faces cible : environ 15 s en 1024, 2 min 30 et 8 Go de mémoire en 4096.

## Convertir d’une topologie à une autre

`convertir.py` passe textures et maillages entre FLAME, Genesis, MHR, Anny, SMPL, MANO ou tout autre OBJ. Chaque topologie est collée **une seule fois** sur un maillage pivot, ici la peau de GNM Body ; les conversions se font ensuite sans repères.

```bash
python tools/head_body/convertir.py pivot gnm_body.npz pivot.obj
python tools/head_body/convertir.py enregistrer gnm pivot.obj pivot.obj
python tools/head_body/convertir.py enregistrer anny anny_body.obj pivot.obj --paires paires_anny.txt
python tools/head_body/convertir.py texture anny gnm --carte couleur.png couleur_gnm.png --normale n.png n_gnm.png
python tools/head_body/convertir.py maillage gnm anny forme_gnm.obj forme_anny.obj
```

- Exporter **la peau seule**, sans géométrie d’aide ni parties dont les UV recouvrent celles de la peau (yeux, dents).
- Pose proche du pivot (en A), sinon donner des paires le long des membres.
- **Faces internes** (orbites, bouche) : `--masque interne.png`, peint sur les UV, noir = à écarter. Sans lui, la texture saute de la paupière à la cavité.
- **Articulations** : `--squelette topo.txt pivot.txt` (lignes « nom x y z », appariées par nom). Indispensable pour que les doigts ne se mélangent pas.
- **Finesse** : `texture … --finesse 2` calcule au double puis réduit (temps et mémoire × 4) ; `maillage … --divisions 1` subdivise la cible (4 fois plus de triangles, quadrilatères perdus). Aucun des deux ne corrige un mauvais placement : cela vient des repères.
- `enregistrer` mesure l’écart au pivot (fraction de la diagonale) et l’étirement des arêtes (1 = aucun) : contrôler avant de s’en servir. Un recalage fait dans un autre logiciel (Wrap) peut être déposé tel quel dans la bibliothèque.
- La bibliothèque (`--bibliotheque`, par défaut `$ATELIER_RACINE/topologies`) reste sur le poste : rien au dépôt.

Essai du 25 décembre 2026, peau Anny (13 380 sommets) vers GNM Body : 98,5 % des sommets à moins de 5 mm du pivot, étirement de 0,64 à 1,30 (5e et 95e centiles, pose et proportions comprises) ; forme reportée avec 0,3 mm d’écart médian, 2 mm au 95e centile ; texture GNM couverte à 99,8 %. Sans `--masque` ni `--squelette`, yeux et doigts sortent brouillés ; avec les deux, ils sont nets sur le même essai, et il reste de petits défauts à la jonction des lèvres et au menton. Genesis, FLAME, MHR, SMPL, MANO et GarmentMeasurements n’ont pas été essayés. Cartes en 8 bits seulement : pas de déplacement 16 bits.

## Recalage : paires et `--ajuster`

`daz_morph.py` et `texture_transfer.py` posent la source sur la cible avec `--paires`. Donner **au moins dix paires réparties** (yeux, nez, bouche, menton, sommet, côtés) : avec cinq, la déformation extrapole mal. Deux topologies fixes (FLAME, MetaHuman) n’ont besoin que d’un fichier, réutilisable pour toutes les personnes.

`--ajuster` colle ensuite la source sur la surface de la cible par un déplacement lisse (méthode de `gnm_flame.py`). Sur les maillages d’essai aux proportions différentes, l’erreur de correspondance passe de 1,6 à 1,3 mm ; quand les formes se superposent déjà, il n’apporte rien. Désactivé par défaut.

`convertir.py maillage … --relief` garde les détails fins propres à la cible (topologie enregistrée avec cette version ; sans `--divisions`).
