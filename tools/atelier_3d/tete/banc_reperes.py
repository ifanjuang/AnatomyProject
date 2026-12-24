"""Reperes MediaPipe 478 d'images deja cadrees (rendus du banc). usage (venv-mp) : banc_reperes.py <job.json>
job = {images: [...], sortie: r.json} -> {image: [[x, y] x 478] ou null}"""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, os, json, numpy as np, mediapipe as mp
from PIL import Image
from mediapipe.tasks import python as mpt
from mediapipe.tasks.python import vision

modele = RAC + r"\Face3D\mediapipe_models\face_landmarker.task"   # le meme que mp_vue.py
det = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(base_options=mpt.BaseOptions(model_asset_path=modele), num_faces=1, min_face_detection_confidence=0.3, min_face_presence_confidence=0.3))
J = json.load(open(sys.argv[1], encoding='utf-8')); out = {}
for p in J['images']:
    x = np.array(Image.open(p).convert('RGB')); r = det.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=x))
    out[p] = [[q.x * x.shape[1], q.y * x.shape[0]] for q in r.face_landmarks[0]] if r.face_landmarks else None
json.dump(out, open(J['sortie'], 'w'))
