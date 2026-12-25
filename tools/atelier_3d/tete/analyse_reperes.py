"""478 reperes par visage sur chaque image d'un dossier, dix visages au plus. usage (venv-mp) : analyse_reperes.py <dossier>  -> <dossier>/reperes.json"""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC; _sys.path.pop()
import json, sys
from pathlib import Path
import mediapipe as mp
from mediapipe.tasks import python as mpt
from mediapipe.tasks.python import vision
D = Path(sys.argv[1]); d = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(base_options=mpt.BaseOptions(model_asset_buffer=Path(RAC + '/Face3D/mediapipe_models/face_landmarker.task').read_bytes()), num_faces=10, min_face_detection_confidence=.4)); L = []
for f in sorted(D.glob('*.png')):
    im = mp.Image.create_from_file(str(f)); L.append([[[round(p.x * im.width, 2), round(p.y * im.height, 2), round(p.z * im.width, 2)] for p in w] for w in d.detect(im).face_landmarks])
(D / 'reperes.json').write_text(json.dumps(L), encoding='utf-8')
