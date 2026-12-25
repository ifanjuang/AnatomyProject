"""Gabarit MetaHuman : lecture FBX et pose sans changer la topologie. Gabarits synthetiques, aucun fichier Epic."""
import json, struct, sys
from pathlib import Path

import numpy as np
import pytest

TETE = Path(__file__).resolve().parents[1] / 'tete'; sys.path[:0] = [str(TETE), str(TETE.parents[1] / 'head_body')]
pytest.importorskip('scipy'); pytest.importorskip('PIL')
import conversion_mhc as m
import fbx_lire


def noeud(nom, props=(), enfants=()):
    return nom, props, enfants


def ecrit_fbx(chemin, racines):
    """FBX binaire 7300 minimal"""
    def propriete(p):
        if isinstance(p, bytes): return b'S' + struct.pack('<I', len(p)) + p
        if isinstance(p, int): return b'L' + struct.pack('<q', p)
        t = {'f': b'd', 'i': b'i'}[p.dtype.kind]; d = np.ascontiguousarray(p, '<f8' if t == b'd' else '<i4').tobytes()
        return t + struct.pack('<III', p.size, 0, len(d)) + d

    def code(n, debut):
        nom, props, enfants = n; P = b''.join(map(propriete, props)); tete = 13 + len(nom); corps = b''
        for e in enfants: corps += code(e, debut + tete + len(P) + len(corps))
        if enfants: corps += b'\0' * 13
        return struct.pack('<IIIB', debut + tete + len(P) + len(corps), len(props), len(P), len(nom)) + nom.encode() + P + corps

    b = b'Kaydara FBX Binary  \x00\x1a\x00' + struct.pack('<I', 7300)
    for n in racines: b += code(n, len(b))
    Path(chemin).write_bytes(b + b'\0' * 13)


def sphere(rayons, centre, n=24):
    la = np.linspace(-np.pi / 2, np.pi / 2, n)[1:-1]; lo = np.linspace(0, 2 * np.pi, n, endpoint=False)
    V = np.array([[np.cos(a) * np.sin(o), np.sin(a), np.cos(a) * np.cos(o)] for a in la for o in lo] + [[0, -1, 0], [0, 1, 0]]) * rayons + centre
    F = []
    for i in range(len(la) - 1):
        for j in range(n):
            a, b, c, d = i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j
            F += [[a, b, c], [a, c, d]]
    for j in range(n): F += [[len(V) - 2, (j + 1) % n, j], [len(V) - 1, (len(la) - 1) * n + j, (len(la) - 1) * n + (j + 1) % n]]
    return V, np.array(F)


def assemble(*pieces):
    V, F, n = [], [], 0
    for v, f in pieces: V.append(v); F.append(f + n); n += len(v)
    return np.concatenate(V), np.concatenate(F)


def vers_fbx(v):
    return np.asarray(v)[..., [0, 2, 1]] * [100, -100, 100]


NOMS = ['head', 'neck_01', 'upperarm_l', 'upperarm_r', 'thigh_l', 'thigh_r', 'foot_l', 'foot_r', 'hand_l', 'hand_r']
POINTS = np.array([[0, 1.6, 0], [0, 1.45, 0], [.15, 1.35, 0], [-.15, 1.35, 0], [.1, .8, 0], [-.1, .8, 0], [.1, .1, .03], [-.1, .1, .03], [.2, .9, .05], [-.2, .9, .05]])


def gabarit(chemin, V, F):
    P = F.copy(); P[:, 2] = -P[:, 2] - 1; uv = np.c_[1 + (V[:, 0] + .3), V[:, 1] / 2]
    geo = noeud('Geometry', (1, b'corps\x00\x01Geometry', b'Mesh'), [
        noeud('Vertices', (vers_fbx(V).reshape(-1),)), noeud('PolygonVertexIndex', (P.reshape(-1),)),
        noeud('LayerElementUV', (0,), [noeud('UV', (uv.reshape(-1),)), noeud('UVIndex', (F.reshape(-1),))])])
    os_ = [noeud('Model', (100 + i, n.encode() + b'\x00\x01Model', b'LimbNode')) for i, n in enumerate(NOMS)]
    poses = []
    for i, p in enumerate(POINTS):
        M = np.eye(4); M[3, :3] = vers_fbx(p); poses.append(noeud('PoseNode', (), [noeud('Node', (100 + i,)), noeud('Matrix', (M.reshape(-1),))]))
    ecrit_fbx(chemin, [noeud('Objects', (), [geo, *os_, noeud('Pose', (2, b'p\x00\x01Pose', b'BindPose'), poses)])])


