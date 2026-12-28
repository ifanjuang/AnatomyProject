"""Cheveux et iris ajoutes a une tete : demandes controlees, coiffure existante remise en place."""
import sys
from pathlib import Path
import pytest
pytest.importorskip('numpy')
sys.path.insert(0, str(Path(__file__).parents[1] / 'tete'))
import details_tete as d


def test_demandes():
    assert d.valide(dict(quoi='cheveux', source='photo')) == ('cheveux_photo', ['cheveux', 'photo'])
    assert d.valide(dict(quoi='iris', iris='3', couleur='iris', pupille=.38)) == ('iris_3_iris_38', ['iris', '3', 'iris', '0.38'])
    assert d.valide(dict(quoi='abc', source='00390', reglages=dict(longueur=999)))[1][2].count('"longueur": 150')
    for j in (dict(quoi='cheveux', source='../x'), dict(quoi='iris', iris='9'), dict(quoi='autre')):
        with pytest.raises(ValueError): d.valide(j)


@pytest.mark.parametrize('echec', (False, True))
def test_coiffure_deja_la_remise(tmp_path, monkeypatch, echec):
    c = tmp_path / 'cheveux'; O = tmp_path / 'details/x'; c.mkdir(); O.mkdir(parents=True); (c / 'meches.glb').write_text('ancienne')
    def lance(*a, **k):
        (c / 'meches.glb').unlink()
        if echec: return 1, 'panne'
        [(c / f).write_text('neuve') for f in ('meches.glb', 'meches.npz', 'meches.json')]; return 0, ''
    monkeypatch.setattr(d, 'lance', lance)
    if echec:
        with pytest.raises(SystemExit): d.cheveux(tmp_path, O, 'photo')
    else: d.cheveux(tmp_path, O, 'photo'); assert (O / 'meches.glb').read_text() == 'neuve'
    assert [p.name for p in c.iterdir()] == ['meches.glb'] and (c / 'meches.glb').read_text() == 'ancienne'
