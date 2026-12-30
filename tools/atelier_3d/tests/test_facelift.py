import sys
from pathlib import Path
import numpy as np
import pytest
sys.path.insert(0, str(Path(__file__).parents[1] / 'tete'))
import facelift_tete as F
import moteurs


def test_pose_en_bloc_retrouve_la_position_malgre_des_reperes_faux():
    g = np.random.default_rng(0); a = g.normal(size=(200, 3)); q = np.linalg.qr(g.normal(size=(3, 3)))[0]; q *= np.sign(np.linalg.det(q))
    b = .2 * a @ q.T + [.1, -.2, .6]; b[:40] += g.normal(size=(40, 3)) * .5
    s, Q, t, e, k = F.semblable_robuste(a, b)
    assert abs(s - .2) < 1e-6 and np.allclose(Q, q, atol=1e-6) and np.allclose(t, [.1, -.2, .6], atol=1e-6) and k.sum() >= 160
    with pytest.raises(ValueError): F.semblable_robuste(a[:20], b[:20])


def test_fond_blanc_ne_garde_que_la_personne_au_visage():
    m = np.zeros((60, 100), np.float32); m[10:50, 10:40] = 1; m[20:40, 70:90] = 1; im = np.zeros((60, 100, 3), np.uint8)
    r = F.fond_blanc(im, m, (25, 30)); assert not r[30, 25].any() and (r[30, 80] == 255).all() and (r[5, 5] == 255).all()
    with pytest.raises(ValueError): F.fond_blanc(im, m, (55, 30))


def test_etapes_cochees_et_caches_dans_son_dossier(tmp_path):
    C = lambda o, R=tmp_path: moteurs.commandes('facelift', moteurs.valeurs('facelift', o), 'e', 's', R)
    assert [x[0] for x in C({})] == ['detourage', 'facelift', 'pose sur la tete']
    assert [x[0] for x in C({'detourage': False, 'poser': False})] == ['facelift'] == [x[0] for x in C({}, None)]
    _, _, d, env = C({})[1]; assert all(Path(x).is_relative_to(d) for x in env.values())


def test_la_pose_publiee_disparait_quand_elle_est_decochee(tmp_path, monkeypatch):
    R = tmp_path / 'tete'; (R / 'splats').mkdir(parents=True); ecrit = ['tete_facelift.ply']
    code = "import sys,pathlib; pathlib.Path(sys.argv[1],sys.argv[2]).write_text('x')"
    monkeypatch.setattr(moteurs, 'manque', lambda m: []); monkeypatch.setattr(moteurs, 'config', lambda: {'installations': {}, 'presets': {}, 'historique_presets': {}})
    monkeypatch.setattr(moteurs, 'commandes', lambda m, v, e, s, tete=None: [('x', [sys.executable, '-c', code, str(s), ecrit[0]], tmp_path, {})])
    fiche = lambda: next(x for x in moteurs.externes(R) if x['cle'] == 'facelift')
    assert moteurs.lance(R, 'facelift', {})['cale_sur_la_tete'] and (R / 'splats/tete_facelift.ply').is_file() and fiche()['couche'] == 'splats FaceLift'
    ecrit[0] = 'gaussians.ply'
    assert not moteurs.lance(R, 'facelift', {})['cale_sur_la_tete'] and not (R / 'splats/tete_facelift.ply').exists() and fiche()['couche'] is None


def test_pose_pas_prise_par_l_arriere_de_la_tete():
    """un cinquieme des reperes lus sur l'arriere : la moyenne se trompait d'echelle, le plus grand groupe d'accord donne la bonne"""
    g = np.random.default_rng(3); a = np.c_[g.uniform(-.4, .4, (250, 2)), 2.2 + g.uniform(-.1, .1, 250)]; b = .2 * a + [0, 0, .8] + g.normal(0, .001, (250, 3)); a[:75, 2] += 1.1
    s, Q, t, e, k = F.semblable_robuste(a, b); assert abs(s - .2) < .005 and np.median(e[k]) < .003 and not k[:75].any()
    with pytest.raises(ValueError): F.semblable_robuste(a, g.uniform(-1, 1, (250, 3)))
