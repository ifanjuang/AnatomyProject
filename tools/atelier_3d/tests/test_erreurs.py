"""Verifications avant lancement, journal des erreurs, liberation de la memoire : sans GPU ni moteur."""
import json, sys
from pathlib import Path

TETE = Path(__file__).resolve().parents[1] / 'tete'
sys.path.insert(0, str(TETE))
import erreurs, memoire, moteurs, verif


def tete(tmp):
    R = tmp / 'essai'; (R / 'travail/9F-bake-uv-x').mkdir(parents=True); (R / 'reglages.json').write_text('{}', encoding='utf-8')
    (R / 'travail/9F-bake-uv-x/forme.json').write_text(json.dumps({'principale': 'p', 'vues': ['p']}), encoding='utf-8')
    return R


def test_toutes_les_raisons_d_un_coup(tmp_path, monkeypatch):
    monkeypatch.setattr(moteurs, 'installation', lambda m: (tmp_path / 'absent', tmp_path / 'absent/python'))
    r = verif.verifie(tete(tmp_path), 'uika', {'render_size': -5, 'motion_dir': str(tmp_path / 'rien'), 'save_video': False, 'save_frames': False, 'inconnu': 1}, lecture=lambda _: [])
    E = '\n'.join(r['erreurs'])
    assert 'Paramètre inconnu : inconnu' in E and 'Dépendance absente' in E and 'Aucune sortie demandée' in E and 'introuvable' in E and 'hors de' in E
    assert any('NVIDIA' in a for a in r['avertissements'])


def test_tete_absente_et_reglage_sans_effet(tmp_path):
    assert 'Personne inconnue' in verif.verifie(tmp_path / 'personne', 'sharp', lecture=lambda _: [])['erreurs'][0]
    R = tete(tmp_path)
    r = verif.verifie(R, 'sharp', {'caler': False, 'force_calage': 0.5}, lecture=lambda _: [['2000']])
    assert any('cam_tete.npz' in e for e in r['erreurs'])
    assert any('sans effet' in a for a in r['avertissements']) and any('faible' in a for a in r['avertissements'])
    assert verif.verifie(R, 'nimporte')['erreurs']


def test_journal_et_conseils(tmp_path):
    erreurs.note('erreur', 'uika (essai)', 'calcul en échec', 'torch.cuda.OutOfMemoryError: CUDA out of memory', dossier=tmp_path)
    erreurs.note('avertissement', 'lancement', 'peu de place', dossier=tmp_path)
    L = erreurs.recents(dossier=tmp_path)
    assert [e['niveau'] for e in L] == ['avertissement', 'erreur'] and 'Mémoire GPU' in L[1]['conseil']
    assert 'gsplat' in erreurs.conseil("ModuleNotFoundError: No module named 'gsplat'")


def test_liberation_ne_touche_que_l_atelier(monkeypatch):
    nos = next(iter(memoire.pythons_atelier()))
    lecture = lambda: [['999991', nos, '100'], ['999992', '/usr/bin/autre-logiciel', '200']]
    assert [p['atelier'] for p in memoire.processus(lecture)] == [True, False]
    tues = []; monkeypatch.setattr(memoire.os, 'kill', lambda p, s: tues.append(p)); monkeypatch.setattr(memoire.sys, 'platform', 'linux')
    faits = memoire.tue([999991, 999992, 1], lecture)
    assert tues == [999991] and sum('refusé' in f for f in faits) == 2
    assert 'non touché' in memoire.comfy_libere('http://exemple.invalid:8188')
