"""Diagnostic du poste : sans GPU ni moteur installé, et essai d'un moteur factice."""
import json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tete'))
import diagnostic, moteurs


def test_poste_nu_tous_les_moteurs_et_rapport(tmp_path, monkeypatch):
    monkeypatch.setattr(diagnostic, 'smi', lambda champs: [])
    monkeypatch.setattr(moteurs, 'manque', lambda m: ['dossier absent'])
    diagnostic.main(['--sortie', str(tmp_path)])
    j = json.loads((tmp_path / 'rapport.json').read_text(encoding='utf-8'))
    externes = [m for m, M in moteurs.MOTEURS.items() if M['externe']]
    assert [x['cle'] for x in j['poste']['moteurs']] == externes and {x['etat'] for x in j['poste']['moteurs']} == {'non installé'}
    md = (tmp_path / 'rapport.md').read_text(encoding='utf-8')
    assert 'aucun vu par nvidia-smi' in md and 'FaceLift' in md


def test_moteur_present_script_absent_puis_pret(tmp_path, monkeypatch):
    monkeypatch.setattr(moteurs, 'installation', lambda m: (tmp_path, Path(sys.executable)))
    monkeypatch.setattr(moteurs, 'manque', lambda m: [])
    monkeypatch.setattr(diagnostic, 'sonde_python', lambda py: {'python': '3', 'torch': '2', 'cuda': True})
    x = diagnostic.moteur('facelift', moteurs)
    assert x['etat'] == 'incomplet' and 'inference.py' in x['manque'][0]
    (tmp_path / 'inference.py').write_text('')
    assert diagnostic.moteur('facelift', moteurs)['etat'] == 'prêt à essayer'
    assert diagnostic.moteur('uika', moteurs)['etat'] != 'à régler'          # sans mouvement, UIKA donne sa tête au repos


def test_sonde_et_mesure(tmp_path):
    assert 'absent' in diagnostic.sonde_python(tmp_path / 'python')
    assert diagnostic.sonde_python(sys.executable)['python'] == sys.version.split()[0]
    vus = iter([1000, 1000, 9000])
    lecture = lambda: [[str(next(vus, 4000))]]
    r = diagnostic.mesure([sys.executable, '-c', 'import time; time.sleep(.4); print("fin"); raise SystemExit(3)'], pas=.05, lecture=lecture)
    assert r['code'] == 3 and r['pic_gpu_mo'] == 8000 and r['fin_du_journal'] == ['fin'] and r['secondes'] >= .3
    (tmp_path / 'a.ply').write_bytes(b'x' * 2_000_000)
    assert diagnostic.fichiers(tmp_path)['.ply'] == {'nombre': 1, 'mo': 2.0}
