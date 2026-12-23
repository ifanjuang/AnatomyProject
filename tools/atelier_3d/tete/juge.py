"""juge.py <dossier tete> : juge independant (face-alignment, 68 points) sur toutes les photos de la tete.
Pour chaque zone : ecart photo - 3D en % de l'ecart entre les yeux, sur chaque photo, et accord entre les photos.
Une zone n'est "corrigeable" que si les photos sont d'accord ET si la definition des points est la meme des deux cotes
(sourcils et bout du nez : definitions differentes, jamais corrigees). Ecrit juge.json dans le dossier de travail."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, os, json, subprocess, numpy as np
from pathlib import Path
T = Path(__file__).parent; sys.path.insert(0, str(T))
from flame_outils import proj, F
from studio_serveur import chemin_photo, dossiers
import chemins
from menton import LF, LB
ZONES = {'yeux': (list(range(36, 48)), True), 'bouche': (list(range(48, 68)), True), 'nez (narines)': ([31, 32, 33, 34, 35], True),
         'menton': ([8], True), 'sourcils': (list(range(17, 27)), False), 'bout du nez': ([30], False)}
R_ = Path(sys.argv[1]); R, raw, fo, rg = dossiers(R_.name)
import zones as _zo; DZ = _zo.decalage(R, json.loads(sys.argv[2])) if len(sys.argv) > 2 else None      # curseurs de forme de l'atelier : on juge la tete affichee
vues = [v for v in fo['vues'] if (raw / v / 'cam_tete.npz').exists()]; E, M = [], {}
for v in vues:
    d = np.load(raw / v / 'cam_tete.npz'); u = proj(_zo.applique(d['Xc'].astype(np.float64), DZ), d['K'].astype(np.float64)); m = (LB[:, :, None] * u[F[LF]]).sum(1); ph = chemin_photo(rg, v, R_.name)
    if ph is None: continue
    M[v] = m; E.append([v, str(ph), *[float(x) for x in (*m.min(0), *m.max(0))]])
ej, sj = raw / 'juge_entree.json', raw / 'juge_points.json'; ej.write_text(json.dumps(E), encoding='utf-8')
r = subprocess.run([chemins.CH['FA_PYTHON'], '-X', 'utf8', str(T / 'fa_points.py'), str(ej), str(sj)], capture_output=True, text=True, env={**os.environ, 'PYTHONPATH': chemins.CH['FA_PKGS'], 'TEMP': (RAC + '\\tmp'), 'TMP': (RAC + '\\tmp')})
if r.returncode: raise SystemExit('face-alignment : ' + r.stderr[-400:])
P = json.loads(sj.read_text(encoding='utf-8')); photos = {}
for v, p in P.items():
    p = np.array(p); m = M[v]; ey = (p[36:42].mean(0) + p[42:48].mean(0)) / 2; mo = p[48:68].mean(0); iod = np.linalg.norm(p[36:42].mean(0) - p[42:48].mean(0))
    rot = (p[30, 0] - ey[0]) / iod
    if abs(rot) > .8: photos[v] = {'rotation': round(float(rot), 2), 'ignoree': 'trop tournee pour ce juge'}; continue
    dn = (mo - ey) / np.linalg.norm(mo - ey); dl = np.array([dn[1], -dn[0]]); e = (p - m) / iod * 100
    photos[v] = {'rotation': round(float(rot), 2), **{z: {'hauteur': round(float(np.median(e[ix] @ dn)), 1), 'largeur': round(float(np.median(np.abs(e[ix] @ dl))), 1)} for z, (ix, _) in ZONES.items()}}
lues = [x for x in photos.values() if 'ignoree' not in x]; zones = {}
for z, (ix, ok) in ZONES.items():
    h = [x[z]['hauteur'] for x in lues]
    if not h: continue
    med = float(np.median(h)); acc = float(np.mean([np.sign(a) == np.sign(med) for a in h]))
    zones[z] = {'hauteur_mediane': round(med, 1), 'accord': round(acc, 2), 'photos': len(h), 'corrigeable': bool(z == 'menton' and ok and len(h) >= 2 and acc >= .67 and abs(med) >= 1.5),
                'note': '' if ok else 'points definis autrement par le juge et par la 3D : ecart non corrigeable'}
# meme juge pour chaque forme disponible : quelle source colle le mieux aux photos, zone par zone (jamais applique tout seul)
SZ = {'yeux': range(36, 48), 'nez': range(27, 36), 'levres': range(48, 68), 'menton': range(7, 10)}; comp, conseil = {}, {}
nz = R / 'studio' / 'expressions.npz'; noms = list(np.load(nz)['noms']) if nz.exists() else []; Vd = np.load(nz)['D'].astype(np.float64) if noms else None
def ecarts(D, ix):
    r = []
    for v in P:
        if 'ignoree' in photos[v]: continue
        d = np.load(raw / v / 'cam_tete.npz'); p = np.array(P[v]); u = proj(_zo.applique(d['Xc'].astype(np.float64), D), d['K'].astype(np.float64)); m = (LB[:, :, None] * u[F[LF]]).sum(1); iod = np.linalg.norm(p[36:42].mean(0) - p[42:48].mean(0)); r.append(float(np.median(np.linalg.norm(p[ix] - m[ix], axis=1)) / iod * 100))
    return np.array(r)
for z, ix in SZ.items():
    base = ecarts(None, list(ix)); comp[z] = {'calculee': round(float(np.median(base)), 2)} if len(base) else {}
    if not len(base): continue
    T_ = {'brute': (f'zone {z}', -1.), 'sapiens': (f'mix sapiens {z}', 1.), 'p3d': (f'mix p3d {z}', 1.)}; L_ = []
    for s, (n, w) in T_.items():
        if n not in noms or (s == 'brute' and z == 'yeux'): continue
        e = ecarts(w * Vd[noms.index(n)], list(ix)); comp[z][s] = round(float(np.median(e)), 2); L_.append((float(np.median(base - e)), float(np.mean(e < base)), s))
    b = max(L_, default=(0, 0, None)); conseil[z] = b[2] if b[0] >= .3 and b[1] >= .67 else 'calculee'      # il faut un gain net, sur au moins deux photos sur trois
import cv2
from PIL import Image, ImageOps
C_ = R / 'controle'; C_.mkdir(exist_ok=True); images = {}
for v, p in P.items():                                                   # juge sur l'image : traits fins, photo en vert, 3D en magenta
    p = np.array(p); m = M[v]; ph = chemin_photo(rg, v, R_.name); im = cv2.cvtColor(np.array(ImageOps.exif_transpose(Image.open(ph)).convert('RGB')), cv2.COLOR_RGB2BGR)
    x0, y0 = np.minimum(p.min(0), m.min(0)); x1, y1 = np.maximum(p.max(0), m.max(0)); mg = .25 * max(x1 - x0, y1 - y0)
    a_, b_ = int(max(0, x0 - mg)), int(max(0, y0 - mg)); c_, d_ = int(min(im.shape[1], x1 + mg)), int(min(im.shape[0], y1 + mg)); k = 900 / max(c_ - a_, d_ - b_)
    z = cv2.resize(im[b_:d_, a_:c_], (int((c_ - a_) * k), int((d_ - b_) * k)), interpolation=cv2.INTER_AREA); P_ = (p - [a_, b_]) * k; M_ = (m - [a_, b_]) * k
    for g in ([7, 8, 9], [*range(17, 22)], [*range(22, 27)], [*range(27, 31)], [*range(31, 36)], [*range(36, 42), 36], [*range(42, 48), 42], [*range(48, 60), 48], [*range(60, 68), 60]):
        cv2.polylines(z, [np.round(M_[g] * 4).astype(np.int32)], False, (255, 0, 255), 1, cv2.LINE_AA, 2); cv2.polylines(z, [np.round(P_[g] * 4).astype(np.int32)], False, (0, 220, 0), 1, cv2.LINE_AA, 2)
    for i in [7, 8, 9, *range(17, 68)]: cv2.line(z, tuple(np.round(P_[i] * 4).astype(int)), tuple(np.round(M_[i] * 4).astype(int)), (255, 255, 255), 1, cv2.LINE_AA, 2)
    f = C_ / f'juge_{v}.jpg'; cv2.imwrite(str(f), z, [cv2.IMWRITE_JPEG_QUALITY, 90]); images[v] = f'/tetes/{R_.name}/controle/{f.name}'
reliefs = {}                                                             # 3D contre relief Sapiens2 : rouge sort, bleu rentre
import concurrent.futures as _cf
def _rel(v):
    f = C_ / f'relief_{v}.jpg'; r = subprocess.run([sys.executable, '-I', '-W', 'ignore', '-X', 'utf8', str(T / 'relief_juge.py'), str(R), v, str(f), *sys.argv[2:3]], capture_output=True, text=True)
    return v, (f'/tetes/{R_.name}/controle/{f.name}' if not r.returncode else None)
with _cf.ThreadPoolExecutor(3) as ex:
    for v, u in ex.map(_rel, [v for v in M if (raw / v / 'sapiens_raw_0.npz').exists()]):
        if u: reliefs[v] = u
mj = raw / 'menton.json'; men = json.loads(mj.read_text(encoding='utf-8')) if mj.exists() else None
out = {'comparaison': comp, 'conseil': conseil, 'juge': 'face-alignment (68 points)', 'unite': "% de l'ecart entre les yeux ; hauteur > 0 = sur la photo plus bas que la 3D", 'zones': zones, 'photos': photos, 'images': images, 'reliefs': reliefs,
       'menton_applique_mm': men and men.get('deplacement_mm'), 'menton_raison': men and men.get('raison')}
(raw / 'juge.json').write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding='utf-8')
print(json.dumps(out, ensure_ascii=False))
