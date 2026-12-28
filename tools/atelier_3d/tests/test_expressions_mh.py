"""Expressions GNM vers MetaHuman : lecture du rig et bords des paupieres, sur un rig fabrique. Aucun fichier Epic."""
import struct, sys
from pathlib import Path
import numpy as np, pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tete'))
pytest.importorskip('scipy')
import expressions_mh as m


def ecrit(f):
    """deux os (racine, machoire), un controle qui descend la machoire de 2, un correctif qui la pousse de 1 quand les deux controles sont a 1"""
    u2, u4 = lambda x: struct.pack('>H', x), lambda x: struct.pack('>I', x); a = lambda t, x: u4(len(x)) + np.asarray(x, '>' + t).tobytes(); s = lambda x: u4(len(x)) + x.encode(); L = lambda x: u4(len(x)) + b''.join(x); v3 = lambda P: b''.join(a('f4', np.reshape(P, (-1, 3))[:, k]) for k in range(3)); lod = a('u2', [0]) + L([a('u2', [0])])
    defn = lod * 4 + L([]) + L([s('CTRL_expressions.jawOpen'), s('CTRL_expressions.jawFwd')]) + L([s('racine'), s('machoire')]) + L([]) + L([]) + L([s('head_lod0_mesh')]) + a('u2', []) * 2 + a('u2', [0, 0]) + v3([[0, 0, 0], [0, 10, 0]]) + v3(np.zeros((2, 3)))
    cond = a('u2', []) * 2 + a('f4', []) * 4; bhvr = u2(1) + cond + a('u2', [2, 2]) + a('u2', [0, 1]) + a('f4', [1, 1]) + u2(18) + u2(3) + L([a('u2', [2]) + a('u2', [0, 2]) + a('u2', [10, 11]) + a('f4', [-2, 0, 0, 1]) + a('u2', [1])]) + a('u2', []) * 3
    peau = v3([[0, 0, 0], [0, 10, 1]]) + a('f4', [0]) * 2 + v3([[0, 0, 1]]) + a('u4', [0, 1]) * 3 + L([a('u4', [0, 1, 0])]) + u2(1) + L([a('f4', [1]) + a('u2', [0]), a('f4', [1]) + a('u2', [1])]) + L([]); geom = u4(1) + u4(len(peau)) + peau
    corps = {'defn': defn, 'bhvr': bhvr, 'geom': geom}; p = 3 + 4 + 4 + 16 * 3; t = b''
    for k, x in corps.items(): t += k.encode() + u2(1) + u2(1) + u4(p) + u4(len(x)); p += len(x)
    f.write_bytes(b'DNA' + u2(2) + u2(5) + u4(3) + t + b''.join(corps.values()))


def test_les_controles_bougent_les_points_avec_les_correctifs(tmp_path):
    f = tmp_path / 'x.dna'; ecrit(f); r = m.Rig(f); P = lambda c: r.points('head_lod0_mesh', np.array(c, float))
    assert np.allclose(P([0, 0]), [[0, 0, 0], [0, 10, 1]]) and np.allclose(P([1, 0]), [[0, 0, 0], [0, 8, 1]])
    assert np.allclose(P([1, 1])[1], [0, 8, 2]) and np.allclose(P([5, 0]), P([1, 0]))      # correctif, puis borne a 1


def test_bords_des_paupieres_lus_sur_le_clignement():
    x, y = np.meshgrid(np.linspace(-1.5, 1.5, 31), np.linspace(-1, 1, 21)); P = np.c_[x.ravel(), y.ravel(), np.ones(x.size)]; P = P[abs(P[:, 1]) > .35]; D = np.zeros_like(P); h = P[:, 1] > 0; D[h, 1] = -.8 * np.exp(-(P[h, 1] - .4) * 2)
    M = m.marges(P, D, np.zeros(3)); assert len(M) == 7 and all(abs(P[u, 1] - .4) < .11 and abs(P[v, 1] + .4) < .11 for u, v in M)


def test_semblable_retrouve_echelle_rotation_position():
    A = np.random.default_rng(0).normal(size=(9, 3)); Q = m.Ro.from_euler('xyz', [10, 20, 30], degrees=True).as_matrix(); s, R, t = m.semblable(A, 1.3 * A @ Q.T + [1, 2, 3]); assert abs(s - 1.3) < 1e-9 and np.allclose(R, Q) and np.allclose(t, [1, 2, 3])


def test_dit_ce_qui_manque(tmp_path):
    with pytest.raises(SystemExit, match='expressions GNM'): m.principal(tmp_path)
