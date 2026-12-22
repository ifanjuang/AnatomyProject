import sys
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from neck_join import fit_body_to_head, hug_neck, oblique_cut, signed_gap, similarity, tuck_collar, vertex_normals  # noqa: E402


def cylinder(r, y0, y1, nu=48, nv=40):
    a = np.linspace(0, 2 * np.pi, nu, endpoint=False); y = np.linspace(y0, y1, nv)
    V = np.array([[r * np.sin(t), yy, r * np.cos(t)] for yy in y for t in a]); F = []
    for j in range(nv - 1):
        for i in range(nu):
            p, q = j * nu + i, j * nu + (i + 1) % nu; F += [[p, p + nu, q], [q, p + nu, q + nu]]
    return V, np.array(F)


def test_similarity_recovers_transform():
    P = np.random.default_rng(1).random((20, 3)); c, s_ = np.cos(.3), np.sin(.3); R = np.array([[c, 0, s_], [0, 1, 0], [-s_, 0, c]])
    s, R2, t = similarity(P, 1.7 * P @ R + [.1, .2, .3])
    assert abs(s - 1.7) < 1e-9 and np.allclose(R2, R) and np.allclose(t, [.1, .2, .3])


def test_fit_refines_on_surface():
    H, _ = cylinder(.06, -.1, .1); B = H * .5 + [0, 1, 0]
    s, R, t, med = fit_body_to_head(B[:4], H[:4], B, H)
    assert abs(s - 2) < 1e-6 and med < 1e-6


def test_neck_hugs_head_without_gap_and_collar_goes_under():
    H, FH = cylinder(.060, -.12, .0); V, FV = cylinder(.068, -.30, -.02)
    NH = vertex_normals(H, FH); NH *= np.sign((NH * (H - H.mean(0))).sum(1).mean())
    cut = oblique_cut(jaw_low_y=-.03, throat_z=.06, slope=0.)
    axis = np.hypot(V[:, 0], V[:, 2])
    V2 = hug_neck(V, FV, H, NH, cut, axis)
    near = (cut(V2) > .0) & (cut(V2) < .01); sd, _, _ = signed_gap(V2[near], cKDTree(H), H, NH)
    assert sd.max() < .001 and sd.min() > -.006         # le cou du corps colle au col, au plus 5 mm dessous (pas de jour)
    assert np.abs(V2[V[:, 1] < -.25] - V[V[:, 1] < -.25]).max() < .002   # les epaules ne bougent pas
    NV = vertex_normals(V2, FV); NV *= np.sign((NV * (V2 - V2.mean(0))).sum(1).mean())
    Hn = tuck_collar(H, V2, NV, cut); low = cut(H) < -.02
    sd, _, _ = signed_gap(Hn[low], cKDTree(V2), V2, NV)
    assert (sd < 0).all()                              # sous la jointure, le col de la tete est sous la peau du corps
