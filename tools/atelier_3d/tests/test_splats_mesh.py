"""splats vers mesh : cameras, soudure des coutures et fichier GLB, sans carte graphique"""
import json, struct, sys
from pathlib import Path
import numpy as np
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tete')); import splats_mesh as M


def test_cameras_regardent_le_centre():
    c = np.array([.1, -.2, .8]); E, K = M.cameras(c, .25, 24, 512)
    for e in E: p = e[:3, :3] @ c + e[:3, 3]; assert np.allclose(p[:2], 0, atol=1e-9) and p[2] > .5 and np.isclose(np.linalg.det(e[:3, :3]), 1)


def test_soude_ne_double_que_les_coutures():
    V = np.eye(4, 3); F = np.array([[0, 1, 2], [2, 1, 3]]); u = np.array([[0, 0], [1, 0], [0, 1.], [1, 1.]]); assert len(M.soude(V, V, F, u[F])[0]) == 4
    c = u[F].copy(); c[1] += .5; v, _, t, f = M.soude(V, V, F, c); assert len(v) == 6 and np.allclose(v[f], V[F]) and np.allclose(t[f], c)


def test_glb_lisible(tmp_path):
    V = np.eye(3); f = tmp_path / 'a.glb'; M.ecrit_glb(f, V, V, V[:, :2], np.array([[0, 1, 2]]), b'\xff\xd8abc', 'a'); b = f.read_bytes(); n = struct.unpack('<I', b[12:16])[0]; J = json.loads(b[20:20 + n])
    assert struct.unpack('<4sII', b[:12]) == (b'glTF', 2, len(b)) and J['accessors'][3]['count'] == 3 and J['buffers'][0]['byteLength'] == len(b) - 28 - n


def test_etale_suit_la_grille():
    pytest.importorskip('cv2'); y, x = np.mgrid[:5, :9].astype(float); T = M.etale(np.stack([x, y], -1), 64); assert T.shape == (64, 64, 2) and np.all(np.diff(T[8, :, 0]) >= 0) and abs(T[32, 32, 0] - 4) < .15 and abs(T[32, 32, 1] - 2) < .1
