"""Ressemblance de visage entre images deja alignees en 112 x 112 (InsightFace, ArcFace glintr100, venv-p3d, CPU). usage : identite.py <paires.json> : {"cle": [image a, image b]} -> imprime {"cle": cosinus}
1 = meme image ; deux photos d'une meme personne donnent en general 0,5 a 0,8, deux personnes differentes environ 0. Sert seulement a comparer un rendu a sa propre photo."""
import sys, json, numpy as np, onnxruntime as ort
from pathlib import Path
from PIL import Image
sys.path.insert(0, str(Path(__file__).parent)); from chemins import CH
P = json.load(open(sys.argv[1], encoding='utf-8')); s = ort.InferenceSession(CH['ARCFACE'], providers=['CPUExecutionProvider']); n = s.get_inputs()[0].name; M = {}
def e(f):
    if f not in M: x = (np.asarray(Image.open(f).convert('RGB'), np.float32).transpose(2, 0, 1)[None] - 127.5) / 127.5; v = s.run(None, {n: x})[0][0]; M[f] = v / np.linalg.norm(v)
    return M[f]
print(json.dumps({k: round(float(e(a) @ e(b)), 3) for k, (a, b) in P.items()}))
