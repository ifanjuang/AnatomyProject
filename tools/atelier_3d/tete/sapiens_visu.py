"""Visu des sorties brutes de Sapiens2, pour le studio.
usage : sapiens_visu.py <dossier tete>
Ecrit dans <tete>/studio/ :
  sapiens_<vue>.jpg       planche par photo : photo | segmentation | profondeur | normales (brutes, avant tout calage)
  sapiens_brut.splat      nuage Sapiens2 de la photo principale, profondeur brute posee dans la camera de cette photo
                          (une seule echelle globale : profondeur mediane de la peau = celle de la tete FLAME ; aucun calage de forme)
  sapiens_visu.json       liste des planches
"""
import sys, json
from pathlib import Path
import numpy as np, cv2
sys.path.insert(0, str(Path(__file__).parent))
from studio_serveur import repere, dossiers

R = Path(sys.argv[1]); nom = R.name
_, raw, fo, rg = dossiers(nom); ST = R / 'studio'; ST.mkdir(exist_ok=True)
rng = np.random.default_rng(3); PAL = rng.integers(40, 255, (256, 3)).astype(np.uint8); PAL[0] = 0
PAL[3] = (90, 160, 230); PAL[4] = (40, 70, 140); PAL[24] = PAL[25] = (80, 80, 220); PAL[23] = (60, 180, 60)   # BGR : peau, cheveux, levres, haut


def normales(P, m):
    dx = np.zeros_like(P); dy = np.zeros_like(P)
    dx[:, 1:-1] = P[:, 2:] - P[:, :-2]; dy[1:-1] = P[2:] - P[:-2]
    n = np.cross(dx, dy); n /= np.linalg.norm(n, axis=2, keepdims=True) + 1e-12
    n[n[..., 2] > 0] *= -1                                       # vers la camera
    im = ((n * [.5, -.5, -.5] + .5) * 255).astype(np.uint8)[..., ::-1]   # convention normal map (x droite, y haut, z vers nous)
    im[~m] = 0; return im


planches = []
for v in fo['vues']:
    f = raw / v / 'sapiens_raw_0.npz'
    if not f.exists(): continue
    d = np.load(f); P, a, sg, rgb = d['points'].astype(np.float32), d['alpha'], d['seg'], d['rgb']
    m = a > .5; z = P[..., 2]
    lo, hi = np.percentile(z[m], [2, 98]) if m.any() else (0, 1)
    dep = cv2.applyColorMap((np.clip((hi - z) / max(hi - lo, 1e-6), 0, 1) * 255).astype(np.uint8), cv2.COLORMAP_TURBO); dep[~m] = 0
    bgr = rgb[..., ::-1].copy(); segc = cv2.addWeighted(bgr, .35, PAL[sg], .65, 0); segc[sg == 0] = (bgr[sg == 0] * .3).astype(np.uint8)
    nrm = normales(P, m)
    h = 512; sc = h / P.shape[0]; tiles = [cv2.resize(x, (int(P.shape[1] * sc), h), interpolation=cv2.INTER_AREA) for x in (bgr, segc, dep, nrm)]
    for t, txt in zip(tiles, ('photo', 'segmentation', 'profondeur (proche = rouge)', 'normales')):
        cv2.putText(t, txt, (8, 22), cv2.FONT_HERSHEY_SIMPLEX, .6, (0, 0, 0), 3, cv2.LINE_AA); cv2.putText(t, txt, (8, 22), cv2.FONT_HERSHEY_SIMPLEX, .6, (255, 255, 255), 1, cv2.LINE_AA)
    out = ST / f'sapiens_{v}.jpg'; cv2.imwrite(str(out), np.concatenate(tiles, 1), [cv2.IMWRITE_JPEG_QUALITY, 88])
    ph = Path(rg.get('vues', {}).get(v, v)).name
    planches.append({'vue': v, 'photo': ph, 'principale': v == fo['principale'], 'url': f'/tetes/{nom}/studio/{out.name}'})

# nuage brut de la photo principale, dans le repere tete du studio
pr = fo['principale']; f = raw / pr / 'sapiens_raw_0.npz'; cf = raw / pr / 'cam_tete_repos.npz'
n_pts = 0
if f.exists() and cf.exists():
    d = np.load(f); c = np.load(cf); K = c['K'].astype(np.float64); o0, R0 = repere(c['Xc'].astype(np.float64))
    P, a, sg, rgb, (sx, sy) = d['points'].astype(np.float64), d['alpha'], d['seg'], d['rgb'], d['crop_xy']
    m = (a > .5) & (sg > 0); m[1::2] = False; m[:, 1::2] = False
    iy, ix = np.nonzero(m); z = P[iy, ix, 2]
    peau = np.isin(sg[iy, ix], [3]); s = o0[2] / np.median(z[peau] if peau.sum() > 100 else z)
    ray = np.stack([(ix + sx - K[0, 2]) / K[0, 0], (iy + sy - K[1, 2]) / K[1, 1], np.ones_like(z)], 1)
    Xc = ray * (z * s)[:, None]; Xh = (Xc - o0) @ R0
    pas = z * s / K[0, 0] * 2 * 1.1                              # taille ~ empreinte du pixel (1 pixel sur 2)
    col = rgb[iy, ix].astype(np.float64) / 255
    rec = np.empty(len(Xh), [('p', '<f4', 3), ('s', '<f4', 3), ('c', 'u1', 4), ('q', 'u1', 4)])
    rec['p'] = Xh; rec['s'] = np.stack([pas, pas, pas], 1); rec['c'] = np.concatenate([np.clip(col * 255, 0, 255), np.full((len(Xh), 1), 255)], 1).astype(np.uint8)
    rec['q'] = (255, 128, 128, 128); rec.tofile(ST / 'sapiens_brut.splat'); n_pts = len(Xh)
json.dump({'planches': planches, 'brut_points': n_pts}, open(ST / 'sapiens_visu.json', 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
print('OK sapiens_visu', len(planches), 'planches,', n_pts, 'points bruts')
