"""Planche GNM : maillage GNM pose sur la photo, puis GNM et notre FLAME de face et de profil (meme echelle).
usage : gnm_vue.py <gnm.npz> <photo> <cam_tete_repos.npz FLAME> <sortie.jpg>
Rendu simple (ombrage plat, peintre) pour ne pas dependre de Mitsuba."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, json
from pathlib import Path
import numpy as np, cv2
from PIL import Image, ImageOps

G = np.load(sys.argv[1]); photo = sys.argv[2]; cf = np.load(sys.argv[3]); out = sys.argv[4]
FA = np.load((RAC + '/Face3D/RealDenseFace/weights/flame/flame_assets.npz'))


def rendu(V, F, K, taille, fond=None, coul=(200, 190, 180), alpha=1.):
    W, H = taille; im = np.full((H, W, 3), 22, np.uint8) if fond is None else fond.copy(); calque = im.copy()
    T = V[F]; n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
    ctr = T.mean(1); vd = ctr / np.linalg.norm(ctr, axis=1, keepdims=True); n[(n * vd).sum(1) > 0] *= -1   # normales vers la camera (orientation des faces inconnue)
    li = np.clip(-(n * vd).sum(1), 0, 1) * .55 + np.clip(-(n @ (np.array([.4, -.5, -1.]) / np.linalg.norm([.4, -.5, -1.]))), 0, 1) * .35 + .1
    p = T @ K.T; p = p[..., :2] / p[..., 2:]
    for k in np.argsort(-ctr[:, 2]):
        cv2.fillConvexPoly(calque, np.round(p[k] * 4).astype(np.int32), tuple(int(c * li[k]) for c in coul), cv2.LINE_AA, 2)
    return cv2.addWeighted(calque, alpha, im, 1 - alpha, 0) if fond is not None else calque


def cadre(V, F, rot, coul):
    """vue orthographique-ish : camera virtuelle a 1 m, la tete centree et cadree"""
    c = V.mean(0); Vr = (V - c) @ rot.T; s = 1.25 * np.ptp(Vr[:, 1]); Vr = Vr + [0, 0, 1.]
    K = np.array([[512 / s, 0, 256], [0, 512 / s, 256], [0, 0, 1.]]); return rendu(Vr, F, K, (512, 512), coul=coul)


ry = lambda a: np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])
im = cv2.cvtColor(np.array(ImageOps.exif_transpose(Image.open(photo)).convert('RGB')), cv2.COLOR_RGB2BGR)
Vg, Fg, Kg = G['vertices'].astype(np.float64), G['triangles'].astype(np.int64), G['K'].astype(np.float64)
r_ = rendu(Vg, Fg, Kg, (im.shape[1], im.shape[0]), coul=(255, 170, 60)); m_ = (np.abs(r_.astype(int) - 22).sum(2) > 0)[..., None]
sup = np.where(m_, (im * .45 + r_ * .55).astype(np.uint8), im)
p = Vg @ Kg.T; p = p[:, :2] / p[:, 2:]; x0, y0 = p.min(0) - 60; x1, y1 = p.max(0) + 60
sup = sup[max(int(y0), 0):int(y1), max(int(x0), 0):int(x1)]; sup = cv2.resize(sup, (int(512 * sup.shape[1] / sup.shape[0]), 512))
Vf, Ff = cf['Xc'].astype(np.float64), FA['faces'].astype(np.int64)
# memes axes : GNM et FLAME sont en repere camera OpenCV de leur photo (x droite, y bas, z avant) ; on enleve la rotation de la tete par l'axe des yeux
def redresse(V, F_idx=None):
    u, s_, vt = np.linalg.svd(V - V.mean(0)); return V
tuiles = [sup, cadre(Vg, Fg, np.eye(3), (255, 200, 120)), cadre(Vg, Fg, ry(np.pi / 2), (255, 200, 120)),
          cadre(Vf, Ff, np.eye(3), (140, 220, 140)), cadre(Vf, Ff, ry(np.pi / 2), (140, 220, 140))]
for t, txt in zip(tuiles, ['GNM sur la photo', 'GNM face', 'GNM profil', 'FLAME (pipeline) face', 'FLAME profil']):
    cv2.putText(t, txt, (8, 24), cv2.FONT_HERSHEY_SIMPLEX, .65, (0, 0, 0), 3, cv2.LINE_AA); cv2.putText(t, txt, (8, 24), cv2.FONT_HERSHEY_SIMPLEX, .65, (255, 255, 255), 1, cv2.LINE_AA)
cv2.imwrite(out, np.concatenate(tuiles, 1), [cv2.IMWRITE_JPEG_QUALITY, 90]); print('OK', out)
