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
