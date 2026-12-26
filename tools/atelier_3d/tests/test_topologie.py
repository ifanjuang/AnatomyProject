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


def test_pieces_des_yeux_ramenees_dans_le_repere_de_la_conversion(tmp_path):
    V = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], float); N = np.array([[0, 0, 1.]] * 3); R = np.array([[0, -1., 0], [1, 0, 0], [0, 0, 1]]); o = np.array([.1, .2, .3]); f = tmp_path / 'a.glb'
    M.ecrit_glb(f, V, N, np.array([[0, 1, 2]])); M.deplace_glb(f, o, R); b = f.read_bytes(); n = struct.unpack_from('<I', b, 12)[0]; J = json.loads(b[20:20 + n]); assert struct.unpack_from('<I', b, 8)[0] == len(b)
    a = J['accessors'][J['meshes'][0]['primitives'][0]['attributes']['POSITION']]; w = J['bufferViews'][a['bufferView']]; q = np.frombuffer(b, '<f4', 9, 28 + n + w.get('byteOffset', 0)).reshape(3, 3); assert np.allclose(q, V @ R.T + o, atol=1e-6) and np.allclose(a['max'], q.max(0))


def test_les_paupieres_gardent_leur_forme_sur_un_nuage():
    r = np.random.RandomState(0); u = r.normal(size=(300, 3)); u /= np.linalg.norm(u, axis=1, keepdims=True); a = u * .012 + [.03, 0, 0]; b = u * .012 - [.03, 0, 0]; peau = r.uniform(-.09, .09, (4000, 3)); X = np.concatenate([a, b, peau]); g = [np.arange(300), np.arange(300, 600)]; t = np.array([0, .002, .001]); Y = X + t; pres = np.linalg.norm(X - [.03, 0, 0], axis=1) < .018; pres[:600] = False; Y[pres] += r.normal(0, .002, (pres.sum(), 3))
    Z = M.garde_paupieres(X, Y, g); assert np.abs(Z[pres] - X[pres] - t).max() < 1e-6 and np.abs(Z[g[0]] - X[g[0]] - t).max() < 1e-6; loin = np.minimum(np.linalg.norm(X - [.03, 0, 0], axis=1), np.linalg.norm(X + [.03, 0, 0], axis=1)) > .033; assert np.allclose(Z[loin], Y[loin])


def test_rien_ne_traverse_l_oeil_ouvert():
    x, y = np.meshgrid(np.linspace(-.03, .03, 61), np.linspace(-.03, .03, 61)); r = .012; z = np.sqrt(np.maximum((r * 1.03) ** 2 - x ** 2 - y ** 2, 0)); V = np.stack([x, y, z], -1).reshape(-1, 3); q = np.arange(3721).reshape(61, 61); a, b, c, d = (k.ravel() for k in (q[:-1, :-1], q[:-1, 1:], q[1:, 1:], q[1:, :-1])); f = np.concatenate([np.stack([a, b, c], 1), np.stack([a, c, d], 1)])
    u = np.random.RandomState(0).normal(size=(600, 3)); globe = u / np.linalg.norm(u, axis=1, keepdims=True) * r; globe -= globe.mean(0); t = np.linspace(0, 2 * np.pi, 16, endpoint=False); L = np.stack([.009 * np.cos(t), .004 * np.sin(t), np.full(16, .008)], 1)
    W, (T, vide) = M.degage_yeux(V, f, [globe], [L]); G, _, Fg, _ = M.perce(W, W * 0 + [0, 0, 1.], f, W[:, :2], T, vide); assert vide[T].any() and not vide[T].all(); w = np.array([[a, b, 8 - a - b] for a in range(9) for b in range(9 - a)]) / 8; p = np.einsum('kv,nvd->nkd', w, G[Fg]).reshape(-1, 3); i, e = M.dans_contour(p[:, :2], L[:, :2]); assert len(W) == len(V) and not (i & (e > .0003) & (np.linalg.norm(p, axis=1) > r * .95)).any()


