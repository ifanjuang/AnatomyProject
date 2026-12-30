"""Banc de comparaison sur des tetes synthetiques : reperes = pastilles de couleur, rendu CPU, sans MediaPipe ni GPU."""
import json, sys, warnings
from pathlib import Path
import numpy as np
import pytest
from PIL import Image

pytest.importorskip('cv2'); pytest.importorskip('scipy'); plyfile = pytest.importorskip('plyfile')
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tete'))
import banc
from scipy.spatial.transform import Rotation

# pastilles (repere MediaPipe -> x, y sur le visage, repere : x droite, y haut, z vers l'avant)
POINTS = {33: (-.55, .25), 133: (-.2, .25), 362: (.2, .25), 263: (.55, .25), 168: (0, .3), 6: (0, .12), 197: (0, -.02), 1: (0, -.2), 98: (-.2, -.27), 327: (.2, -.27),
          61: (-.3, -.55), 291: (.3, -.55), 152: (0, -1.02), 10: (0, .98), 67: (-.35, .9), 297: (.35, .9), 234: (-.82, .05), 454: (.82, .05), 172: (-.62, -.62), 397: (.62, -.62),
          127: (-.8, .35), 356: (.8, .35), 93: (-.78, -.22), 323: (.78, -.22)}
IDS = list(POINTS)


def profondeur(x, y):
    return np.sqrt(np.clip(1 - (x / 1.0) ** 2 - (y / 1.2) ** 2, 0, None)) * .8 + .28 * np.exp(-(x / .16) ** 2 - ((y + .18) / .22) ** 2)


