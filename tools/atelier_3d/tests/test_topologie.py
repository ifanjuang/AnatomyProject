"""Topologies propres : outils de texture et de geometrie, sans modele ni photo."""
import json, struct, sys
from pathlib import Path
import numpy as np
import pytest
TETE = Path(__file__).resolve().parents[1] / 'tete'; sys.path[:0] = [str(TETE), str(TETE.parents[1] / 'head_body')]
cv2 = pytest.importorskip('cv2')
import topologie as M


@pytest.fixture(autouse=True)
def petit(monkeypatch):
    M.regle('mhr'); monkeypatch.setattr(M, 'COTE', 400); yield; M.regle('mhr')


def test_options_dans_leurs_limites():
    o = M.options({'grain': 9, 'relief': -1, 'front': False, 'inconnu': 1}); assert o == {'photos': True, 'agrandir': True, 'miroir': True, 'front': False, 'racines': True, 'pores': True, 'levres': True, 'taches': True, 'visage': True, 'sss': True, 'naturel': True, 'grain': 1., 'relief': 0.}
    with pytest.raises(ValueError, match='inconnue'): M.regle('autre')


@pytest.mark.parametrize('t, somme', [('mhr', .501954), ('metahuman', 1.)])
def test_miroir_suit_l_uv(t, somme):
    M.regle(t); M.COTE = 800; I = np.zeros((800, 800, 1), np.float32); u = .1; x = int(u / M.QUART * 800); I[5, x] = 1; assert abs(np.argmax(M.miroir(I)[5, :, 0]) - (somme - u) / M.QUART * 800) <= 1.5


def test_flou_et_couleur_etalee_gardent_un_canal():
    I = np.random.RandomState(0).rand(1100, 1000, 1).astype(np.float32); a = M.flou(I, 5); assert a.shape == I.shape and np.abs(a[..., 0] - cv2.GaussianBlur(I, (0, 0), 5)).max() < 1e-3 and M.flou(I, 30).shape == I.shape
    m = np.zeros((400, 400), np.float32); m[150:250, 150:250] = 1; J = np.full((400, 400, 1), 90., np.float32) * m[..., None]; assert np.abs(M.etend(J, m, 20) - 90).max() < 2


def test_filaments_prend_les_cheveux_pas_les_taches():
    I = np.full((400, 400, 3), 180., np.float32); cv2.line(I, (60, 60), (200, 150), (90, 80, 70), 3); cv2.circle(I, (300, 300), 5, (90, 80, 70), -1); f = M.filaments(I, np.ones((400, 400), bool)); assert f[105, 130] and not f[300, 300] and f.mean() < .02


def test_semblable_retrouve_la_pose():
    a = np.random.RandomState(1).rand(20, 3); c, s = np.cos(.4), np.sin(.4); Q = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]]); k, R, t = M.semblable(a, 1.3 * a @ Q.T + [1, 2, 3]); assert np.isclose(k, 1.3) and np.allclose(R, Q) and np.allclose(t, [1, 2, 3])


def test_glb_lisible(tmp_path):
    V = np.eye(3); M.ecrit_glb(tmp_path / 'a.glb', V, V, np.array([[0, 1, 2]]), np.zeros((3, 2)), {'baseColor': b'jpg', 'orm': b'x', 'normal': b'yy'}); b = (tmp_path / 'a.glb').read_bytes(); n = struct.unpack('<I', b[12:16])[0]; j = json.loads(b[20:20 + n])
    assert struct.unpack('<I', b[8:12])[0] == len(b) and j['accessors'][2]['type'] == 'VEC2' and {'baseColorTexture', 'metallicRoughnessTexture'} <= set(j['materials'][0]['pbrMetallicRoughness']) and j['buffers'][0]['byteLength'] == len(b) - 28 - n


def test_resultat_incomplet_ignore(tmp_path):
    (tmp_path / 'mhr.glb').write_bytes(b'x'); assert M.fichiers(tmp_path, 'mhr') == {}; (tmp_path / 'infos.json').write_text('{}'); assert set(M.fichiers(tmp_path, 'mhr')) == {'mesh', 'infos'}


