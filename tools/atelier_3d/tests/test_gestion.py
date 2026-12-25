"""retrait, retour et effacement des moteurs : toujours sur un faux dossier"""
import os, sys
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tete')); import chemins, gestion, installe, moteurs


@pytest.fixture
def faux(tmp_path, monkeypatch):
    R = tmp_path / 'outils'; monkeypatch.setattr(chemins, 'RAC', R); monkeypatch.setattr(chemins, 'CH', {}); monkeypatch.setattr(installe, 'DEPOTS', {'gagavatar': ('a/b', 'c' * 40)})
    lieux = {m: R / m for m, M in moteurs.MOTEURS.items() if M['externe']}
    monkeypatch.setattr(moteurs, 'installation', lambda m: (lieux[m], lieux[m] / '.venv/Scripts/python.exe')); monkeypatch.setattr(moteurs, 'manque', lambda m: [])
    monkeypatch.setattr(installe, 'dossiers', lambda m: (None, None, None, lieux[m])); (lieux['gagavatar'] / 'poids').mkdir(parents=True); (lieux['gagavatar'] / 'poids/a.bin').write_bytes(b'x' * 50); return R, lieux


def test_retirer_restaurer_vider(faux):
    R, L = faux; assert gestion.etat('gagavatar')['retirable'] and gestion.taille('gagavatar') == (50, True)
    gestion.retirer('gagavatar'); E = gestion.etat('gagavatar'); assert not L['gagavatar'].exists() and E['etat'] == 'absent' and E['retire'] and not E['retirable'] and gestion.taille('gagavatar')[0] >= 50
    gestion.restaurer('gagavatar'); assert (L['gagavatar'] / 'poids/a.bin').read_bytes() == b'x' * 50 and not gestion.retires('gagavatar')
    gestion.retirer('gagavatar'); gestion.vider('gagavatar'); assert not gestion.retires('gagavatar') and not L['gagavatar'].exists()
    with pytest.raises(ValueError): gestion.restaurer('gagavatar')


def test_retour_refuse_si_la_place_est_prise(faux):
    R, L = faux; gestion.retirer('gagavatar'); L['gagavatar'].mkdir()
    with pytest.raises(ValueError): gestion.restaurer('gagavatar')
    assert gestion.retires('gagavatar')


def test_dossiers_partages_ou_dehors_proteges(faux, monkeypatch, tmp_path):
    R, L = faux; monkeypatch.setattr(chemins, 'CH', {'AUTRE': str(L['gagavatar'] / 'poids')}); assert 'AUTRE' in gestion.raison('gagavatar')
    with pytest.raises(ValueError): gestion.retirer('gagavatar')
    monkeypatch.setattr(chemins, 'CH', {}); vrai = L['lam']; L['lam'] = L['gagavatar'] / 'lam'; assert moteurs.MOTEURS['lam']['nom'] in gestion.raison('gagavatar'); L['lam'] = vrai
    L['gagavatar'] = tmp_path / 'ailleurs'; L['gagavatar'].mkdir(); assert gestion.raison('gagavatar') and L['gagavatar'].exists()


def test_fichier_verrouille_tout_revient(faux, monkeypatch):
    R, L = faux; vrai = os.rename
    def refuse(a, b):
        if '_moteurs_retires' in str(b): raise PermissionError(13, 'pris')
        return vrai(a, b)
    monkeypatch.setattr(gestion.os, 'rename', refuse)
    with pytest.raises(ValueError): gestion.retirer('gagavatar')
    assert (L['gagavatar'] / 'poids/a.bin').is_file() and not gestion.retires('gagavatar')


def test_version_en_ligne():
    class r: returncode = 0; stdout = 'd' * 40 + '\tHEAD\n'
    m = next(iter(installe.DEPOTS)); assert gestion.en_ligne(m, lambda *a, **k: r)['plus_recente']
    r.stdout = 'nimporte'
    with pytest.raises(ValueError): gestion.en_ligne(m, lambda *a, **k: r)
