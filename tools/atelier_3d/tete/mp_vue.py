"""Reperes MediaPipe 478. usage (venv-mp) : mp_vue.py <job.json>"""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, os, json, cv2, numpy as np, mediapipe as mp
from PIL import Image, ImageOps
from mediapipe.tasks import python as mpt
from mediapipe.tasks.python import vision
det = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(base_options=mpt.BaseOptions(model_asset_path=(RAC + r"\Face3D\mediapipe_models\face_landmarker.task")), num_faces=1, min_face_detection_confidence=0.2, min_face_presence_confidence=0.2))
def eclaircit(x):                                    # contre-jour : on releve les ombres (gamma) pour la detection seulement
    return (255 * (x / 255.) ** 0.55).astype(np.uint8)


def essai(x):
    r = det.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(x)))
    return np.array([[q.x * x.shape[1], q.y * x.shape[0]] for q in r.face_landmarks[0]]) if r.face_landmarks else None


def peau_ok(im, L):
    """garde-fou contre les fausses detections (feuillage, motifs) : joues et front doivent avoir une teinte de peau (R >= G >= B a peu pres)"""
    H, W = im.shape[:2]; idx = [50, 280, 10, 205, 425, 151]                    # joues, front
    px = np.clip(L[idx].round().astype(int), 0, [W - 1, H - 1]); c = eclaircit(im)[px[:, 1], px[:, 0]].astype(float)
    return float(np.mean((c[:, 0] >= c[:, 1] * .95) & (c[:, 1] >= c[:, 2] * .85)))


def cherche(im):
    """photo entiere ; sinon fenetres carrees sur toute l'image (visage petit ou decentre), chacune aussi eclaircie.
    Toutes les detections sont gardees : on retient le visage que le plus de fenetres retrouvent au meme endroit, avec une teinte de peau."""
    H, W = im.shape[:2]
    for x in (im, eclaircit(im)):
        L = essai(x)
        if L is not None and peau_ok(im, L) >= .5: return L
    cand = []
    for frac in (0.6, 0.42, 0.3, 0.2):
        c = int(min(H, W) * frac); pas = max(c // 3, 1)
        for y0 in range(0, max(H - c, 0) + 1, pas):
            for x0 in range(0, max(W - c, 0) + 1, pas):
                w_ = im[y0:y0 + c, x0:x0 + c]
                for x in (w_, eclaircit(w_)):
                    L = essai(x)
                    if L is not None: cand.append(L + [x0, y0])
    if not cand: return None
    ctr = np.array([L.mean(0) for L in cand]); tl = np.array([np.ptp(L[:, 0]) for L in cand])
    vote = np.array([(np.linalg.norm(ctr - ctr[k], axis=1) < .25 * tl[k]).sum() for k in range(len(cand))])
    sc = vote * np.array([peau_ok(im, L) for L in cand])
    k = int(np.argmax(sc))
    if vote[k] < 2 or peau_ok(im, cand[k]) < .5: return None
    proches = [cand[m] for m in range(len(cand)) if np.linalg.norm(ctr[m] - ctr[k]) < .25 * tl[k]]
    return np.median(np.stack(proches), 0)                                     # mediane des detections concordantes


def affine(im, L):
    """reperes repris sur des recadrages serres, tete redressee, puis mediane : la detection sur la photo entiere peut glisser de 3 a 4 %
    de la distance des yeux. Deux passes, la seconde recentree sur la premiere. Retour reperes, dispersion (% distance des yeux), decalage avec l'ancien"""
    L0 = L
    for _ in range(2):
        c = (L.min(0) + L.max(0)) / 2; s = np.ptp(L, axis=0).max(); v = L[263] - L[33]; iod = np.linalg.norm(v); a0 = np.degrees(np.arctan2(v[1], v[0])); R = []
        for e in (1.35, 1.6, 2.0, 2.6):
            for a in (-12, 0, 12):
                M = cv2.getRotationMatrix2D((float(c[0]), float(c[1])), a0 + a, 1024 / (s * e)); M[:, 2] += 512 - c; b = cv2.warpAffine(im, M, (1024, 1024), flags=cv2.INTER_AREA); q = essai(b)
                if q is None: q = essai(eclaircit(b))
                if q is None: continue
                q = (q - M[:, 2]) @ np.linalg.inv(M[:, :2]).T
                if np.linalg.norm(q.mean(0) - L.mean(0)) < .4 * iod: R.append(q)
        if len(R) < 5: return L0, None, 0.
        m = np.median(np.stack(R), 0); L = m
    d = lambda q: float(100 * np.linalg.norm(q - L, axis=1).mean() / iod); return L, float(np.median([d(q) for q in R])), d(L0)


for name, j in json.load(open(sys.argv[1], encoding='utf-8')).items():
    im = np.array(ImageOps.exif_transpose(Image.open(j['photo'])).convert("RGB")); H, W = im.shape[:2]
    L = cherche(im)
    if L is None: print('ECHEC', name, 'visage non detecte (essaye : photo entiere, recadrages, ombres eclaircies)'); continue
    L, disp, dec = affine(im, L)
    json.dump({name: dict(L=L.tolist(), hw=[H, W], dispersion_pct=disp, decalage_pct=dec)}, open(os.path.join(j['dossier'], 'mp.json'), 'w')); print('OK', name, 'reperes affines, dispersion %s %%, decalage corrige %.1f %%' % ('?' if disp is None else round(disp, 2), dec), flush=True)