def test_chaque_correctif_a_sa_case_dans_la_page():
    import re
    js = (Path(M.__file__).parent / 'atelier.js').read_text(encoding='utf-8'); cases = re.findall(r"\['(\w+)', '", re.search(r'const TOPO_FIX = (.*)', js).group(1)); assert cases == ['traits', 'ombres', 'teintes', 'paupieres', 'larmes', 'cils', 'cou', 'regard', 'cote', 'implantation', 'proportions']
    for k in cases: assert M.options({})[k] is True and M.options({k: False})[k] is False


def test_les_deux_yeux_regardent_dans_la_meme_direction():
    r = np.random.RandomState(0); P = r.standard_normal((60, 3)); P = .012 * P / np.linalg.norm(P, axis=1, keepdims=True); P -= P.mean(0); z = {'left_eyeball': np.arange(60), 'right_eyeball': np.arange(60, 120)}; repos = np.r_[P + [.03, 0, 0], P - [.03, 0, 0]]
    def R(a, h): ca, sa, ch, sh = np.cos(a), np.sin(a), np.cos(h), np.sin(h); return np.array([[ca, 0, sa], [0, 1, 0], [-sa, 0, ca]]) @ np.array([[1, 0, 0], [0, ch, sh], [0, -sh, ch]])
    X = np.r_[P @ R(.1, .06).T + [.03, .002, 0], P @ R(-.1, .04).T - [.03, 0, 0]]; Y = M.regard_droit(X, repos, z.__getitem__); assert np.allclose(Y[:60].mean(0), X[:60].mean(0)) and np.allclose(Y[60:].mean(0), X[60:].mean(0))
    assert np.allclose(Y[:60] - Y[:60].mean(0), Y[60:] - Y[60:].mean(0), atol=1e-9) and np.allclose(Y[60:] - Y[60:].mean(0), P @ R(0, .05).T, atol=1e-4)


def test_le_fond_de_l_oeil_suit_le_globe_meme_sous_une_paupiere_epaisse():
    from cils import fond_lisse
    p = 1e-4; r = .012; y, x = np.mgrid[:240, :240]; q = np.hypot((x - 119.5) * p, (y - 119.5) * p); s = np.sqrt(np.maximum(r * r - q * q, 0)); z = s.copy(); z[:80] += .003; w = fond_lisse(z, np.array([-.012, -.012]), p, np.zeros(3), r); g = np.diff(w[:, 120])[50:190] / p
    assert abs(w[120, 120] - r) < 6e-5 and w[60, 120] - s[60, 120] < .00095 and np.diff(z[:, 120])[50:190].min() / p < -25 and np.abs(g).max() < 1.9


def test_une_ombre_d_un_seul_cote_s_efface_mais_pas_un_grain_de_beaute():
    import peau_calques as Q
    M.regle('metahuman'); M.COTE = 600; h = np.zeros((600, 600, 3), np.float32); h[200:300, 400:440] = -.2; h[100:110, 100:110] = -.2; h[400:480, 100:160] = h[400:480, 439:499] = -.2; t = Q.un_cote(h, np.ones((600, 600), np.float32), .2, M.miroir)
    assert t[250, 420] > .9 and t[105, 105] < .05 and t[440, 130] < .05 and t[440, 470] < .05


def boule(r=.1, n=40):
    a, b = np.meshgrid(np.linspace(.02, np.pi - .02, n), np.linspace(0, 2 * np.pi, 2 * n, endpoint=False), indexing='ij'); V = r * np.stack([np.sin(a) * np.sin(b), np.cos(a), np.sin(a) * np.cos(b)], -1).reshape(-1, 3); q = np.arange(2 * n * n).reshape(n, 2 * n); d = np.roll(q, -1, 1); x = [k.ravel() for k in (q[:-1], q[1:], d[1:], d[:-1])]
    return V, np.concatenate([np.stack([x[0], x[1], x[2]], 1), np.stack([x[0], x[2], x[3]], 1)])


