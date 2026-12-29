"""Avatar photo : tete complete en splats, la plus ressemblante, avec la lumiere des photos (pour regarder, pas pour rééclairer). worker, -I.
usage : avatar_photo.py <dossier tete> [cote max en px, 2048] [sans-agrandir]
FlexAvatar (512 px) donne la tete et les cheveux ; le detail vient ensuite des photos. Une photo ou la tete fait moins de 900 px est agrandie x4 d'abord (sr_photo.py) : ce detail-la est devine."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC, moteur; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, json, subprocess, os, time
from pathlib import Path
import numpy as np
from PIL import Image
T = Path(__file__).parent; RT = Path(sys.argv[1]).resolve(); NM = sys.argv[2] if len(sys.argv) > 2 else '2048'; O = RT / 'travail' / 'avatar'; O.mkdir(parents=True, exist_ok=True); t0 = time.time()
ENV = {**os.environ, 'PYTHONIOENCODING': 'utf-8'}
def lance(*c):
    r = subprocess.run([str(x) for x in c], capture_output=True, text=True, encoding='utf-8', errors='replace', env=ENV)
    if r.returncode: sys.exit('avatar photo impossible : ' + ' | '.join((r.stdout + r.stderr).strip().splitlines()[-3:]))
    return r.stdout
raw = RT / 'travail' / f'9F-bake-uv-{RT.name}-multi-20261216'; fo = json.loads((raw / 'forme.json').read_text(encoding='utf-8'))
print('avatar photo : FlexAvatar', flush=True); s = lance(sys.executable, '-I', '-X', 'utf8', T / 'avatar_flex.py', RT, next((int(a[4:]) for a in sys.argv if a.startswith('pas=')), 300)); print('  ' + next((l for l in s.splitlines() if l.startswith('calcul')), ''), flush=True)
J, SR, EXT = [], O / 'agrandies', 0
sys.path.insert(0, str(T)); import agrandi_externe; DE = agrandi_externe.dossier(RT)
for v in fo['vues']:
    f = raw / v / 'sapiens_raw_0.npz'
    if not f.exists(): continue
    c = np.load(raw / v / 'cam_tete.npz'); px = c['K'][0, 0] / np.median(c['Xc'][:, 2]) / 3.17
    if 'sans-agrandir' in sys.argv: continue
    if DE:                                             # image agrandie fournie : prioritaire, quelle que soit la taille
        SR.mkdir(exist_ok=True)
        try: ec = agrandi_externe.preparer(DE, v, np.load(f)['rgb'], SR / f'{v}.png')
        except ValueError as e: sys.exit(f'avatar photo impossible : {e}')
        if ec is not None: EXT += 1; print(f'  {v} : image agrandie fournie (ecart a la photo {ec:.1f} / 255)', flush=True); continue
    if px < 900:
        SR.mkdir(exist_ok=True); a = np.load(f)['rgb']; p = O / f'brut_{v}.png'; Image.fromarray(a).save(p); J.append({'photo': str(p), 'boite': [0, 0, a.shape[1], a.shape[0]], 'sortie': str(SR / f'{v}.png')})
if J:
    print(f'avatar photo : {len(J)} petite(s) photo(s) agrandie(s) x4', flush=True); (O / 'agrandir.json').write_text(json.dumps(J), encoding='utf-8')
    lance((moteur('DAT-SR') + '/venv/Scripts/python.exe'), '-I', T / 'sr_photo.py', '4xNomos8kHAT-L-otf', O / 'agrandir.json')
print('avatar photo : detail des photos', flush=True); print('  ' + '\n  '.join(l for l in lance(sys.executable, '-I', '-X', 'utf8', T / 'avatar_detail.py', RT, NM, *([SR] if J or EXT else [])).splitlines() if 'PSNR' in l or l.startswith('splats')))
for x in [*O.glob('brut_*.png'), *SR.glob('*.png')]: x.unlink()
print(f'fini en {time.time() - t0:.0f} s')
