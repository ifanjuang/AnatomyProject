"""Classes de l'analyseur de visage pour chaque photo (venv de SAFE-Hair).   usage : masques_visage.py <taches.json> : [[photo, x0, y0, x1, y1, sortie.png], ...]
Sortie : 0 fond, 1 visage, 2 cheveux/chapeau, 3 cou, 4 autre (oreille, habit)."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC, moteur; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, json, cv2, numpy as np
sys.path.insert(0, (moteur('SAFE-Hair') + '/code/SAFE-Hair'))
from safe_hair.wild import FaceParser
p = FaceParser(model=(moteur('SAFE-Hair') + '/poids/parsing')); C = np.full(19, 4, np.uint8); C[0] = 0; C[[1, 2, 3, 4, 5, 6, 7, 10, 11, 12]] = 1; C[[13, 14]] = 2; C[[16, 17]] = 3
for ph, x0, y0, x1, y1, s in json.load(open(sys.argv[1], encoding='utf-8')):
    im = cv2.cvtColor(cv2.imread(ph), cv2.COLOR_BGR2RGB)[y0:y1, x0:x1]; k = 1000 / max(im.shape); cv2.imwrite(s, C[p(cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC if k > 1 else cv2.INTER_AREA)).argmax(0)])
print('OK masques')
