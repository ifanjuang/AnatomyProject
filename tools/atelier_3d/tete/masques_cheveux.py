"""Masque des cheveux de chaque photo (venv de SAFE-Hair, analyseur de visage local).   usage : masques_cheveux.py <taches.json> : [[photo, x0, y0, x1, y1, sortie.png], ...]"""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC, moteur; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, json, cv2, numpy as np
sys.path.insert(0, (moteur('SAFE-Hair') + '/code/SAFE-Hair'))
from PIL import Image
from safe_hair.wild import FaceParser, parse_masks
p = FaceParser(model=(moteur('SAFE-Hair') + '/poids/parsing'))
for ph, x0, y0, x1, y1, s in json.load(open(sys.argv[1], encoding='utf-8')):
    im = cv2.cvtColor(cv2.imread(ph), cv2.COLOR_BGR2RGB)[y0:y1, x0:x1]; k = min(1, 1024 / max(im.shape)); im = cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_AREA); cv2.imwrite(s, (parse_masks(p(im))[0] * 255).astype(np.uint8))
print('OK masques')
