"""Moteur des splats choisi des la creation de la tete, et fausses erreurs hors du journal."""
import importlib, pickle, sys, zipfile
from pathlib import Path
import pytest
RACINE = Path(__file__).resolve().parents[1]


@pytest.fixture
def at(monkeypatch, tmp_path):
    (tmp_path / 'FLAME/zips').mkdir(parents=True)
    with zipfile.ZipFile(tmp_path / 'FLAME/zips/FLAME_masks.zip', 'w') as z: z.writestr('masks.pkl', pickle.dumps({}))
    monkeypatch.setenv('ATELIER_RACINE', str(tmp_path)); monkeypatch.setenv('TETE_SORTIE', str(tmp_path)); monkeypatch.setattr(sys, 'path', [str(RACINE / 'tete'), *sys.path])
    locaux = {f.stem for f in (RACINE / 'tete').glob('*.py')}; avant = {k: sys.modules.pop(k) for k in locaux & set(sys.modules)}
    yield importlib.import_module('atelier')
    for k in locaux & set(sys.modules): del sys.modules[k]                         # les autres tests ont leur propre racine
    sys.modules.update(avant)


def test_ancien_reglage_repris(at):
    assert at.options({'avatar_photo': True})['splats_moteur'] == 'avatar'
    assert at.options({})['splats_moteur'] == 'non' and at.options({'avatar_photo': True, 'splats_moteur': 'facelift'})['splats_moteur'] == 'facelift'


def test_choix_verifie(at):
    assert at.valide({'splats_moteur': 'facelift'}) == {'splats_moteur': 'facelift'}
    with pytest.raises(ValueError): at.valide({'splats_moteur': 'rm'})
    assert at.valide(at.options({}))['splats_moteur'] == 'non'                      # ce que la page renvoie sans y toucher


def test_commande(at):
    c = lambda m: [getattr(x, 'name', x) for x in at.splats_choix.commande_creation(Path('t'), m)]
    assert c('facelift')[:3] == ['moteurs.py', 't', 'facelift'] and c('sapiens') == ['splats_choix.py', 't', 'sapiens']
    assert {m['cle'] for m in at.splats_choix.a_la_creation()} == set(at.splats_choix.A_LA_CREATION[1:])


def test_page_fermee_pas_dans_le_journal(at, monkeypatch):
    vus = []; monkeypatch.setattr(at.erreurs, 'note', lambda *a: vus.append(a))
    h = at.A.__new__(at.A); h.path = '/api/defaut'; h.command = 'GET'; h.local = lambda: True
    def coupe(*a, **k): raise ConnectionAbortedError(10053, 'x')
    h.envoie = coupe; h.do_GET(); assert not vus and h.close_connection


def test_favicon_sans_erreur(at, monkeypatch):
    vus = []; monkeypatch.setattr(at.erreurs, 'note', lambda *a: vus.append(a)); codes = []
    h = at.A.__new__(at.A); h.path = '/favicon.ico'; h.command = 'GET'; h.local = lambda: True; h.envoie = lambda c, *a: codes.append(c)
    h.do_GET(); assert codes == [200] and not vus


def test_reserve_windows(at):
    assert at.verif.reserve(lambda r: (70000, 60000)) == [] and at.verif.reserve(lambda r: (None, None)) == []
    assert '10 Go libres' in at.verif.reserve(lambda r: (70000, 10240))[0]


def test_un_seul_gros_modele_a_la_fois():
    for f in ('sapiens.py', 'cheveux_extrait.py'):
        s = (RACINE / 'tete' / f).read_text(encoding='utf-8'); assert s.index("charge('detourage')") < s.index('del mp_, mm; liberer()') < s.index("charge('seg')")
