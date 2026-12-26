"""sol et camera sur une piece de synthese dont tout est connu"""
import sys
from pathlib import Path
import numpy as np, pytest
cv2 = pytest.importorskip('cv2'); sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tete'))
import scene

H, W, F = 240, 320, 260.; BRUIT = cv2.GaussianBlur(np.random.default_rng(3).uniform(0, 255, (1024, 1024)).astype(np.float32), (0, 0), 3); BRUIT = np.clip((BRUIT - BRUIT.mean()) * 6 + 128, 0, 255)


def piece(pos, pan=0., incline=12., table=False, personne=None):
    """camera a 1,5 m du sol, mur a 5 m ; -> image, profondeur, masque de la personne"""
    a, b = np.radians(pan), np.radians(incline); A = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]]) @ np.array([[1, 0, 0], [0, np.cos(b), np.sin(b)], [0, -np.sin(b), np.cos(b)]])
    v, u = np.mgrid[:H, :W]; r = np.dstack([(u - (W - 1) / 2) / F, (v - (H - 1) / 2) / F, np.ones((H, W))]) @ A.T; o = np.array([pos[0], pos[1] - 1.5, pos[2]]); T = []
    for axe, val in ((1, 0.), (2, 5.), (0, -2.5), (0, 2.5)):
        t = np.divide(val - o[axe], r[..., axe], out=np.full((H, W), np.inf), where=np.abs(r[..., axe]) > 1e-9); T.append(np.where(t > .05, t, np.inf))
    if table: t = np.divide(-.75 - o[1], r[..., 1], out=np.full((H, W), np.inf), where=r[..., 1] > 1e-9); q = o + r * t[..., None]; T.append(np.where((np.abs(q[..., 0]) < .9) & (q[..., 2] > 1.4) & (q[..., 2] < 3), t, np.inf))
    T = np.array(T); k = T.argmin(0); D = T.min(0); q = o + r * D[..., None]; c = np.where(k == 1, 0, np.where((k == 2) | (k == 3), 2, 0)); d = np.where((k == 0) | (k == 4), 2, 1)
    x, y = (np.take_along_axis(q, i[..., None], 2)[..., 0].astype(np.float32) * 150 + 512 for i in (c, d)); I = cv2.remap(BRUIT, x + 97 * k.astype(np.float32), y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP); M = np.zeros((H, W), bool)
    if personne is not None: M[60:200, personne:personne + 50] = True; I[M] = np.roll(BRUIT, personne * 7, 0)[:140, :50].ravel(); D = np.where(M, 2., D)
    return I.astype(np.uint8), D.astype(np.float32), M


def test_sol_hauteur_et_pas_la_table():
    for table in (False, True):
        _, D, M = piece((0, 0, 0), table=table); D = D * np.random.default_rng(1).normal(1, .003, D.shape).astype(np.float32); n, h, m = scene.sol(D, F, M); assert abs(h - 1.5) < .05 and abs(np.degrees(np.arcsin(n[2])) + 12) < 1, (table, h, n)
    assert m.mean() > .05


def test_table_qui_cache_le_sol():
    """la table remplit le bas de l'image ; seul le corps, qui descend plus bas qu'elle, dit que ce n'est pas le sol"""
    v, u = np.mgrid[:H, :W]; D = np.minimum(np.where(v > 119.5, .6 * F / np.maximum(v - 119.5, .1), 9.), 4.).astype(np.float32); M = np.zeros((H, W), bool)
    assert abs(scene.sol(D, F, M)[1] - .6) < .05
    M[40:235, 100:150] = True; D[M] = 2.5; assert scene.sol(D, F, M) is None


def test_pas_de_sol_invente():
    assert scene.sol(np.full((H, W), 3., np.float32), F, np.zeros((H, W), bool)) is None                       # un mur
    assert scene.sol(piece((0, 0, 0), incline=-20)[1], F, np.zeros((H, W), bool)) is None                                             # vers le plafond


def film(mouvement, personne=True, echelle=lambda i: 1.):
    L = [piece(*mouvement(i), personne=30 + 12 * i if personne else None) for i in range(15)]; return [x[0] for x in L], [x[1] * echelle(i) for i, x in enumerate(L)], [x[2] for x in L]


def test_camera_qui_avance_et_tourne():
    """la personne traverse, et la profondeur estimee change d'echelle d'une image a l'autre"""
    G, D, M = film(lambda i: ((.03 * i, 0, .02 * i), .5 * i), echelle=lambda i: 1 + .06 * np.sin(i)); S = scene.camera(G, D, F, M); C, A, t = scene.bilan(S, 3.)
    assert all(S) and abs(np.linalg.norm(C[-1]) - np.hypot(.42, .28)) < .04 and abs(A[-1, 0] - 7) < .4 and 'mobile' in t, (C[-1], A[-1], t)
    P = [scene.sol(d, F, m) for d, m in zip(D, M)]; n, h = scene.sol_commun(P, S); assert abs(h - 1.5) < .06
    a = np.dstack([G[7]] * 3); b = a.copy(); scene.dessine(b, P[7][2], n, h, S[7][0], S[7][1], F); assert (b != a).any(-1)[P[7][2]].mean() > .9 and (b == a)[~P[7][2]].mean() > .99


def test_camera_fixe_malgre_la_personne():
    G, D, M = film(lambda i: ((0, 0, 0), 0.)); assert 'fixe' in scene.bilan(scene.camera(G, D, F, M), 3.)[2]


def test_camera_perdue_est_dite():
    G, D, M = film(lambda i: ((.01 * i, 0, 0), 0.)); G[8] = np.zeros_like(G[8]); S = scene.camera(G, D, F, M); assert S[8] is None and 'perdue' in scene.bilan(S, 3.)[2]


def test_camera_fixe_cumule_les_images():
    """le bruit et l'echelle changent a chaque image, la personne cache tour a tour le sol"""
    r = np.random.default_rng(5); G, D, M = film(lambda i: ((0, 0, 0), 0.), echelle=lambda i: 1 + .05 * np.sin(i)); D = [d * r.normal(1, .02, d.shape).astype(np.float32) for d in D]
    S, P = scene.fixe(D, F, M); n, h = scene.sol_commun(P, S); assert abs(h - 1.5) < .04 and abs(np.degrees(np.arcsin(n[2])) + 12) < 1 and not (P[3][2] & M[3]).any()


def test_camera_fixe_corps_plus_bas_sur_une_autre_image():
    v, u = np.mgrid[:H, :W]; D = np.minimum(np.where(v > 119.5, .6 * F / np.maximum(v - 119.5, .1), 9.), 4.).astype(np.float32); M = np.zeros((H, W), bool); E = D.copy(); N = M.copy(); N[40:235, 100:150] = True; E[N] = 2.5
    assert scene.sol(D, F, M) is not None and scene.fixe([D, D, E], F, [M, M, N])[1] == [None] * 3
