"""Test navigateur : commandes de l'etape Visage, memoire et journal des erreurs. La vue 3D (bibliotheques locales, absentes
ici) est remplacee par un bouchon : on verifie les panneaux, pas le rendu. Ignore si Playwright n'est pas installe."""
import io, json, os, pickle, socket, subprocess, sys, time, urllib.request, zipfile
from pathlib import Path
import numpy as np
import pytest

sync_api = pytest.importorskip('playwright.sync_api')
TETE = Path(__file__).resolve().parents[1] / 'tete'

BOUCHON = """
;window.__panneau = (niveau) => {
  const faux = { expr: () => ({ morphs: [{ nom: 'mix sapiens nez', groupe: 'forme' }] }), poids: () => ({}), donnees: () => null, pret: () => true };
  q('s3').contentWindow.studio = faux; libre = true; niv = niveau; etape = 1;
  aBrancher.length = 0; const g = document.getElementById('g'); g.innerHTML = PANNEAUX[1](); return g.textContent;
};
;window.__conversion = () => {
  q('s3').contentWindow.studio = { poids: () => ({}), donnees: () => null, pret: () => true }; libre = true; etape = 6; per.anny_pret = true; per.conversion_prete = true;
  aBrancher.length = 0; const g = document.getElementById('g'); g.innerHTML = PANNEAUX[6](); branche(); pied();
  return [g.textContent, q('a').textContent, document.querySelectorAll('#g input[type=range]').length, modifs()];
};"""


@pytest.fixture(scope='module')
def atelier(tmp_path_factory):
    R = tmp_path_factory.mktemp('racine')
    zones = {k: np.arange(3) for k in ('left_eyeball', 'right_eyeball', 'lips', 'nose')}
    z = R / 'FLAME/zips'; z.mkdir(parents=True)
    with zipfile.ZipFile(z / 'FLAME_masks.zip', 'w') as f: f.writestr('FLAME_masks.pkl', pickle.dumps(zones))
    P = R / 't/essai'; (P / 'textures').mkdir(parents=True); (P / 'travail/9F-bake-uv-essai-multi-20261216').mkdir(parents=True)
    (P / 'reglages.json').write_text(json.dumps({'vues': {}, 'photos': []})); (P / 'textures/albedo.png').write_bytes(b'')        # ce que la liste des tetes exige
    with socket.socket() as s: s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]
    env = {**os.environ, 'ATELIER_RACINE': str(R), 'TETE_SORTIE': str(R / 't'), 'TETE_WORKER_PYTHON': sys.executable, 'PYTHONDONTWRITEBYTECODE': '1'}
    with (R / 'serveur.log').open('w') as journal:
        p = subprocess.Popen([sys.executable, '-I', str(TETE / 'atelier.py'), str(port)], env=env, stdout=journal, stderr=journal)
        url = f'http://127.0.0.1:{port}/'; ouvre = urllib.request.build_opener(urllib.request.ProxyHandler({})).open
        for _ in range(100):
            try: ouvre(url + 'api/personne/essai', timeout=2); break
            except OSError: time.sleep(.2)
        else: p.kill(); pytest.fail((R / 'serveur.log').read_text()[-2000:])
        yield url
        p.kill(); p.wait()


def test_commandes_de_l_etape_visage(atelier):
    with sync_api.sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=os.environ.get('TETE_CHROMIUM') or None, args=['--no-proxy-server'])
        page = b.new_page(); erreurs = []
        page.on('pageerror', lambda e: erreurs.append(str(e)))

        def ajoute(route):
            r = route.fetch(); route.fulfill(response=r, body=r.text() + BOUCHON)
        page.route('**/atelier.js', ajoute)
        page.goto(atelier); page.wait_for_function('typeof window.__panneau === "function"'); page.wait_for_selector('#qui option:text-is("essai")', state='attached')
        page.select_option('#qui', 'essai'); page.wait_for_timeout(1500)
        courant = page.evaluate('__panneau("zone")'); expert = page.evaluate('__panneau("expert")')
        avant = page.evaluate('atelier.etat().modifs'); texte, pied_, curseurs, apres = page.evaluate('__conversion()')
        page.eval_on_selector('#g input[type=range] >> nth=0', "e => { e.value = 1.2; e.oninput(); }")
        assert 'Retouches du visage' in texte and 'Convertir' in pied_ and curseurs == 23 and 'Aperçu avec poses' in texte and 'Mixamo' in texte and 'Moteur de jeu' in texte and apres == avant == page.evaluate('atelier.etat().modifs')
        # seuls les modes que l'interface propose comptent : le mode Simple n'est lu que si son bouton existe
        hors_expert = courant + (page.evaluate('__panneau("simple")') if 'SimplePar zone' in courant else '')
        # memoire et erreurs : la confirmation precede tout arret, le refus d'un lancement est detaille et garde au journal
        page.click('#mem'); page.wait_for_selector('#dq[open]'); confirmation = page.inner_text('#dq p'); page.click('#dqo')
        page.wait_for_selector('#de[open]'); memoire = page.inner_text('#de pre'); page.click('#def')
        refus = page.evaluate("fetch('/api/moteur/essai', {method: 'POST', body: JSON.stringify({methode: 'uika', valeurs: {render_size: -5}})}).then(r => r.json())")
        page.click('#err'); page.wait_for_selector('#de[open]'); journal = page.inner_text('#de pre'); page.click('#def')
        page.screenshot(path=os.environ['TETE_CAPTURE']) if os.environ.get('TETE_CAPTURE') else None
        b.close()
    assert 'Les autres logiciels ne sont pas touchés' in confirmation and 'RAM' in memoire and 'ComfyUI' in memoire
    assert refus['erreur'].startswith('Lancement refusé') and 'Dépendance absente' in refus['erreur'] and 'hors de' in refus['erreur']
    assert 'Lancement refusé' in journal
    assert 'Choisis la forme' in courant
    assert 'Améliorer automatiquement' in hors_expert, 'le réglage automatique doit rester accessible hors mode Expert'
    assert 'Améliorer automatiquement' in expert and 'Juge, photo par photo' in expert
    assert not erreurs, erreurs
