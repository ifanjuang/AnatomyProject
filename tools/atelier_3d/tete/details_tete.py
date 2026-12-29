"""Details ajoutes a une tete deja faite, chacun dans son dossier : la tete de base ne change pas. worker, -I.
usage : details_tete.py <dossier tete> cheveux <photo | numero>              -> details/cheveux_<source>/meches.glb, meches.npz
        details_tete.py <dossier tete> iris <auto | 0-7> <photo | iris> <pupille>  -> details/iris_<...>/tete.glb, albedo.png
        details_tete.py <dossier tete> poils | expressions          -> details/poils ou details/expressions (duvet.py) ; details/poils/carte.png : longueurs peintes
        details_tete.py <dossier tete> abc <photo | numero> <reglages json>   -> details/cheveux_<source>/cheveux.abc (Groom Unreal)"""
import sys, json, os, re, shutil, subprocess
from pathlib import Path
T = Path(__file__).parent; sys.path.insert(0, str(T))


def cle_iris(iris, couleur, pupille):
    import yeux_choix; v = yeux_choix.valide(dict(iris=iris, couleur=couleur, pupille=pupille)); return f"iris_{v['iris']}_{v['couleur']}_{round(100 * v['pupille'])}", v


def cle_cheveux(source):
    if source != 'photo' and not re.fullmatch(r'\d{1,8}', source): raise ValueError('coiffure inconnue')
    return 'cheveux_' + source


def valide(j):
    """demande de la page -> dossier de sortie et arguments de ce script"""
    q = j.get('quoi')
    if q == 'cheveux': s = str(j.get('source')); return cle_cheveux(s), ['cheveux', s]
    if q in ('poils', 'expressions'): return q, [q]
    if q == 'abc': import coiffure; s = str(j.get('source')); return cle_cheveux(s), ['abc', s, json.dumps(coiffure.valide(j.get('reglages')))]
    if q == 'iris': k, v = cle_iris(j.get('iris', 'auto'), j.get('couleur', 'photo'), j.get('pupille', .38)); return k, ['iris', v['iris'], v['couleur'], str(v['pupille'])]
    raise ValueError('détail inconnu')


def lance(*a, **env):
    r = subprocess.run([sys.executable, '-I', '-W', 'ignore', '-X', 'utf8', *map(str, a)], capture_output=True, text=True, encoding='utf-8', errors='replace', env={**os.environ, **env})
    return r.returncode, (r.stdout + r.stderr).strip()


def bibliotheque(O, iris, couleur):
    """yeux trop petits ou flous sur la photo : blanc neutre et iris de la bibliotheque, rien ne vient de la photo"""
    import numpy as np; from PIL import Image; import gnm_yeux as g
    n, ri = g.N, .41; y, x = np.mgrid[:n, :n]; r = np.hypot((x + .5) / n * 2 - 1, 1 - (y + .5) / n * 2); t = np.clip((r - ri * .95) / (ri * .1), 0, 1)[..., None]; f = np.array([.10, .07, .045]) * (1 - t) + g.BLANC * .9 * t; R = {}
    for s in ('left', 'right'): im, _ = g.detailler(f, ri, 5., s, (int(iris), 'iris')); Image.fromarray((np.clip(im, 0, 1) ** (1 / 2.2) * 255 + .5).astype(np.uint8)).save(O / f'oeil_{s}.png'); R[s] = {'ri': ri, 'reference': int(iris)}
    (O / 'yeux.json').write_text(json.dumps(R), encoding='utf-8')


def iris(R, O, i, couleur, pupille):
    from remplir_texture import change_couleur
    import numpy as np; from PIL import Image
    M = next(R.glob('travail/9F-maps-*')) / R.name; raw = next(R.glob('travail/9F-bake-uv-*')); pr = json.loads((raw / 'forme.json').read_text(encoding='utf-8'))['principale']; gz = M / 'gnm/gnm.npz'
    if not gz.exists(): sys.exit("iris : il faut une tête GNM")
    ch = O / 'choix.json'; ch.write_text(json.dumps(dict(iris=i, couleur=couleur, pupille=float(pupille)))); rc, t = lance(T / 'gnm_yeux.py', gz, raw, O, 'retouche', YEUX_CHOIX=str(ch)); de_photo = not rc
    if rc:
        if 'aucun oeil exploitable' not in t: sys.exit('iris : ' + t[-300:])
        if i == 'auto': sys.exit('Yeux trop petits ou trop flous sur cette photo : choisir un iris de la bibliothèque.')
        bibliotheque(O, i, couleur)
    rc, t = lance(T / 'pupille.py', O, pupille)
    if rc: sys.exit('pupille : ' + t[-300:])
    sg = R / 'studio' / (R.name + '.glb'); al = O / 'albedo.png'; pris = []
    def peint(im):
        Image.fromarray(im.astype(np.uint8)).save(al); rc, t = lance(T / 'gnm_yeux.py', 'cuire', al, O, raw / pr / 'cam_tete_repos.npz')
        if rc: sys.exit('iris : ' + t[-300:])
        return np.asarray(Image.open(al).convert('RGB'), np.float32)
    (O / 'tete.glb').write_bytes(change_couleur(sg.read_bytes(), peint)); (O / 'iris.json').write_text(json.dumps({'metric_validated': False, 'yeux_de_la_photo': de_photo, 'iris': i, 'couleur': couleur if de_photo else 'iris', 'pupille': float(pupille)})); print('OK iris', 'photo' if de_photo else 'bibliothèque')


def cheveux(R, O, source):
    c = R / 'cheveux'; av = {p.name: p.read_bytes() for p in c.glob('*') if p.is_file()} if c.is_dir() else None      # coiffure deja choisie sur cette tete : remise ensuite
    try:
        rc, t = lance(T / 'groom.py', R, 'photo' if source == 'photo' else 'usc:' + source)
        if rc: sys.exit('Cheveux : ' + (t.splitlines() or ['?'])[-1][:300])
        for f in ('meches.npz', 'meches.json', 'meches.glb'): shutil.copy(c / f, O / f)
    finally:
        if c.is_dir():
            for p in c.glob('*'):
                if p.is_file(): p.unlink()
            for n, b in (av or {}).items(): (c / n).write_bytes(b)
    print('OK cheveux', source)


if __name__ == '__main__':
    R = Path(sys.argv[1]).resolve(); q, a = sys.argv[2], sys.argv[3:]; k = cle_iris(*a)[0] if q == 'iris' else q if q in ('poils', 'expressions') else cle_cheveux(a[0]); O = R / 'details' / k; O.mkdir(parents=True, exist_ok=True)
    if q == 'iris': iris(R, O, *a)
    elif q in ('poils', 'expressions'):
        c = O / 'carte.png'; rc, t = lance(T / 'duvet.py', q, R, O, *([c] if q == 'poils' and c.is_file() else []))
        if rc: sys.exit(t[-300:])
        print('OK', q)
    elif q == 'cheveux': cheveux(R, O, a[0])
    elif q == 'abc':
        import coiffure
        if not (O / 'meches.npz').exists(): sys.exit('Cheveux à recalculer avant de les exporter.')
        coiffure.exporte(R, O, coiffure.valide(json.loads(a[1]))); print('OK cheveux.abc')
    else: sys.exit('détail inconnu')
