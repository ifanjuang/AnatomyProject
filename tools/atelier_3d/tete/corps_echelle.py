"""Taille du corps par rapport a la tete, mesuree sur les photos du corps. worker.
usage : corps_echelle.py <dossier corps_photos> <cam tete repos .npz> [commun] [json groupes] ; ecrit echelle.json, et avec commun : commun.npz (corps_commun.py, tete verrouillee)
Notre tete est posee sur le visage de chaque photo (MediaPipe) : sa distance donne sa taille. Le corps commun, pose sur la meme photo avec la meme focale,
donne la sienne. Le rapport des distances des yeux = facteur a appliquer au corps. Mediane des photos. Avant : on egalisait la tete du modele de corps
a la notre, alors que cette tete-la n'est pas a la bonne taille par rapport a son propre corps."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC, moteur; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, os, json, math, subprocess, numpy as np, cv2
from pathlib import Path
from PIL import Image, ImageOps
sys.path.insert(0, str(Path(__file__).parent)); import flame_outils as fo
from focale_exif import NATIVES, FACTEUR
import chemins
D = Path(sys.argv[1]).resolve(); X = np.load(sys.argv[2])['Xc'].astype(float); P = json.loads((D / 'photos.json').read_text(encoding='utf-8')); O = D / 'echelle'; O.mkdir(exist_ok=True)
def focale(p, h):                                                      # px dans l'image reduite ; photo recadree : seulement si l'appareil n'a qu'une taille native (recadrage suppose sans redimensionnement)
    try:
        im = Image.open(p); ex = im.getexif(); e2 = ex.get_ifd(0x8769); mo = str(ex.get(0x0110, '')).strip('\x00 '); f35 = e2.get(0xA405) or (float(e2.get(0x920A) or 0) * FACTEUR.get(mo, 0)); H = ImageOps.exif_transpose(im).size[1]
    except Exception: return None
    N = NATIVES.get(mo, []); ent = [t for t in N if sorted(t) == sorted(im.size)]; N = ent or N
    return float(f35) / 43.27 * math.hypot(*N[0]) * h / H if f35 and len(N) == 1 else None
job, foc, hw = {}, {}, {}
for n, p in P.items():
    f = D / f'{n}_rgb.png'; (O / n).mkdir(exist_ok=True); (O / n / 'mp.json').unlink(missing_ok=True); job[n] = dict(photo=f.as_posix(), dossier=(O / n).as_posix()); w, h = Image.open(f).size; hw[n] = h, w; q = focale(p['photo'], h)
    if q: foc[n] = q
(O / 'job.json').write_text(json.dumps(job), encoding='utf-8'); subprocess.run([chemins.CH['MP_PYTHON'], '-I', str(Path(__file__).parent / 'mp_vue.py'), str(O / 'job.json')], capture_output=True)
r = subprocess.run([(moteur('SAM3D-Body') + '/venv/Scripts/python.exe'), '-I', '-X', 'utf8', str(Path(__file__).parent / 'corps_silhouette.py'), str(D), str(O / 'pose.npz'), json.dumps(dict(focales=foc, raide=5, mode='pose'))], env=dict(os.environ, TORCH_HOME=(RAC + '\\SAM3D-Body\\torch_home')), capture_output=True, text=True, encoding='utf-8')
if r.returncode: sys.exit('echelle du corps impossible : ' + r.stderr[-600:])
Y = json.loads((O / 'pose.json').read_text(encoding='utf-8'))['yeux']; oe = np.stack([X[fo.idx(k)].mean(0) for k in ('left_eyeball', 'right_eyeball')]).mean(0); R = {}
for n, y in Y.items():
    if not (O / n / 'mp.json').exists(): print(n, 'visage non trouve, ignoree'); continue
    L = fo.mp(O / n); h, w = hw[n]; f = y['focale'] * h; K = np.array([[f, 0, w / 2], [0, f, h / 2], [0, 0, 1.]]); ii = [i for i in fo.ROW if i not in fo.OVAL and L[i, 1] < L[2, 1]]; A = fo.reperes(X, ii); c = A.mean(0); Q = np.ascontiguousarray(A - c); p2 = np.ascontiguousarray(L[ii])
    ok, rv, t = cv2.solvePnP(Q, p2, K, None, flags=cv2.SOLVEPNP_EPNP); rv, t = cv2.solvePnPRefineLM(Q, p2, K, None, rv, t); Rm = cv2.Rodrigues(rv)[0]; er = float(100 * np.linalg.norm(cv2.projectPoints(Q, rv, t, K, None)[0][:, 0] - p2, axis=1).mean() / np.linalg.norm(L[263] - L[33]))
    lac = abs(np.degrees(np.arctan2(Rm[0, 2], Rm[2, 2]))); bon = er < 5 and lac < 50 and np.ptp(L[:, 1]) > 90; R[n] = dict(rapport=float((Rm @ (oe - c) + t[:, 0])[2] / y['z']), erreur_pct=er, lacet=float(lac), focale='EXIF' if n in foc else 'defaut', garde=bool(bon)); print(n, 'corps x %.3f' % R[n]['rapport'], 'focale', R[n]['focale'], '' if bon else '(ignoree)')
v = [q['rapport'] for q in R.values() if q['garde']]
if not v: sys.exit('echelle du corps impossible : aucun visage exploitable')
m = float(np.median(v)); (D / 'echelle.json').write_text(json.dumps(dict(echelle=float(np.clip(m, .85, 1.2)), mediane=m, ecart_type=float(np.std(v)), photos=R), indent=1), encoding='utf-8'); print(f'OK echelle du corps {m:.3f} (dispersion {100 * np.std(v):.1f} %, {len(v)} photo(s))')
if len(sys.argv) > 3 and sys.argv[3] == 'commun':
    G = [n for n in R if R[n]['garde']]; ii = [i for i in fo.ROW if i not in fo.OVAL]; d = dict(yeux=np.stack([X[fo.idx(k)].mean(0) for k in ('left_eyeball', 'right_eyeball')]), oreilles=np.stack([X[fo.idx(k)].mean(0) for k in ('left_ear', 'right_ear')]), points=X)
    for n in G: L = fo.mp(O / n); j = [i for i in ii if L[i, 1] < L[2, 1]]; d[n + '_P'] = fo.reperes(X, j); d[n + '_L'] = L[j] / hw[n][0]      # haut du visage : la bouche bouge avec le sourire
    np.savez(O / 'tete.npz', **d); (D / 'commun.npz').unlink(missing_ok=True); gr = json.loads(sys.argv[4]) if len(sys.argv) > 4 else None
    r = subprocess.run([(moteur('SAM3D-Body') + '/venv/Scripts/python.exe'), '-I', '-X', 'utf8', str(Path(__file__).parent / 'corps_commun.py'), str(D), str(D / 'commun.npz'), json.dumps(dict(tete=(O / 'tete.npz').as_posix(), focales=foc, sures=list(foc), echelle=m, groupes=gr, controle=gr is not None))], env=dict(os.environ, TORCH_HOME=(RAC + '\\SAM3D-Body\\torch_home')), capture_output=True, text=True, encoding='utf-8')
    print('\n'.join(l for l in r.stdout.splitlines() if l.startswith(('p', 'os', 'taille', 'cache', 'OK commun')))); r.returncode and sys.exit('calcul commun impossible : ' + r.stderr[-1500:])
