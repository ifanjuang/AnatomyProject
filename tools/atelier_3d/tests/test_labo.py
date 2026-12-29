"""labo : mesures, recette livree et isolement d'un fix ecrit a la demande ; sans carte graphique, vue simulee de test_fusion.py"""
import sys
from pathlib import Path
import numpy as np, pytest
sys.path.insert(0, str(Path(__file__).parent)); from test_fusion import K, N_, nuage, vue
import labo, labo_isole as I, splats_pile as P
NUL = 'def corrige(N, S, r):\n    return N\n'


def scene():
    y, x = np.mgrid[:N_, :N_]; zone = np.full((N_, N_), P.AVANT.index('cheek')); zone[np.hypot(x - 100, y - 100) < 25] = P.AVANT.index('nose')
    return {'zone': zone, 'lab': zone + 100 * (x >= 100), 'K': K, 'vue': vue, 'px_mm': .8, 'photo': None, 'o': np.array([0, 0, .5]), 'R': np.array([[1., 0, 0], [0, -1, 0], [0, 0, -1]]), 'guide': vue(nuage(.02, .4))[1].astype(float)}


def lance(tmp, code, N=None, **r): return labo.isole(N or nuage(.04, .4), scene(), {'code': code, 'reglages': r, 'zones': ['nose'], 'titre': 'x'}, tmp)


def test_un_nez_trop_long_est_vu_puis_corrige_sans_toucher_la_face(tmp_path):
    S, N, f = scene(), nuage(.04, .4), labo.valide({'recette': 'relief', 'zones': ['nose', 'lips']}); A = labo.mesures(N, S); M = lance(tmp_path, f['code'], N); B = labo.mesures(M, S)
    assert A['nose_mm'] > A['nose_expected_mm'] + 6 and 'nose' in [d['zone'] for d in labo.defauts(A)] and abs(B['nose_mm'] - B['nose_expected_mm']) < 4 and labo.avis(A, B, f['zones'])['verdict'] == 'better'
    uv = lambda n: n['P'][:, :2] / n['P'][:, 2:]; assert np.allclose(uv(M), uv(N), atol=1e-4) and not list(tmp_path.glob('isole_*'))


def test_visage_etire_ramene_par_un_seul_nombre(tmp_path):
    S, N = scene(), nuage(.02, .4); z = N['P'][:, 2]; k = (.4 + (z - .4) * 1.5) / z; E = {**N, 'P': N['P'] * k[:, None], 's': N['s'] * k[:, None]}; f = labo.valide({'recette': 'profondeur'}); A = labo.mesures(E, S); M = lance(tmp_path, f['code'], E); B = labo.mesures(M, S)
    assert 1.4 < A['depth_stretch'] < 1.6 and labo.defauts(A)[0]['try'] == ['recette_profondeur'] and .95 < B['depth_stretch'] < 1.05 and labo.avis(A, B, f['zones'])['gains']
    uv = lambda n: n['P'][:, :2] / n['P'][:, 2:]; assert np.allclose(uv(M), uv(E), atol=1e-6)
    with pytest.raises(ValueError, match='sans objet : nothing to correct'): lance(tmp_path, f['code'], N)


def test_un_nez_juste_est_laisse_tel_quel(tmp_path):
    with pytest.raises(ValueError, match='sans objet : nothing to correct'): lance(tmp_path, labo.valide({'recette': 'relief'})['code'], nuage(.021, .4))


@pytest.mark.parametrize('code', ['import os\n' + NUL, 'from numpy import load\n' + NUL, 'def corrige(N, S, r):\n    open("x")\n    return N\n', 'def corrige(N, S, r):\n    return ().__class__\n', 'import numpy as np\ndef corrige(N, S, r):\n    np.lib.format\n    return N\n', 'def corrige(N, S, r):\n    match 1:\n        case int(__class__=c): return c\n', 'x = 1\n', 'def corrige(\n'])
def test_code_refuse_a_la_lecture(code):
    with pytest.raises(ValueError): I.relit(code)


def test_fichiers_et_programmes_refuses_meme_si_la_lecture_est_passee(tmp_path):
    import subprocess
    for x in ("open('f', 'w')", "__import__('subprocess').run(['x'])", "__import__('socket').socket()", "__import__('os').remove('f')"):
        p = subprocess.run([sys.executable, '-c', f'import sys, subprocess, socket, os; sys.path.insert(0, {str(Path(I.__file__).parent)!r}); import labo_isole; labo_isole.ferme(); {x}'], capture_output=True, text=True, cwd=tmp_path); assert p.returncode and 'PermissionError' in p.stderr, (x, p.stderr[-300:])
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize('corps, mot', [('return {**N, "P": N["P"] * float("nan")}', 'invalides'), ('return {k: v[:10] for k, v in N.items()}', 'nombre'), ('return 3', 'corrige doit'), ('raise ValueError("trop sombre")', 'trop sombre'), ('return N["absent"]', 'KeyError')])
def test_resultat_inutilisable(tmp_path, corps, mot):
    with pytest.raises(ValueError, match=mot): lance(tmp_path, f'def corrige(N, S, r):\n    {corps}\n')


def test_trop_long(tmp_path, monkeypatch):
    monkeypatch.setattr(labo, 'DUREE', 6)
    with pytest.raises(ValueError, match='arrêté'): lance(tmp_path, 'def corrige(N, S, r):\n    while True: pass\n')


def test_photo_de_cote_refusee(tmp_path, monkeypatch):
    a = np.radians(35); S = scene(); S['R'] = S['R'] @ np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]]); monkeypatch.setattr(sys.modules[__name__], 'scene', lambda: S)
    with pytest.raises(ValueError, match='sans objet : .*35 degrees'): lance(tmp_path, labo.valide({'recette': 'relief'})['code'])


def test_avis_et_demande():
    m = lambda c, d: {'zones': {'nose': {'depth_error_mm': d, 'empty_pct': 0}, 'cheek': {'colour_255': c, 'empty_pct': 0}}}
    assert [labo.avis(m(5, 9), m(c, d), ['nose'])['verdict'] for c, d in ((5, 2), (12, 2), (12, 9), (5, 9))] == ['better', 'mixed', 'worse', 'no clear change']
    for f in ({'recette': '../x'}, {'code': NUL, 'reglages': {'a': 'b'}}, {}, 3):
        with pytest.raises(ValueError): labo.valide(f)
    assert labo.valide({'code': NUL, 'titre': 'a<b>/c'})['titre'] == 'abc'
