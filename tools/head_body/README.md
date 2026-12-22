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
