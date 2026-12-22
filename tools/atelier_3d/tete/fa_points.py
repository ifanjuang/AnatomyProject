"""fa_points.py <json entree> <json sortie> : 68 points face-alignment (FAN 2D) par photo, cadre donne.
entree : [[vue, photo, x0, y0, x1, y1], ...] ; sortie : {vue: [[x, y], ...68]}. Juge independant de MediaPipe."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import os, sys, json, numpy as np
os.environ.setdefault('TORCH_HOME', (RAC + r'\FaceAlign\torch'))
import face_alignment as FA
from PIL import Image, ImageOps
E = json.load(open(sys.argv[1], encoding='utf-8')); out = {}
fa = FA.FaceAlignment(FA.LandmarksType.TWO_D, device='cuda', face_detector='sfd', compile=False)
for v, ph, *b in E:
    im = np.array(ImageOps.exif_transpose(Image.open(ph)).convert('RGB'))
    p = fa.get_landmarks_from_image(im, detected_faces=[[float(x) for x in b]])
    if p: out[v] = p[0][:, :2].tolist()
json.dump(out, open(sys.argv[2], 'w', encoding='utf-8'))
print(len(out), 'photos')