def test_taches_separees_puis_remises():
    import peau_calques as Q
    r = np.random.RandomState(0); I = np.clip(np.full((400, 400, 3), (205., 165, 145), np.float32) + r.normal(0, 1, (400, 400, 1)), 0, 255).astype(np.float32); cv2.circle(I, (120, 120), 5, (120, 80, 60), -1); cv2.circle(I, (260, 200), 3, (150, 110, 90), -1); cv2.line(I, (40, 330), (360, 340), (110, 80, 60), 2)
    m, n = Q.trouve_taches(I, np.ones((400, 400), bool), .1); assert n == 2 and m[120, 120] > .9 and m[200, 260] > .9 and m[335, 200] < .1 and m[20, 380] == 0
    nu = Q.sans_taches(I, m); assert np.abs(nu[120, 120] - I[20, 20]).max() < 20 and np.allclose(nu[20, 380], I[20, 380])


def test_crane_sans_bord_net_et_cadre_du_visage():
    import peau_calques as Q
    C = 400; y, x = np.mgrid[:C, :C]; cuir = (y < 200).astype(np.float32); I = np.full((C, C, 3), (205., 165, 145), np.float32); s = np.zeros((C, C, 3), np.float32); s[..., 1] = -1; J = Q.crane(I, cuir, [40, 30, 25], s, .4, np.random.RandomState(0)); l = J.mean((1, 2)); assert l[:80].mean() < l[395] - 15 and np.abs(np.diff(cv2.GaussianBlur(l[:, None], (0, 0), 4)[:, 0])).max() < 3 and np.allclose(J[395], I[395], atol=1); assert np.allclose(Q.crane(I, cuir * 0, None, s, .4, np.random.RandomState(0)), I)
    z = np.zeros((C, C), np.float32); at = {k: z.copy() for k in ('yeux', 'sourcils', 'nez', 'levres')}; at['nez'][190:210, 190:210] = 1; at['yeux'][150:170, 140:260] = 1; at['yeux'][:20, :20] = 1; a, b, n = Q.cadre(at); assert a > 100 and b > 100 and 120 <= n < 200; assert Q.cadre({k: z for k in at}) is None      # le globe range dans le coin ne compte pas


def test_tuile_de_pores_sans_couture_et_cavites():
    import export_peau as E
    h = E.tuile(256, 5.); d = np.abs(np.diff(h, axis=1)).mean(); assert np.abs(h[:, 0] - h[:, -1]).mean() < 1.6 * d and np.abs(h[0] - h[-1]).mean() < 1.6 * d and .01 < h.std() < .05
    r = np.zeros((400, 400), np.float32); r[200, 100:300] = -.05; c = E.cavite(r, np.ones_like(r), .1, M.flou); assert c[200, 200] < .7 < c[50, 50]
    z = np.zeros((2, 2), np.float32); at = {k: z for k in ('levres', 'cuir', 'oreilles')}; assert E.diffusion(z + 3, at).min() > E.diffusion(z + 30, at).max() + .3


def test_textures_metahuman(tmp_path):
    import export_peau as E
    from concurrent.futures import ThreadPoolExecutor
    e = ThreadPoolExecutor(2); u = np.zeros((64, 64), np.float32); n = np.dstack([u + .6, u + .3, u + .74]); E.ecrit_metahuman(tmp_path, n, u, u + 1, np.full((64, 64), 110, np.uint8), np.full((64, 64), 90, np.uint8), u + .2, u + .5, e); e.shutdown(); L = lambda k: cv2.imread(str(tmp_path / f'mh_{k}.png'), -1)
    b, g, r = L('normal')[0, 0]; assert r > 200 and b > 210 and g < 100      # vert inverse pour Unreal
    assert L('srmf')[0, 0].tolist() == [0, 110, 90, 51] and L('scatter').shape == (512, 512) and L('pores_normal').shape == (1024, 1024, 3)


def test_reperes_mhr_livres():
    r = json.loads((TETE / 'mhr_reperes.json').read_text()); assert len(r) > 80 and all(len(t) == 3 and abs(sum(w) - 1) < .01 for t, w in r.values())


