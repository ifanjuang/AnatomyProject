"""Controle d'une tete sur une autre photo (qui n'a pas servi a la construire) : juge de profil (contour reel contre silhouette).
usage : controle_photo.py <dossier tete> <nom> <photo de controle> [<autre dossier tete>=<nom> ...]
Ecrit <dossier tete>/controle/<photo>.json (ecart en mm) et .jpg (contours superposes). Pour comparer, d'autres tetes peuvent etre
jugees sur la meme photo. Une photo qui a servi a construire la tete est refusee (elle ne prouve rien)."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); import chemins as _ch; RAC = _ch.RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, json, subprocess, shutil, hashlib, os
from pathlib import Path
T = Path(__file__).parent; W = _ch.WORKER
R, who, photo = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
tetes = [(R, who)] + [(Path(x.split('=')[0]), x.split('=')[1]) for x in sys.argv[4:]]
reg = json.loads((R / 'reglages.json').read_text(encoding='utf-8'))
if photo.name.lower() in [p.lower() for p in reg.get('photos', [])]: sys.exit(f'{photo.name} a servi a construire la tete : choisir une autre photo')
D = R / 'controle'; cle = 'c' + hashlib.sha1(str(photo).encode()).hexdigest()[:8]; prep = D / '_prep'; prep.mkdir(parents=True, exist_ok=True)
env = dict(os.environ, TEMP=(RAC + '\\tmp'), TMP=(RAC + '\\tmp'))
if not (prep / cle / 'profil.npz').exists():
    jf = D / '_prep.json'; jf.write_text(json.dumps({cle: {'personne': who, 'photo': photo.as_posix()}}), encoding='utf-8')
    r = subprocess.run([W, '-I', str(T / 'profils_prep.py'), str(jf), str(prep)], capture_output=True, text=True, env=env)
    if r.returncode or not (prep / cle / 'profil.npz').exists(): sys.exit('preparation impossible : ' + (r.stdout + r.stderr).strip()[-400:])
if not (prep / cle / 'uv.npz').exists():                   # carte UV Pixel3DMM : ancre la pose du juge (bien plus fiable que le contour seul)
    subprocess.run([(RAC + '/Face3D/venv-p3d/Scripts/python.exe'), '-X', 'utf8', str(T / 'p3d_uv_profils.py'), str(prep)], capture_output=True, text=True, env=env)
ancre = (prep / cle / 'uv.npz').exists()
cams = []
for Rt, n in tetes:
    rg = json.loads((Rt / 'reglages.json').read_text(encoding='utf-8')); raw = Rt / 'travail' / f'9F-bake-uv-{n}-multi-20261216'
    pr = json.loads((raw / 'forme.json').read_text(encoding='utf-8'))['principale']; cams.append(f'{n}={(raw / pr / "cam_tete_repos.npz").as_posix()}')
sj, sjpg = D / f'{photo.stem}.json', D / f'{photo.stem}.jpg'
one = D / '_un'; shutil.rmtree(one, ignore_errors=True); shutil.copytree(prep / cle, one / cle)
r = subprocess.run([W, '-I', '-X', 'utf8', str(T / 'profil_juge.py'), str(one), str(sj), *cams, '--image', str(sjpg)], capture_output=True, text=True, env=env)
if r.returncode or not sj.exists(): sys.exit('juge impossible : ' + (r.stdout + r.stderr).strip()[-400:])
print('OK controle', sj, 'avec ancrage UV' if ancre else 'SANS ancrage UV (visage non detecte par Pixel3DMM) : moins fiable'); print(r.stdout.strip()[-600:])
import cv2, numpy as np                                     # planche : on retire la marge blanche inutile
im = cv2.imread(str(sjpg)); nb = np.nonzero((im < 250).any(2).any(0))[0]
if len(nb): cv2.imwrite(str(sjpg), im[:, :nb.max() + 1])