def test_un_nuage_aplati_n_ecrase_plus_le_crane():
    X, F = boule(); g = lambda k: np.nonzero(np.linalg.norm(X - np.array([k * .03, .02, .09]), axis=1) < .012)[0]; cuir = (X[:, 1] > .05) | (X[:, 2] < 0)
    z = {'left_eyeball': g(1), 'right_eyeball': g(-1), 'lips': np.nonzero(np.linalg.norm(X - [0, -.05, .085], axis=1) < .02)[0], 'scalp': np.nonzero(cuir)[0], 'face': np.nonzero(~cuir)[0], 'eye_region': np.nonzero(np.abs(X[:, 1] - .02) < .03)[0]}
    V, f = boule(.1, 90); L = np.where((V[:, 1] > .05) | (V[:, 2] < 0), 0, 1); n = V / np.linalg.norm(V, axis=1, keepdims=True); W = V * np.where(L == 0, .86, 1.)[:, None]; s = {'V': W, 'N': n, 'F': f, 'L': L}
    e = lambda o: np.linalg.norm(M.crane(X, F, z.__getitem__, s, True, o)[0] - X, axis=1)[z['scalp']]; assert e(True).max() < .0045 and e(False).max() > .008


def test_un_nuage_deforme_d_un_cote_ne_recule_pas_un_seul_oeil():
    X, _ = boule(.08, 60); g = [np.nonzero(np.linalg.norm(X - np.array([k * .03, .02, .07]), axis=1) < .012)[0] for k in (1, -1)]; assert min(map(len, g)) > 5
    Y = X.copy(); Y[X[:, 0] > 0] += [.001, .002, -.006]; e = lambda o: np.ptp([(M.garde_paupieres(X, Y, g, ensemble=o)[q] - X[q]).mean(0)[2] for q in g]); assert e(False) > .005 and e(True) < 1e-9


def test_les_meches_suivent_le_crane_converti():
    import racines_cheveux as RC
    A, F = boule(); B = A * [.85, .9, .8]; idx = lambda k: np.nonzero(A[:, 1] > .02)[0] if k == 'scalp' else np.zeros(0, int); r = np.random.RandomState(0); u = r.normal(size=(300, 3)); u[:, 1] = np.abs(u[:, 1]) + 1; u /= np.linalg.norm(u, axis=1, keepdims=True); t = np.linspace(0, 1, 40)[None, :, None]; P = u[:, None] * (.1 + .02 * t) + [0, -.05, 0] * t; P = np.r_[P, P[:1] * 0 + [0, -.1, 0] + t * [0, -.05, 0]]
    Q, g, a = RC.recale(P, A, B, F, B, F, idx); L = lambda x: np.linalg.norm(np.diff(x, axis=1), axis=-1); assert not g[-1] and g[:-1].all() and a['racines_avant_mm'][0] > 8 and a['racines_apres_mm'][1] < 1 and a['points_dans_la_tete_pct'] < 1 and np.abs(L(Q) - L(P[g])).max() < 1e-6


def test_options_dans_leurs_limites():
    o = M.options({'grain': 9, 'relief': -1, 'front': False, 'inconnu': 1}); assert o == {'photos': True, 'agrandir': True, 'miroir': True, 'front': False, 'racines': True, 'pores': True, 'levres': True, 'taches': True, 'visage': True, 'sss': True, 'naturel': True, 'traits': True, 'ombres': True, 'teintes': True, 'paupieres': True, 'larmes': True, 'cils': True, 'cou': True, 'regard': True, 'cote': True, 'implantation': True, 'proportions': True, 'grain': 1., 'relief': 0.}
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


def test_cils_d_une_photo_de_cote_ecartes_mais_pas_les_taches_communes():
    import peau_calques as Q
    rnd = np.random.RandomState(0); a = np.full((400, 400, 3), 180., np.float32) + rnd.standard_normal((400, 400, 1)).astype(np.float32) * 2; a[300:312, 300:312] *= .6; b = a.copy()
    for k in range(4): b[90 + 12 * k:94 + 12 * k, 80:160] *= .3                                      # cils devant la peau, sur la photo de cote seulement
    m = Q.desaccord(np.log(a), np.log(b), np.ones((400, 400), bool), .1); assert m[92, 120] > .9 and m[306, 306] < .05 and m[200, 250] < .05