def test_relief_fin_a_la_bonne_echelle():
    import relief_peau as P
    C = 400; y, x = np.mgrid[:C, :C].astype(np.float32); pas = np.full((C, C), .1, np.float32); px, py = (x - 200) * .1, (200 - y) * .1      # 40 mm de large
    lev = ((np.abs(px) < 14) & (np.abs(py) < 6)).astype(np.float32); z = np.zeros((C, C), np.float32); at = {'visage': np.ones((C, C), np.float32), 'yeux': z, 'levres': lev, 'nez': z, 'sourcils': z, 'px': px, 'py': py, 'pz': z}; X = np.linspace(-15, 15, 9); L = lambda h: np.stack([X, h * (1 - (X / 15) ** 2)], 1); B = {'haut': L(6), 'bas': L(-6), 'dedans_haut': L(.3), 'dedans_bas': L(-.3)}
    f = lambda o: P.relief(at, pas, None, {'relief': .5, 'pores': True, 'levres': True, **o}, B, np.array([[-30., 35, 0], [30, 35, 0]]), np.random.RandomState(0), M.flou); h, v = f({}); s, _ = f({'pores': False, 'levres': False})
    peau, l = (np.abs(px) > 16), (np.abs(px) < 10) & (np.abs(py) > 1.5) & (np.abs(py) < 4)
    assert h[peau].min() < -.03 and s[peau].std() < h[peau].std() and h[l].min() < -.08 and np.abs(h).max() <= P.AMPLITUDE and v[l].mean() > .4 > v[peau].mean() and np.abs(f({'relief': 0.})[0]).max() == 0
    assert np.gradient(h, axis=1)[l].std() > 1.3 * np.gradient(h, axis=0)[l].std()      # les plis des levres sont verticaux
    d = P.deplacement(np.array([-.5, 0, .5])); assert d.dtype == np.uint16 and d[0] == 0 and abs(int(d[1]) - 32768) <= 1 and d[2] == 65535


def test_volume_des_normales_retrouve_une_bosse():
    import relief_peau as P
    C = 400; y, x = np.mgrid[:C, :C]; pas = np.full((C, C), .1, np.float32); h = (.1 * np.exp(-((x - 200) ** 2 + (y - 200) ** 2) / (2 * 8 ** 2))).astype(np.float32); gx, gy = P.pentes(h, pas); n = np.dstack([-gx, gy, np.ones_like(h)]); n /= np.linalg.norm(n, axis=-1, keepdims=True); r = P.volume_normales(n, pas, M.flou); assert .07 < r[200, 200] - r[20, 20] < .12


def test_sens_des_poils_tangent_et_sans_poil_sur_les_levres():
    import relief_peau as P
    a = np.random.RandomState(0).randn(4000, 3); N = a / np.linalg.norm(a, axis=1, keepdims=True); V = N * [.075, .11, .095]; N = N / [.075, .11, .095]; N /= np.linalg.norm(N, axis=1, keepdims=True); y, z = V[:, 1], V[:, 2]      # une tete ovale
    Z = {'scalp': y > .05, 'nose': (z > .09) & (abs(y) < .01), 'face': (z > .02) & (y < .05), 'forehead': (z > .05) & (y > .03) & (y < .05), 'neck': y < -.08, 'lips': (z > .07) & (abs(y + .03) < .008), 'left_eyeball': np.arange(4000) < 0, 'right_eyeball': np.arange(4000) < 0}; zones = lambda k: np.flatnonzero(Z[k]); sourcils = np.array([[x, .03, .085] for x in (-.05, -.04, -.03, -.02, -.01, .01, .02, .03, .04, .05)])
    S, d = P.sens_poils(V, N, zones, lambda X, i: sourcils); assert np.abs((S * N).sum(1)).max() < 1e-6 and d[Z['lips']].max() == 0 and d[Z['scalp'] & (z < 0)].min() > .5
    b = Z['scalp'] & (z > .05); assert S[b, 2].mean() > 0 and S[Z['neck'] & (abs(N[:, 1]) < .8), 1].mean() < 0      # du dessus du crane vers le front ; le cou vers le bas
