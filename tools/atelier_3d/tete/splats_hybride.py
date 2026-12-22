"""Tete en splats standard composee de trois sources, chacune la ou elle est la meilleure. worker (SHARP_PY), -I -X utf8.
usage : splats_hybride.py <dossier splats> [cheveux=sharp|sapiens] [peau=sapiens|maillage]   (lit travail.json, tete_sharp.ply, tete_sapiens.ply + tete_sapiens_classe.npy, comble_flame.ply)
  peau, visage, vetements : splats Sapiens2 plats et orientes (couleur = pixels de la photo), sauf la classe cheveux (4) ;
  cheveux                 : splats SHARP (volume, meches) : ceux qui tombent sur un pixel cheveux, ou hors de la personne (meches
                            fines detourees), ou nettement derriere la surface Sapiens2 (> 3 cm : arriere de la chevelure) ;
                            les splats SHARP en doublon de la surface Sapiens2 (meme pixel, moins de 3 cm) sont retires ;
  cheveux=sapiens         : les cheveux vus restent en Sapiens2 (pixels de la photo, plus fins) ; SHARP ne garde que les meches hors
                            de la personne et l'arriere de la chevelure ;
  peau=maillage           : peau, levres et tout le non vu en surfels poses sur le maillage recale (tete_maillage.ply, surfels_maillage.py) :
                            orientations propres, pas de rideaux sous le menton ; Sapiens2 ne garde que cheveux, vetements, etc. ;
                            le complement FLAME n'est plus utilise ;
  non vu                  : surfels poses sur FLAME, colores par la texture (comble_flame.ply), gardes seulement derriere la surface
                            vue (> 1 cm) ou hors de la personne.
Ecrit tete_hybride.ply, tete_hybride_source.npy (0 Sapiens2, 1 SHARP, 2 FLAME) et 'hybride' dans controle_sapiens.json.
Toutes les positions sont dans le repere camera OpenCV de la photo principale (comme les PLY d'entree)."""
import sys, json, numpy as np
from pathlib import Path
from plyfile import PlyData
sys.path.insert(0, str(Path(__file__).parent))
from calage_rayons import ecrire_ply

D = Path(sys.argv[1]); CHEV = sys.argv[2] if len(sys.argv) > 2 else 'sharp'; PEAU = sys.argv[3] if len(sys.argv) > 3 else 'sapiens'; J = json.load(open(D / 'travail.json', encoding='utf-8')); f = float(J['focale'])
S = np.load(Path(J['cam']).parent / 'sapiens_raw_0.npz'); sg, A, (x0, y0) = S['seg'], S['alpha'], S['crop_xy']; h, w = sg.shape
from PIL import Image, ImageOps
W, H = ImageOps.exif_transpose(Image.open(J['photo'])).size


def lit(p):
    e = PlyData.read(str(p))['vertex']; g = lambda *k: np.stack([np.asarray(e[x], np.float64) for x in k], 1)
    return dict(P=g('x', 'y', 'z'), c=np.clip(g('f_dc_0', 'f_dc_1', 'f_dc_2') * .28209479177387814 + .5, 0, 1), o=1 / (1 + np.exp(-g('opacity')[:, 0])),
                s=np.exp(g('scale_0', 'scale_1', 'scale_2')), q=g('rot_0', 'rot_1', 'rot_2', 'rot_3'))


def pix(P):
    u = f * P[:, 0] / P[:, 2] + W / 2 - x0; v = f * P[:, 1] / P[:, 2] + H / 2 - y0
    dans = (u >= 0) & (u < w) & (v >= 0) & (v < h); iu, iv = np.clip(u.astype(int), 0, w - 1), np.clip(v.astype(int), 0, h - 1)
    return iu, iv, dans


