"""Segmentation Sapiens2 des photos juges, recadree large autour du visage (pour la silhouette du juge). worker.
usage : seg_juges.py <job.json {cle: {photo, dossier}}>  -> <dossier>/seg.npz {seg, crop_xy} ; le dossier doit deja avoir mp.json"""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import os, sys, json
os.environ.update(HF_HOME=(RAC + '/HuggingFace'), HF_HUB_CACHE=(RAC + '/HuggingFace/hub'), HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')
import numpy as np, torch
from PIL import Image, ImageOps
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from sapiens2_modeles import charge, zones
sm = charge('seg')
for k, j in json.load(open(sys.argv[1], encoding='utf-8')).items():
    d = j['dossier']
    if not os.path.exists(os.path.join(d, 'mp.json')) or os.path.exists(os.path.join(d, 'seg.npz')): continue
    img = ImageOps.exif_transpose(Image.open(j['photo'])).convert("RGB"); W, H = img.size
    L = np.array(json.load(open(os.path.join(d, 'mp.json')))[k]["L"]); a0, a1 = L.min(0), L.max(0); c = (a0 + a1) / 2; h = (a1 - a0).max() * 1.3
    bb = int(max(c[0] - h, 0)), int(max(c[1] - h, 0)), int(min(c[0] + h, W)), int(min(c[1] + h, H)); crop = img.crop(bb)
    s = zones(sm, crop)
    np.savez_compressed(os.path.join(d, 'seg.npz'), seg=s, crop_xy=np.array(bb[:2]))
    print('OK', k, flush=True)
