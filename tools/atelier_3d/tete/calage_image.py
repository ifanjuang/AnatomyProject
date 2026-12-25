"""Calage fin d'une photo Sapiens2 sur la photo principale, par l'image elle-meme (sourcils, yeux, nez, grain), en bloc.
Le relief seul glisse le long de la peau : 0,5 mm d'ecart entre les nuages, mais 1 a 2 mm entre les traits. Les reperes MediaPipe font pire de profil.
Deplacement cherche sur la moitie des carreaux du visage, juge sur l'autre moitie : garde seulement si celle-ci s'ameliore."""
import numpy as np
from scipy import ndimage as ndi
from scipy.optimize import minimize
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

GAIN, MINI = .03, .25                                                  # correlation sur les carreaux non vus : hausse exigee, valeur finale exigee


class Image:
    """visage de la photo principale, pas de 0,8 mm, et de quoi y projeter les points d'une autre photo"""
    def __init__(self, A, centre, pas=.0008, rayon=.08):
        self.A, self.c, self.rayon = A, centre, rayon; h, w = A['mas'].shape; m = self.visage(A, A['P']); K = A['K']
        if m.sum() < 2000: raise ValueError('visage trop peu visible')
        z = np.median(((A['P'][m] - A['T']) @ A['R'].T / A['S'])[:, 2]) * A['S']; self.D = max(1., pas * K[0, 0] / z); self.H, self.L = int(h / self.D) + 1, int(w / self.D) + 1
        I, M = self.projette(A['P'][m], A['rgb'][m]); self.I, self.M = self.detail(I, M)
        y, x = np.mgrid[:self.H, :self.L]; self.vu = (y // 12 + x // 12) % 2 == 0

    def visage(self, c, P): return (c['cl'] == 3) & (c['face'] > .25) & (np.linalg.norm(P - self.c, axis=1) < self.rayon)

    def projette(self, P, rgb):
        A, K = self.A, self.A['K']; X = (P - A['T']) @ A['R'].T / A['S']; u = np.stack([X[:, 0] / X[:, 2] * K[0, 0] + K[0, 2] - A['org'][0], X[:, 1] / X[:, 2] * K[1, 1] + K[1, 2] - A['org'][1]], 1) / self.D
        i = np.round(u).astype(int); m = (i[:, 0] >= 0) & (i[:, 0] < self.L) & (i[:, 1] >= 0) & (i[:, 1] < self.H); q = i[m, 1] * self.L + i[m, 0]; n = np.bincount(q, minlength=self.H * self.L)
        return (np.bincount(q, rgb[m] @ [.3, .6, .1], minlength=self.H * self.L) / np.maximum(n, 1)).reshape(self.H, self.L), (n > 0).reshape(self.H, self.L)

    @staticmethod
    def detail(I, M):                                                  # traits de 1 a 5 mm : la lumiere, differente d'une photo a l'autre, ne compte pas
        M = ndi.binary_closing(M, iterations=2); f = lambda s: ndi.gaussian_filter(I * M, s) / np.maximum(ndi.gaussian_filter(M.astype(float), s), .05)
        return f(1.2) - f(6), ndi.binary_erosion(M, iterations=3)

    def accord(self, P, rgb, zone):
        J, Q = self.detail(*self.projette(P, rgb)); m = self.M & Q & zone
        return float(np.corrcoef(self.I[m], J[m])[0, 1]) if m.sum() > 300 else -1.


def cale(im, c, proches, essais=260):
    """im : Image de la principale ; c : la photo ; proches(P) -> points de c a garder contre le relief. Rend (R, t, bilan) avec P' = P @ R + t, ou (None, None, bilan)."""
    A = im.A; m = np.where(im.visage(c, c['P']))[0]
    if len(m) < 2000: return None, None, dict(garde=False, raison='trop peu de visage commun')
    m = m[::max(1, len(m) // 60000)]; P, rgb = c['P'][m], c['rgb'][m]; o = P.mean(0)
    pa = proches(A['P']) & (A['cl'] == 3); Pa, na = A['P'][pa], A['n'][pa]; ta = cKDTree(Pa); i = np.where(proches(c['P']) & (c['cl'] == 3))[0]; Z = c['P'][i[::max(1, len(i) // 2500)]]
    pose = lambda x: ((r := Rotation.from_rotvec(np.asarray(x[:3]) * .02).as_matrix().T), o + np.asarray(x[3:]) * .002 - o @ r)

    def relief(x):
        r, t = pose(x); q = Z @ r + t; e, j = ta.query(q); g = e < .012
        return 1000 * np.median(np.abs(((Pa[j] - q) * na[j]).sum(1)[g])) if g.sum() > 50 else 99.
    x0 = np.zeros(6); r0 = relief(x0); bouge = lambda x: P @ pose(x)[0] + pose(x)[1]
    x = minimize(lambda x: -im.accord(bouge(x), rgb, im.vu) + .15 * max(0, relief(x) - r0 - .1), x0, method='Powell', options=dict(maxfev=essais, xtol=.03, ftol=1e-3)).x
    a, b = (im.accord(bouge(k), rgb, ~im.vu) for k in (x0, x)); garde = bool(b >= a + GAIN and b >= MINI)
    bilan = dict(garde=garde, accord_avant=round(a, 3), accord_apres=round(b, 3), relief_avant_mm=round(r0, 2), relief_apres_mm=round(relief(x), 2), deplacement_mm=round(float(np.linalg.norm(x[3:]) * 2), 2), rotation_deg=round(float(np.degrees(np.linalg.norm(x[:3]) * .02)), 2))
    return (*pose(x), bilan) if garde else (None, None, bilan)
