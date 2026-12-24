"""Cosinus d'identite InsightFace. usage (python qui a insightface) : banc_identite.py <temoin.png> <rendu.png> ... -> liste JSON
Les poids InsightFace (buffalo_l) sont reserves a un usage non commercial."""
import sys, json, numpy as np
from PIL import Image
from insightface.app import FaceAnalysis

app = FaceAnalysis(name='buffalo_l', allowed_modules=['detection', 'recognition']); app.prepare(ctx_id=0, det_size=(640, 640))


def vecteur(p):
    F = app.get(np.asarray(Image.open(p).convert('RGB'))[:, :, ::-1])
    return max(F, key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1])).normed_embedding if F else None


t = vecteur(sys.argv[1])
if t is None: sys.exit('visage du temoin non detecte')
print(json.dumps([None if v is None else round(float(t @ v), 3) for v in map(vecteur, sys.argv[2:])]))