def nuage(pts=POINTS, n=150):
    """demi-ellipsoide avec un nez, fermee par l'arriere, et une pastille par repere"""
    u = np.linspace(-1, 1, n * 2); x, y = np.meshgrid(u, u * 1.2); dedans = (x ** 2 + (y / 1.2) ** 2) <= 1; x, y = x[dedans], y[dedans]
    P = np.r_[np.c_[x, y, profondeur(x, y)], np.c_[x, y, -.6 * np.sqrt(np.clip(1 - x ** 2 - (y / 1.2) ** 2, 0, None))]]
    C = np.tile([.8, .6, .5], (len(P), 1)) * (1 + .12 * np.sin(9 * P[:, :1]) * np.sin(7 * P[:, 1:2]))
    for k, i in enumerate(IDS):
        q = np.array(pts[i]); m = (np.linalg.norm(P[:, :2] - q, axis=1) < .045) & (P[:, 2] >= 0); C[m] = [0, (k % 5 + 1) / 5, (k // 5) / 5]
    return P, C


def detecte(images):
    out = []
    for im in images:
        x = np.asarray(im, int); L = np.full((478, 2), np.nan); fond = x.sum(2) < 1
        for k, i in enumerate(IDS):
            m = (x[..., 0] < 3) & (abs(x[..., 1] - 51 * (k % 5 + 1)) < 3) & (abs(x[..., 2] - 51 * (k // 5)) < 3) & ~fond
            if m.sum() > 3: v, u = np.nonzero(m); L[i] = u.mean(), v.mean()
        out.append(L if sum(np.isfinite(L[i, 0]) for i in (33, 133, 362, 263, 1)) == 5 else None)
    return out


def ecrit_ply(p, P, C):
    """splats 3DGS standard"""
    n = len(P); noms = ['x', 'y', 'z', 'f_dc_0', 'f_dc_1', 'f_dc_2', 'opacity', 'scale_0', 'scale_1', 'scale_2', 'rot_0', 'rot_1', 'rot_2', 'rot_3']
    v = np.zeros(n, dtype=[(x, 'f4') for x in noms]); F = (C - .5) / .28209479177387814
    for k, x in enumerate('xyz'): v[x] = P[:, k]; v[f'f_dc_{k}'] = F[:, k]; v[f'scale_{k}'] = np.log(.008)
    v['opacity'] = 8; v['rot_0'] = 1
    plyfile.PlyData([plyfile.PlyElement.describe(v, 'vertex')]).write(str(p))


def deplace(P):
    """repere et unite quelconques, comme d'un moteur a l'autre"""
    return P @ Rotation.from_euler('xyz', [80, -140, 20], degrees=True).as_matrix().T * .013 + [3., -1, .5]


def temoin(tmp_path):
    P, C = nuage(); n = 800
    R = Rotation.from_euler('yx', [20, 5], degrees=True).as_matrix() @ np.diag([1., -1, -1]); t = np.array([0, 0, 14.]); K = np.array([[4000, 0, n / 2], [0, 4000, n / 2], [0, 0, 1.]])
    A = dict(P=P, c=C, s=np.full((len(P), 3), .008), o=np.ones(len(P)))
    rgb = banc.rendu_points(A, R, t, K, n)[0]; ph = (rgb * 255).astype(np.uint8)
    return ph, (n, n), detecte([ph])[0]


@pytest.fixture(autouse=True)
def _calme():
    with warnings.catch_warnings():
        warnings.simplefilter('ignore', RuntimeWarning); yield


def test_classe_la_bonne_tete_avant_la_deformee(tmp_path):
    photo, hw, Lw = temoin(tmp_path)
    P, C = nuage(); ecrit_ply(tmp_path / 'juste.ply', deplace(P), C)
    faux = dict(POINTS); faux.update({98: (-.36, -.27), 327: (.36, -.27), 61: (-.45, -.55), 291: (.45, -.55), 152: (0, -1.16)})
    P2, C2 = nuage(faux); ecrit_ply(tmp_path / 'deforme.ply', deplace(P2), C2)
    r = banc.juge([('deforme', tmp_path / 'deforme.ply'), ('juste', tmp_path / 'juste.ply'), ('vide', tmp_path / 'absent.ply')], photo, hw, Lw, tmp_path / 'b', detecte,
                  rendre=banc.rendu_points, n=640, hors=[dict(nom='video', echec='non comparable')])
    res = {x['nom']: x for x in r['resultats']}
    assert [x['nom'] for x in r['resultats']][:2] == ['juste', 'deforme']
    assert res['juste']['global_pct'] < 3 and res['deforme']['global_pct'] > res['juste']['global_pct']
    assert res['deforme']['largeurs']['nez'] > 1.4 > res['juste']['largeurs']['nez'] and res['deforme']['largeurs']['bouche'] > 1.25
    assert res['juste']['structure'] > res['deforme']['structure']
    assert 'echec' in res['vide'] and 'echec' in res['video'] and r['preuve_identite'] is False
    assert (tmp_path / 'b/planche.jpg').stat().st_size > 1000
    assert (tmp_path / 'b/aveugle.jpg').stat().st_size > 1000 and sorted(r['aveugle'].values()) == ['deforme', 'juste']
    assert json.loads((tmp_path / 'b/resultats.json').read_text(encoding='utf-8'))['resultats']


def test_visage_lu_a_l_envers_puis_redresse(tmp_path, monkeypatch):
    photo, hw, Lw = temoin(tmp_path); P, C = nuage(); ecrit_ply(tmp_path / 'juste.ply', deplace(P), C); vrai = banc.reperes_3d; vus = []
    def envers(A, d, r, n=640, tous=False):
        S = vrai(A, d, r, n, tous); assert tous and S; faux = S[0].copy(); faux[:, :] = np.nanmean(S[0], 0) - (S[0] - np.nanmean(S[0], 0)); vus.append(1); return [faux, S[0]]
    monkeypatch.setattr(banc, 'reperes_3d', envers)
    r = banc.juge([('juste', tmp_path / 'juste.ply')], photo, hw, Lw, tmp_path / 'b', detecte, rendre=banc.rendu_points, n=640)
    assert vus and r['resultats'][0]['global_pct'] < 3


def test_visage_trouve_devant_un_decor_lointain(tmp_path):
    P, C = nuage(); g = np.random.default_rng(0); k = len(P) // 9; loin = np.c_[g.uniform(-30, 30, (k, 2)), g.uniform(-90, -60, k)]
    ecrit_ply(tmp_path / 'scene.ply', np.r_[P, loin], np.r_[C, np.full((k, 3), C.mean())]); A = banc.charge(tmp_path / 'scene.ply')
    assert banc.reperes_3d(A, detecte, banc.rendu_points) is not None


def test_maillage_sans_couleur_note_sur_la_forme(tmp_path):
    (tmp_path / 'm.obj').write_text('v 0 0 0\nv 1 0 0\nv 0 1 0\nv 1 1 0\nf 1 2 4 3\n')
    A = banc.charge(tmp_path / 'm.obj')
    assert A['couleur'] is False and A['c'] is None and len(A['P']) > 1000
    assert banc.teintes(A, np.eye(3)).shape == A['P'].shape


def test_temoin_deja_utilise_refuse(tmp_path):
    src = tmp_path / 'face.jpg'; src.write_bytes(b'photo'); copie = tmp_path / 'autre_nom.jpg'; copie.write_bytes(b'photo')
    neuf = tmp_path / 'neuf.jpg'; neuf.write_bytes(b'neuve')
    (tmp_path / 'reglages.json').write_text(json.dumps({'vues': {'p1': str(src)}, 'photos': ['face.jpg']}), encoding='utf-8')
    for p in (src, copie):
        with pytest.raises(ValueError): banc.refuse_si_vu(tmp_path, p)
    banc.refuse_si_vu(tmp_path, neuf)


def test_actifs_et_moteurs_sans_3d(tmp_path):
    (tmp_path / 'splats').mkdir(); (tmp_path / 'splats/avatar_photo.ply').write_bytes(b'x')
    for m, f in (('facelift', 'gaussians.ply'), ('gagavatar', 'rendu.png')):
        d = tmp_path / 'splats/externe' / m / 'sortie'; d.mkdir(parents=True); (d / f).write_bytes(b'x')
        (d.parent / 'run.json').write_text(json.dumps({'etat': 'fini', 'valeurs': {}}), encoding='utf-8')
    noms = [n for n, _ in banc.actifs(tmp_path, tmp_path.name)]
    assert noms[0] == 'FlexAvatar (atelier)' and len(noms) == 2 and 'FaceLift' in noms[1]
    assert len(banc.muets(tmp_path)) == 1


def test_classement_a_l_aveugle(tmp_path):
    with pytest.raises(ValueError):
        banc.classe(tmp_path, ['A'])
    (tmp_path / 'banc').mkdir()
    (tmp_path / 'banc/dernier.json').write_text(json.dumps({'temoin': 't.jpg', 'aveugle': {'A': 'FaceLift', 'B': 'LAM'}}), encoding='utf-8')
    with pytest.raises(ValueError, match='chaque lettre'):
        banc.classe(tmp_path, ['A', 'A'])
    assert banc.classe(tmp_path, ['b', 'a'])['classement'] == ['LAM', 'FaceLift']
    assert banc.dernier(tmp_path)['classement'][0] == 'LAM'
    assert json.loads((tmp_path / 'banc/classements.jsonl').read_text(encoding='utf-8'))['temoin'] == 't.jpg'


def tete_lisse(n=120, creux=0.):
    """demi-ellipsoide en triangles ; creux : un rond enfonce d'un coup dans la joue, comme un interieur de bouche qui traverse"""
    x, y = np.meshgrid(np.linspace(-1, 1, n), np.linspace(-1.2, 1.2, n)); z = np.sqrt(np.clip(1.05 - x ** 2 - (y / 1.2) ** 2, 0, None)) * .8; z = z - creux * (np.hypot(x + .5, y + .15) < .2)
    V = np.stack([x, y, z], -1).reshape(-1, 3); i = np.arange(n * n).reshape(n, n); q = np.stack([i[:-1, :-1], i[:-1, 1:], i[1:, 1:], i[1:, :-1]], -1).reshape(-1, 4); q = q[(V[q, 2] > .05).all(1)]
    return V[np.r_[q[:, :3], q[:, [0, 2, 3]]]]


def vue(T, n=400):
    import banc_relief as BR
    R = np.diag([1., -1, -1]); t = np.array([0, 0, 14.]); K = np.array([[2000, 0, n / 2], [0, 2000, n / 2], [0, 0, 1.]]); z, a = BR.profondeur(T, R, t, K, n); L = np.full((478, 2), np.nan)
    for i, (x, y) in POINTS.items():
        d = 14 - profondeur(x, y); L[i] = 2000 * x / d + n / 2, -2000 * y / d + n / 2
    return z, a, K, L


def test_profondeur_exacte_d_un_maillage():
    z, a, K, L = vue(tete_lisse())
    assert abs(z[200, 200] - (14 - .8 * np.sqrt(1.05))) < .002 and a[200, 200] == 1 and a[5, 5] == 0 and z[5, 5] == 0


def test_surface_abimee_reperee():
    import banc_relief as BR
    note = lambda c: BR.sante(*vue(tete_lisse(creux=c)), banc.CONTOUR)
    assert note(0.) < BR.ABIME / 2 and note(.12) > BR.ABIME
    z, a, K, L = vue(tete_lisse()); a[175:225, 120:150] = 0                       # trou dans la joue
    assert BR.sante(z, a, K, L, banc.CONTOUR) > BR.ABIME


def test_relief_et_contour():
    import banc_relief as BR
    z, a, K, L = vue(tete_lisse()); N, m = BR.pentes(z, a, K); seg = np.where(a > 0, BR.PEAU, BR.FOND); iod = np.linalg.norm(L[[362, 263]].mean(0) - L[[33, 133]].mean(0)); tout = np.ones_like(m)
    assert BR.relief(z, a, K, N, seg)[0] < 1 and BR.contour(a, seg, iod, tout) < 1.5
    T = tete_lisse(); T[..., 2] *= 1.5; z2, a2, _, _ = vue(T); assert BR.relief(z2, a2, K, N, seg)[0] > 5                    # visage etire en profondeur
    assert BR.contour(np.roll(a, 12, 1), seg, iod, tout) > 5 and BR.contour(a, np.where(a > 0, BR.PEAU, 4), iod, tout) is None      # cheveux tout autour : pas de bord a juger