def test_albedo_prend_le_detail_des_photos_sans_leur_lumiere():
    import peau_calques as Q
    n = 600; A = np.full((n, n, 3), (200, 160, 140), np.float32); B = np.full((n, n, 3), (190, 120, 95), np.float32) * np.linspace(.6, 1.1, n, dtype=np.float32)[None, :, None]; B[100:106, 300:306] *= .7; B[400:440, 200:400] *= .25
    z = np.zeros((n, n), np.float32); at = {k: z.copy() for k in ('levres', 'sourcils', 'yeux', 'visage')}; at['visage'][:] = 1; at['sourcils'][380:460, 180:420] = 1; C = Q.teintes(A, B, np.ones((n, n), np.float32), at, .1)
    assert np.abs(C[250, 100] - A[0, 0]).max() < 12 and np.abs(C[250, 500] - A[0, 0]).max() < 12     # la lumiere de cote ne reste pas
    assert C[103, 303].mean() < .85 * C[103, 340].mean() and C[420, 300].mean() < 80 and np.abs(C[360, 300] - A[0, 0]).max() < 25      # la tache et le sourcil restent, sans halo autour


def test_cou_coupe_net():
    g = [(np.sin(p) * np.cos(t) * .1 * (1 if y > -.1 else 1.4), y, np.sin(p) * np.sin(t) * .1) for y, p in zip(np.linspace(.15, -.25, 21), np.r_[.05, np.full(20, np.pi / 2)]) for t in np.arange(24) * np.pi / 12]; V = np.array(g); F = np.array([f for i in range(20) for j in range(24) for f in ((i * 24 + j, i * 24 + (j + 1) % 24, i * 24 + j + 24), (i * 24 + (j + 1) % 24, i * 24 + (j + 1) % 24 + 24, i * 24 + j + 24))]); F = F[: -31]      # bas en dents de scie
    P, N, T, u = M.coupe_ronde(V, M.normales(V, F), F, V[:, :2].copy()); assert np.allclose(u, P[:, :2]) and np.allclose(np.linalg.norm(N, axis=1), 1); P, i = np.unique(np.round(P, 7), axis=0, return_inverse=True); T = i.reshape(-1)[T]; e = np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1); q, n = np.unique(e, axis=0, return_counts=True); b = np.unique(q[n == 1]); b = b[P[b, 1] < 0]
    r = np.linalg.norm(P[b] - np.r_[np.median(V[:, 0]), V[:, 1].max() - .12, np.median(V[:, 2])], axis=1); assert len(b) > 20 and np.ptp(r) < .004


def test_poche_de_paupiere_renvoyee_derriere_le_globe():
    rnd = np.random.RandomState(1); P = rnd.standard_normal((4000, 3)); P /= np.linalg.norm(P, axis=1, keepdims=True); P = P * .0137 + [.03, .02, 0]; t = np.arange(16) * np.pi / 8; L = np.c_[.03 + .012 * np.cos(t), .02 + .005 * np.sin(t), .0137 * np.sqrt(np.maximum(1 - (.012 * np.cos(t) / .0137) ** 2 - (.005 * np.sin(t) / .0137) ** 2, .05))]
    V = np.array([[.031, .021, .0138], [.030, .019, .0138], [.033, .02, .0137], [.03, .035, .01], [.03, .025, .0129]]); f = np.array([[0, 1, 2], [0, 3, 4]]); W, x = M.degage_yeux(V, f, [P], [L]); d = np.linalg.norm(W - [.03, .02, 0], axis=1)
    assert (d[:3] < .0112).all() and np.allclose(W[3], V[3]) and d[4] > .0137 and not x[1].all(1).any()
