"""Stabilite du corps devine par SAM-3D-Body d'une photo a l'autre. usage : corps_stabilite.py <dossier corps> <image.jpg>
Longueurs independantes de la pose (cm), depuis les points 3D MHR70 ; echelle ramenee a la largeur des yeux (63 mm)
pour neutraliser l'echelle de chaque photo. Ecrit stabilite.json + une planche (squelettes de face, par personne)."""
import sys, json, glob, numpy as np, cv2
from pathlib import Path
D = Path(sys.argv[1]); img = sys.argv[2]
SEG0 = {'epaules': (5, 6), 'bras': ((5, 7), (6, 8)), 'avant-bras': ((7, 62), (8, 41)), 'hanches': (9, 10),
       'buste (cou-bassin)': (69, 'bassin'), 'cuisse': ((9, 11), (10, 12)), 'jambe': ((11, 13), (12, 14))}
SEG = SEG0
def pt(K, i): return (K[9] + K[10]) / 2 if i == 'bassin' else K[i]
def long_(K, s):
    if isinstance(s[0], tuple): return np.mean([np.linalg.norm(pt(K, a) - pt(K, b)) for a, b in s])
    return np.linalg.norm(pt(K, s[0]) - pt(K, s[1]))
res, pers = {}, {}
for f in sorted(D.glob('*.npz')):
    z = np.load(f)
    if 'kp3d' not in z.files: print('sans points 3D :', f.name); continue
    K = z['kp3d'].reshape(-1, 3); who = f.stem.split('_')[0]
    yeux = np.linalg.norm(K[1] - K[2]); e = .063 / yeux if yeux > 1e-4 else 1.
    m = {k: float(100 * long_(K, s)) for k, s in SEG.items()}
    m['cou-cheville'] = m['buste (cou-bassin)'] + m['cuisse'] + m['jambe']
    res[f.stem] = dict(personne=who, cm=m, forme=np.ravel(z['shape'])[:10].round(3).tolist(), echelle_yeux=float(e))
    pers.setdefault(who, []).append((f.stem, K, m, np.ravel(z['shape'])))
out = {}
for who, L in pers.items():
    M = {k: np.array([m[k] for _, _, m, _ in L]) for k in list(SEG) + ['cou-cheville']}
    S = np.stack([s for *_, s in L])
    out[who] = dict(photos=len(L), moyenne_cm={k: round(float(v.mean()), 1) for k, v in M.items()},
                    variation_pct={k: round(float(100 * v.std() / max(v.mean(), 1e-6)), 1) for k, v in M.items()},
                    forme_ecart_type=round(float(S.std(0).mean()), 3), forme_norme=round(float(np.linalg.norm(S.mean(0))), 3))
inter = {k: round(float(100 * np.std([o['moyenne_cm'][k] for o in out.values()]) / np.mean([o['moyenne_cm'][k] for o in out.values()])), 1) for k in list(SEG) + ['cou-cheville']}
json.dump(dict(par_photo=res, par_personne=out, variation_entre_personnes_pct=inter), open(D / 'stabilite.json', 'w'), indent=1, ensure_ascii=False)
for w, o in out.items(): print(w, o['photos'], 'photos | variation %', o['variation_pct'], '| moyenne cm', o['moyenne_cm'])
print('variation entre personnes %', inter)
# planche : squelettes de face (x, y), centres sur le bassin, une colonne par personne
OS = [(5, 6), (5, 7), (7, 62), (6, 8), (8, 41), (5, 9), (6, 10), (9, 10), (9, 11), (11, 13), (10, 12), (12, 14), (69, 0)]
cols = [(60, 60, 220), (60, 170, 60), (220, 120, 40), (160, 60, 160), (40, 160, 200), (120, 120, 120), (200, 200, 60)]
P = np.full((620, 300 * len(pers), 3), 255, np.uint8)
for c, (who, L) in enumerate(pers.items()):
    cv2.putText(P, who, (c * 300 + 10, 30), 0, .8, (0, 0, 0), 2)
    for j, (n, K, m, _) in enumerate(L):
        q = K[:, :2] - pt(K, 'bassin')[:2]; q = q * 300 + [c * 300 + 150, 330]
        for a, b in OS: cv2.line(P, tuple(np.int32(q[a])), tuple(np.int32(q[b])), cols[j % len(cols)], 2, cv2.LINE_AA)
cv2.imwrite(img, P)
