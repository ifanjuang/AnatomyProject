"""fusion et adaptation de deux nuages, sans carte graphique : la vue est simulee ; la page doit faire le meme calcul"""
import json, shutil, subprocess, sys
from pathlib import Path
import numpy as np, pytest
T = Path(__file__).resolve().parents[1] / 'tete'; sys.path.insert(0, str(T)); import splats_fusion as F
N_, K = 200, np.array([[400., 0, 100], [0, 400, 100], [0, 0, 1]])


def nuage(bosse, coul):
    y, x = np.mgrid[10:190, 10:190].reshape(2, -1).astype(float); z = .5 - bosse * np.exp(-((x - 100) ** 2 + (y - 100) ** 2) / 800); n = len(x)
    return {'P': np.stack([(x - 100) / 400 * z, (y - 100) / 400 * z, z], 1), 'c': np.full((n, 3), coul), 'o': np.ones(n), 's': np.full((n, 3), .001), 'q': np.tile([1., 0, 0, 0], (n, 1))}


def vue(N):
    p = np.rint(N['P'][:, :2] / N['P'][:, 2:] * 400 + 100).astype(int); c = np.zeros((N_, N_, 3)); z = np.zeros((N_, N_)); a = np.zeros((N_, N_)); c[p[:, 1], p[:, 0]] = N['c']; z[p[:, 1], p[:, 0]] = N['P'][:, 2]; a[p[:, 1], p[:, 0]] = 1; return c, z, a


def pret(b=.006, c=.6): y, x = np.mgrid[:N_, :N_]; return F.prepare(nuage(0, .4), nuage(b, c), 60. - np.maximum(np.abs(x - 100), np.abs(y - 100)), {z: np.full((N_, N_), float(z == 'nez')) for z in F.ZONES}, K, vue)[0]


def test_adapter_garde_les_points_et_prend_la_forme():
    S = pret(); R = F.applique(S, {'mode': 'adapter', 'couleur': 0}); P = S['base']['P']; m = np.hypot(*P[:, :2].T) < .01; loin = np.abs(P[:, 0]) > .1
    assert len(R['P']) == len(P) and .0025 < (P[m, 2] - R['P'][m, 2]).mean() < .0075 and np.allclose(R['P'][loin], P[loin]) and np.allclose(R['c'], .4)


def test_dose_nulle_ne_change_rien():
    S = pret(); R = F.applique(S, {'z_nez': 0, 'couleur': 0}); assert np.allclose(R['P'], S['base']['P']) and np.allclose(R['c'], .4)


def test_remplacer_met_le_visage_et_garde_le_tour():
    S = pret(0); R = F.applique(S, {'couleur': 0}); d = np.hypot(*R['P'][:, :2].T) < .02; assert np.allclose(R['c'][d], .6) and np.allclose(R['c'][np.abs(R['P'][:, 0]) > .1], .4)


def test_masque_peint():
    S = pret(0); gomme = np.zeros((50, 50), np.uint8); assert np.allclose(F.applique(S, {'couleur': 0}, gomme)['c'], .4) and np.allclose(F.degrade(S['base'], F.DEPART, np.full((50, 50), 128, np.uint8)), F.degrade(S['base'], F.DEPART, None))
    assert F.degrade(S['base'], {**F.DEPART, 'z_nez': 0}, np.full((50, 50), 255, np.uint8)).min() == 1


@pytest.mark.skipif(not shutil.which('node'), reason='node absent')
@pytest.mark.parametrize('mode', ['remplacer', 'adapter'])
def test_la_page_calcule_pareil(tmp_path, mode):
    S = pret(); o = {**F.DEPART, 'mode': mode, 'raccord_mm': 20, 'decalage_mm': 3, 'douceur': 40, 'relief': 70, 'couleur': 50, 'z_nez': 80}; m = np.random.default_rng(0).integers(0, 256, (40, 50)).astype(np.uint8)
    f = lambda t: np.concatenate([np.asarray(t[k], np.float32).reshape(len(t['P']), d)[::50] for k, d in F.CHAMPS], 1); A, B = f(S['base']), f(S['visage']); np.concatenate([A, B]).tofile(tmp_path / 'a.bin')
    (tmp_path / 'j.json').write_text(json.dumps({'n': len(A), 'champs': F.CHAMPS, 'o': o, 'm': {'l': 50, 'h': 40, 'd': m.ravel().tolist()}})); shutil.copy(T / 'fusion.js', tmp_path / 'fusion.mjs')
    (tmp_path / 't.mjs').write_text("import { table, point } from './fusion.mjs'; import fs from 'fs'; const j = JSON.parse(fs.readFileSync('j.json')), b = fs.readFileSync('a.bin'), a = new Float32Array(b.buffer.slice(b.byteOffset, b.byteOffset + b.length)), C = table(j.champs), r = []; for (let i = 0; i < a.length / C.n; i++) { const p = point(a, i * C.n, C, j.o, j.m, i < j.n, new Float32Array(8)); if (p[6] > .004) r.push(...p); } console.log(JSON.stringify(r));")
    J = np.array(json.loads(subprocess.run(['node', 't.mjs'], cwd=tmp_path, capture_output=True, text=True, check=True).stdout)).reshape(-1, 8); R = F.applique({k: {x: np.asarray(y, np.float32)[::50].astype(float) for x, y in t.items()} for k, t in S.items()}, o, m)
    assert len(J) == len(R['P']) and np.allclose(J[:, :3], R['P'], atol=1e-5) and np.allclose(J[:, 3:6], R['c'], atol=1e-4) and np.allclose(J[:, 6], R['o'], atol=1e-4)
