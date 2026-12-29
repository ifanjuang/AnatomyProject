"""Masque du nez de chaque photo (venv de SAFE-Hair).   usage : masques_nez.py <taches.json> : [[photo, x0, y0, x1, y1, sortie.png], ...]"""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC, moteur; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, json, cv2, numpy as np
sys.path.insert(0, (moteur('SAFE-Hair') + '/code/SAFE-Hair'))
from safe_hair.wild import FaceParser
p = FaceParser(model=(moteur('SAFE-Hair') + '/poids/parsing'))
for ph, x0, y0, x1, y1, s in json.load(open(sys.argv[1], encoding='utf-8')):
    im = cv2.cvtColor(cv2.imread(ph), cv2.COLOR_BGR2RGB)[y0:y1, x0:x1]; k = 1024 / max(im.shape); q = p(cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC)); cv2.imwrite(s, np.dstack([q[2], q[1], q[0]]).__mul__(255).astype(np.uint8))      # b nez, g peau, r fond
print('OK masques')
