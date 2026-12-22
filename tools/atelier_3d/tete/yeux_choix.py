"""Iris d'une tete : choisi parmi les vrais iris de reference (iris_refs), ou automatique. worker.
usage : yeux_choix.py <dossier tete> [json]   -> refait les yeux avec {iris: 'auto' | numero, couleur: 'photo' | 'iris', pupille: 0.2-0.6} ; le choix reste dans yeux_choix.json (repris a chaque recalcul)"""
import sys, json, os, re, shutil, subprocess
from pathlib import Path
T = Path(__file__).parent; DEFAUT = dict(iris='auto', couleur='photo', pupille=.38); NB = 8


def valide(r):
    r = r or {}; i = str(r.get('iris', 'auto')); c = str(r.get('couleur', 'photo'))
    if i != 'auto' and not (i.isdigit() and int(i) < NB) or c not in ('photo', 'iris'): raise ValueError('iris inconnu')
    return dict(iris=i, couleur=c, pupille=round(min(max(float(r.get('pupille', .38)), .2), .6), 3))


def lire(R):
    f = Path(R) / 'yeux_choix.json'; return valide(json.loads(f.read_text(encoding='utf-8'))) if f.exists() else dict(DEFAUT)


if __name__ == '__main__':
    R = Path(sys.argv[1]); n = R.name; W = sys.executable
    M = next(R.glob('travail/9F-maps-*')) / n; raw = next(R.glob('travail/9F-bake-uv-*')); pr = json.loads((raw / 'forme.json').read_text(encoding='utf-8'))['principale']; cam = raw / pr / 'cam_tete_repos.npz'
    J = (R / 'travail/journal.txt').read_text(encoding='utf-8', errors='replace').splitlines(); g = [l for l in J if l.startswith('$') and 'gnm_yeux.py' in l and 'gnm.npz' in l]; d = [l for l in J if l.startswith('$') and 'details.py' in l]
    if not g or not d: sys.exit("cette tete n'a pas les yeux GNM : recalcule-la une fois")
    gn = re.search(r'gnm_yeux\.py"?\s+"?(.*?gnm\.npz)', g[-1]).group(1); alb = re.findall(r'(albedo\w*\.png)', d[-1])[0]; ch = R / 'yeux_choix.json'; avant = ch.read_bytes() if ch.exists() else None
    ch.write_text(json.dumps(valide(json.loads(sys.argv[2])) if len(sys.argv) > 2 else lire(R)), encoding='utf-8'); env = {**os.environ, 'YEUX_CHOIX': str(ch)}
    def r(*a):
        q = subprocess.run([W, '-I', '-W', 'ignore', '-X', 'utf8', *map(str, a)], capture_output=True, text=True, encoding='utf-8', errors='replace', env=env)
        if q.returncode:
            if avant is None: ch.unlink()
            else: ch.write_bytes(avant)
            sys.exit(q.stderr[-400:])
    for s in ('left', 'right'): (M / f'oeil_{s}_avant.png').unlink(missing_ok=True)
    r(T / 'gnm_yeux.py', gn, raw, M, 'retouche'); r(T / 'pupille.py', M, lire(R)['pupille'])
    for s in ('left', 'right'): shutil.copy(M / f'oeil_{s}.png', R / 'textures' / f'oeil_{s}.png')
    r(T / 'gnm_yeux.py', 'cuire', R / 'textures/albedo.png', M, cam); r(T / 'larme.py', cam, M / alb, R / 'cils'); print('OK yeux', lire(R))