sa = lit(D / 'tete_sapiens.ply'); cl = np.load(D / 'tete_sapiens_classe.npy')
garde_sa = (cl != 0) if CHEV == 'sapiens' else (cl != 4) & (cl != 0)
if PEAU == 'maillage': garde_sa &= ~np.isin(cl, [3, 24, 25])
# profondeur de la surface Sapiens2 (hors cheveux) par case de 4 px
iu, iv, _ = pix(sa['P']); cell = 4; zs = np.full(((h + cell - 1) // cell, (w + cell - 1) // cell), np.inf)
np.minimum.at(zs, (iv[garde_sa] // cell, iu[garde_sa] // cell), sa['P'][garde_sa, 2])
zt_all = np.full_like(zs, np.inf); vis_sa = cl != 0                       # surface vue, cheveux compris (pour le complement FLAME)
np.minimum.at(zt_all, (iv[vis_sa] // cell, iu[vis_sa] // cell), sa['P'][vis_sa, 2])
sh = lit(D / 'tete_sharp.ply'); ju, jv, dans = pix(sh['P'])
cs = np.where(dans, sg[jv, ju], 0); al = np.where(dans, A[jv, ju], 0); zsur = np.where(dans, zs[jv // cell, ju // cell], np.inf)
cheveux = cs == 4; dehors = al < .5; derriere = sh['P'][:, 2] > zsur + .03
garde_sh = (dehors | derriere) if CHEV == 'sapiens' else (cheveux | dehors | derriere)
parts = [(sa, garde_sa, 0), (sh, garde_sh, 1)]
cf = D / 'comble_flame.ply'
if PEAU == 'maillage':
    # yeux : la paupiere FLAME n'a pas l'ouverture reelle de l'oeil et ses surfels, vus de chant, rayent l'iris. Dans le contour des yeux
    # (reperes MediaPipe de la photo, elargi de 35 %), on garde les splats Sapiens2 (pixels de la photo) et on retire ceux du maillage.
    import cv2
    ma = lit(D / 'tete_maillage.ply'); mu, mv, md = pix(ma['P'])
    Lm = np.array(next(iter(json.load(open(Path(J['cam']).parent / 'mp.json')).values()))['L']) - [x0, y0]
    yeux = np.zeros((h, w), np.uint8)
    for cont in ([33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246], [263, 249, 390, 373, 374, 380, 381, 382, 362, 398, 384, 385, 386, 387, 388, 466]):
        pts = Lm[cont]; c0 = pts.mean(0); cv2.fillPoly(yeux, [np.round(c0 + (pts - c0) * float(J.get('yeux_marge', 1.35))).astype(np.int32)], 1)
    yeux_mm = json.load(open(D / 'controle_sapiens.json', encoding='utf-8')).get('maillage', {}).get('yeux_maillage', False)
    if yeux_mm: garde_ma = np.ones(len(ma['P']), bool)            # yeux en maillage : globes FLAME, pas de splats Sapiens2 dans les yeux
    else:
        oeil_ma = md & (yeux[mv, mu] > 0); garde_ma = ~oeil_ma
        garde_sa |= np.isin(cl, [3, 24, 25]) & (yeux[iv, iu] > 0)
    parts = [(sa, garde_sa, 0), (sh, garde_sh, 1), (ma, garde_ma, 3)]; cf = D / '_pas_de_complement'
if cf.exists():
    fl = lit(cf); ku, kv, kd = pix(fl['P']); zt = np.where(kd, zt_all[kv // cell, ku // cell], np.inf); ak = np.where(kd, A[kv, ku], 0)
    garde_fl = (ak < .5) | (fl['P'][:, 2] > zt + .01)            # seulement derriere la surface vue (ou hors de la personne)
    parts.append((fl, garde_fl, 2))
cat = lambda k: np.concatenate([p[k][m] for p, m, _ in parts], 0)
src = np.concatenate([np.full(m.sum(), i, np.uint8) for _, m, i in parts])                 # 0 Sapiens2, 1 SHARP, 2 FLAME, 3 maillage
ecrire_ply(D / 'tete_hybride.ply', cat('P'), cat('c'), cat('o'), cat('s'), cat('q')); np.save(D / 'tete_hybride_source.npy', src)
st = dict(cheveux=CHEV, peau=PEAU, maillage=int((src == 3).sum()), maillage_retires_devant=int((~garde_ma).sum()) if PEAU == 'maillage' else 0, sapiens2=int(garde_sa.sum()), sapiens2_cheveux_retires=int(((cl == 4) & ~garde_sa).sum()), sharp=int(garde_sh.sum()), sharp_retires_doublons=int((~garde_sh).sum()),
          sharp_cheveux=int(cheveux.sum()), sharp_hors_personne=int((dehors & ~cheveux).sum()), sharp_derriere=int((derriere & ~cheveux & ~dehors).sum()),
          flame=int((src == 2).sum()), flame_retires_devant=int(len(fl['P']) - (src == 2).sum()) if cf.exists() else 0, total=int(len(src)))
cj = D / 'controle_sapiens.json'
c = json.load(open(cj, encoding='utf-8')) if cj.exists() else {}
c['hybride'] = st; json.dump(c, open(cj, 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
print('OK hybride', json.dumps(st))