def test_pose_le_corps_sans_changer_la_topologie(tmp_path):
    V, F = sphere((.25, .85, .2), (0, .85, 0)); gabarit(tmp_path / 'g.fbx', V, F)
    lu = fbx_lire.lire(tmp_path / 'g.fbx')
    assert np.allclose(m.haut(lu['V']), V) and (lu['F'] == F).all() and np.allclose(m.haut(lu['articulations']['thigh_l']), POINTS[4])
    k = np.array([1.1, 1.03, 1.15]); W, G = sphere((.25, .85, .2), (0, .85, 0), 36)
    cible = {'V': W * k, 'F': G, 'yeux': [], 'articulations': {m.OS[n]: p * k for n, p in zip(NOMS, POINTS)}}
    r = m.exporte(cible, tmp_path / 's', [tmp_path / 'g.fbx'])
    assert list(r) == ['corps'] and r['corps']['sommets'] == len(V) and r['corps']['ecart_median_mm'] < 5
    lignes = (tmp_path / 's/mhc_corps.obj').read_text().splitlines()
    faces = [[int(x.split('/')[0]) - 1 for x in l.split()[1:]] for l in lignes if l.startswith('f ')]
    assert (np.array(faces) == F).all() and sum(l.startswith('v ') for l in lignes) == len(V)
    b = (tmp_path / 's/mhc_corps.glb').read_bytes(); g = json.loads(b[20:20 + struct.unpack_from('<I', b, 12)[0]])
    assert b[:4] == b'glTF' and len(b) == struct.unpack_from('<I', b, 8)[0] and g['accessors'][3]['count'] == F.size


def test_tete_reconnue_avec_ses_deux_yeux():
    peau = sphere((.1, .16, .11), (0, 1.55, 0)); yeux = [sphere((.012,) * 3, (s * .032, 1.57, .07), 12) for s in (1, -1)]
    V, F = assemble(peau, *yeux, sphere((.03, .008, .02), (0, 1.5, .06), 8))
    P, globes = m.parties({'V': vers_fbx(V), 'F': F})
    assert list(P) == ['tete'] and len(P['tete']) == len(peau[0])
    assert [np.sign(V[i, 0].mean()) for i in globes] == [1, -1]
    with pytest.raises(ValueError, match='globes'): m.parties({'V': vers_fbx(peau[0]), 'F': peau[1]})


def test_interieurs_reperes():
    V, F = sphere((.012,) * 3, (0, 0, 0), 12); i = np.arange(len(V))
    assert not m.caches(V, F, i).any() and m.caches(V, F[:, ::-1], i).mean() > .9


def test_sans_gabarit_message_clair(tmp_path):
    with pytest.raises(ValueError, match='aucun gabarit'): m.exporte({}, tmp_path / 's', [])


def test_reperes_des_levres_sur_une_bouche_synthetique():
    x = np.linspace(-.05, .05, 201); y = np.linspace(-.07, 0, 141); X, Y = np.meshgrid(x, y)
    large = np.clip(1 - (X / .025) ** 2, 0, None)                                   # les levres s'effacent aux commissures
    Z = .006 * large * (np.exp(-((Y + .027) / .004) ** 2) + np.exp(-((Y + .043) / .004) ** 2))
    V = np.c_[X.ravel(), Y.ravel(), Z.ravel()]; i = np.arange(len(V)).reshape(X.shape)
    a, b, c, d = i[:-1, :-1].ravel(), i[:-1, 1:].ravel(), i[1:, 1:].ravel(), i[1:, :-1].ravel()
    L = m.levres(V, np.r_[np.c_[a, b, c], np.c_[a, c, d]], np.array([0, 0, 0]))
    assert len(L) == 11 and np.allclose(L[:5, 1], -.035, atol=.001)                 # ligne de contact
    assert np.allclose(L[5:8, 1], -.027, atol=.001) and np.allclose(L[8:, 1], -.043, atol=.001)
    assert .018 < L[4, 0] <= .026 and np.isclose(L[0, 0], -L[4, 0], atol=.003)      # commissures


def test_reperes_des_paupieres_sur_une_ouverture_synthetique():
    x = np.linspace(-.04, .04, 161); y = np.linspace(-.025, .025, 101); X, Y = np.meshgrid(x, y)
    ouverture = (X / .015) ** 2 + (Y / .006) ** 2 < 1                                # la peau recule derriere le globe
    Z = np.where(ouverture, -.02, .025)
    V = np.c_[X.ravel(), Y.ravel(), Z.ravel()]; i = np.arange(len(V)).reshape(X.shape)
    a, b, c, d = i[:-1, :-1].ravel(), i[:-1, 1:].ravel(), i[1:, 1:].ravel(), i[1:, :-1].ravel()
    L = m.paupieres(V, np.r_[np.c_[a, b, c], np.c_[a, c, d]], np.array([0, 0, 0]), .02)
    assert len(L) == 8 and np.allclose(L[:2, 0], [-.015, .015], atol=.0012) and np.allclose(L[:2, 1], 0, atol=.001)
    assert np.allclose(L[[3, 6], 1], [.006, -.006], atol=.001) and (np.diff(L[2:5, 0]) > 0).all()
