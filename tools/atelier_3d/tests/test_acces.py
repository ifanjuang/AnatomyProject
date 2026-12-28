"""Les serveurs locaux refusent une page web exterieure : nom d'hote detourne (DNS rebinding) ou requete croisee."""
import http.client, json, os, pickle, socket, subprocess, sys, time, zipfile
from pathlib import Path
import pytest

TETE = Path(__file__).resolve().parents[1] / 'tete'


def port_libre():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def requete(port, chemin, methode='GET', **entetes):
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
    try:
        c.request(methode, chemin, body=b'{}' if methode == 'POST' else None, headers=entetes)
        return c.getresponse().status
    finally:
        c.close()


@pytest.fixture(params=['studio_serveur.py', 'atelier.py', 'serveur_local.py'])
def serveur(request, tmp_path):
    # le studio lit les zones FLAME au demarrage : une archive vide suffit ici
    (tmp_path / 'FLAME' / 'zips').mkdir(parents=True)
    with zipfile.ZipFile(tmp_path / 'FLAME' / 'zips' / 'FLAME_masks.zip', 'w') as z:
        z.writestr('masks.pkl', pickle.dumps({}))
    (tmp_path / 'index.html').write_text('<p>essai</p>', encoding='utf-8')
    port = port_libre()
    args = [str(tmp_path), str(port)] if request.param == 'serveur_local.py' else [str(port)]
    env = dict(os.environ, ATELIER_RACINE=str(tmp_path), TETE_SORTIE=str(tmp_path))
    p = subprocess.Popen([sys.executable, str(TETE / request.param), *args], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        fin = time.time() + 30
        while True:
            if p.poll() is not None:
                pytest.fail(p.stderr.read().decode(errors='replace')[-800:])
            try:
                socket.create_connection(('127.0.0.1', port), timeout=1).close()
                break
            except OSError:
                assert time.time() < fin, 'serveur muet'
                time.sleep(.1)
        yield request.param, port
    finally:
        p.kill()
        p.wait()


def test_page_locale_acceptee(serveur):
    nom, port = serveur
    page = '/' if nom == 'serveur_local.py' else '/api/version'      # les serveurs de calcul n'ont plus de page : React est la seule interface
    assert requete(port, page) == 200
    assert requete(port, page, Host=f'localhost:{port}', Origin=f'http://localhost:{port}') == 200


@pytest.mark.parametrize('entetes', [{'Host': 'exemple.test'}, {'Origin': 'http://exemple.test'}, {'Origin': 'null'}])
def test_page_exterieure_refusee(serveur, entetes):
    nom, port = serveur
    assert requete(port, '/', **entetes) == 403
    if nom != 'serveur_local.py':  # lecture seule : pas de POST
        assert requete(port, '/api/export/essai', 'POST', **entetes) == 403


def test_tete_incomplete_message_clair_sans_plantage(serveur, tmp_path):
    """tete ancienne ou calcul interrompu : refus explique (400), pas une erreur du serveur ; carte facultative absente : 404"""
    nom, port = serveur
    if nom == 'serveur_local.py': return
    (tmp_path / 'vieille' / 'travail').mkdir(parents=True); (tmp_path / 'vieille' / 'reglages.json').write_text('{}', encoding='utf-8')
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=10); c.request('GET', '/api/tete/vieille'); r = c.getresponse()
    assert r.status == 400 and 'Photos' in json.loads(r.read())['erreur']
    if not (TETE / 'grain_peau.png').exists(): assert requete(port, '/grain_peau.png') == 404


def test_eau_et_image_fournie(serveur, tmp_path):
    """la carte d'eau est servie (fabriquee si besoin) ; une image de matiere est rangee avec la tete, une tete inconnue est refusee"""
    import base64, io; from PIL import Image
    nom, port = serveur
    if nom != 'serveur_local.py': assert requete(port, '/eau.png') == 200
    if nom != 'atelier.py': return
    (tmp_path / 'essai' / 'textures').mkdir(parents=True); b = io.BytesIO(); Image.new('L', (8, 8), 90).save(b, 'PNG'); im = 'data:image/png;base64,' + base64.b64encode(b.getvalue()).decode()
    def envoie(t): c = http.client.HTTPConnection('127.0.0.1', port, timeout=10); c.request('POST', f'/api/matiere/{t}', body=json.dumps({'carte': 'peau.roughness', 'image': im}), headers={'Content-Type': 'application/json'}); r = c.getresponse(); return r.status, json.loads(r.read())
    st, r = envoie('essai'); assert st == 200 and (tmp_path / 'essai/textures/perso/peau_roughness.png').exists() and requete(port, r['url']) == 200
    assert envoie('inconnue')[0] == 400


@pytest.mark.parametrize('serveur', ['atelier.py'], indirect=True)
def test_topologie_servie(serveur, tmp_path):
    _, port = serveur; D = tmp_path / 'sujet/topologie/mhr'; D.mkdir(parents=True); (D / 'mhr.glb').write_bytes(b'glTF')
    assert requete(port, '/tetes/sujet/topologie/mhr/mhr.glb') == 200 and requete(port, '/tetes/sujet/topologie/autre/mhr.glb') == 404 and requete(port, '/tetes/sujet/topologie/mhr/..%2F..%2F..%2Findex.html') == 404
