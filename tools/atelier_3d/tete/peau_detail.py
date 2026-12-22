"""Peau detaillee : vrais plis (normales Pixel3DMM de chaque photo) en normal map, et albedo par retrait de l'eclairage
(harmoniques spheriques d'ordre 2 ajustees sur ces normales), sans le lissage d'Intrinsic. worker, -I.
usage : peau_detail.py <dossier travail de la tete> <nom> <cle principale> [gain_plis=1.0] [albedo de remplissage=albedo_freeuv_apres.png] [couleur=base|photos]
couleur base : teinte de l'albedo de remplissage + detail fin des photos (robuste aux balances de blanc) ; photos : teinte des photos
Ecrit dans 9F-maps-20261216/<nom>/ : normal_plis.png (tangente, comme normal.png), normal_plis_pores.png (avec les pores),
specular_plis.png (zones + reflets des photos), sss.png (R force de diffusion /1,5, G finesse : oreilles, narines),
albedo_plis.png (couleur des photos sans eclairage, zones non vues = albedo FreeUV recale), peau_detail.json (rapport)."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, json, numpy as np, cv2
from pathlib import Path
from PIL import Image, ImageOps
from scipy import ndimage as ndi
sys.path.insert(0, str(Path(__file__).parent)); from flame_outils import idx
from chemins import CH
TR, who, princ = Path(sys.argv[1]), sys.argv[2], sys.argv[3]; GAIN = float(sys.argv[4]) if len(sys.argv) > 4 else 1.; REMP = sys.argv[5] if len(sys.argv) > 5 else 'albedo_freeuv_apres.png'; COULEUR = sys.argv[6] if len(sys.argv) > 6 else 'base'
RAW = TR / f'9F-bake-uv-{who}-multi-20261216'; MAPS = TR / f'9F-maps-20261216/{who}'; PP = Path(CH['P3D_TRAVAIL']) / 'preprocessed'
A = np.load((RAC + '/Face3D/RealDenseFace/weights/flame/flame_assets.npz')); f = A['faces'].astype(int); cuv = A['uvs'][A['uv_faces']].astype(np.float64); S = 1024
unit = lambda x: x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-12)
views = [p.name for p in RAW.iterdir() if (p / 'v5_bake_H_auto.npz').exists() and (PP / f'm_{p.name}' / 'p3dmm/normals/00000.png').exists()]
photos = json.load(open(TR.parent / 'reglages.json', encoding='utf-8'))['photos'] if (TR.parent / 'reglages.json').exists() else []

# texel -> (face, barycentriques), commun a toutes les vues (meme atlas)
FID = np.full((S, S), -1)
for n in views: q = np.load(RAW / n / 'v5_bake_H_auto.npz')['face']; FID = np.where(FID < 0, q, FID)
ok = FID >= 0; rr, cc = np.nonzero(ok); fi = FID[ok]
uv = np.stack([(cc + .5) / S, 1 - (rr + .5) / S], 1); t = cuv[fi]; v0, v1, v2 = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0], uv - t[:, 0]
d = v0[:, 0] * v1[:, 1] - v0[:, 1] * v1[:, 0]; d = np.where(np.abs(d) < 1e-12, 1e-12, d)
b1 = (v2[:, 0] * v1[:, 1] - v2[:, 1] * v1[:, 0]) / d; b2 = (v0[:, 0] * v2[:, 1] - v0[:, 1] * v2[:, 0]) / d; BAR = np.clip(np.stack([1 - b1 - b2, b1, b2], 1), 0, 1); BAR /= BAR.sum(1, keepdims=True)

def repere(X):
    """normale lissee, tangente, bitangente par texel (meme calcul que render_heads)"""
    t = X[f]; fn = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    if (unit(fn) * unit(t.mean(1) - X.mean(0))).sum(1).mean() < 0: fn = -fn
    e1, e2 = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]; d1, d2 = cuv[:, 1] - cuv[:, 0], cuv[:, 2] - cuv[:, 0]; det = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]
    det = np.where(np.abs(det) < 1e-12, 1e-12, det); Tf = unit((e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) / det[:, None]); Bf = unit((e2 * d1[:, :1] - e1 * d2[:, :1]) / det[:, None])
    VN, VT, VB = (np.zeros_like(X) for _ in range(3))
    for k in range(3): np.add.at(VN, f[:, k], fn); np.add.at(VT, f[:, k], Tf); np.add.at(VB, f[:, k], Bf)
    g = lambda V: (BAR[..., None] * unit(V)[f[fi]]).sum(1)
    Nn = unit(g(VN)); Tn = g(VT); Tn = unit(Tn - Nn * (Tn * Nn).sum(1, keepdims=True)); Bn = np.cross(Nn, Tn); Bn *= np.sign((Bn * g(VB)).sum(1, keepdims=True))
    return Nn, Tn, Bn

def flou(x, w, s):
    """moyenne locale ponderee dans l'atlas (convolution normalisee), x (n,k) sur les texels ok"""
    out = np.zeros((len(x), x.shape[1])); W = np.zeros((S, S)); W[ok] = w; Wb = ndi.gaussian_filter(W, s)
    for j in range(x.shape[1]): I = np.zeros((S, S)); I[ok] = x[:, j] * w; out[:, j] = ndi.gaussian_filter(I, s)[ok] / np.maximum(Wb[ok], 1e-6)
    return out

CLARTE = {}
def mesure_detail(dt):
    """grain en log : la couleur varie peu (une ombre ou un bord donnait du rouge et du vert), le clair est borne, les taches sombres sont gardees"""
    l = dt.mean(1, keepdims=True); c = dt - l; b = lambda x, k: k * np.tanh(x / k); return np.where(l > 0, b(l, .16), b(l, .45)) + b(c, .07)

def sh9(n):
    x, y, z = n.T; return np.stack([np.ones_like(x), x, y, z, x * y, x * z, y * z, x * x - y * y, 3 * z * z - 1], 1)

def kabsch(P, Q):
    pc, qc = P.mean(0), Q.mean(0); U, _, Vt = np.linalg.svd((P - pc).T @ (Q - qc)); D = np.eye(3); D[2, 2] = np.sign(np.linalg.det(U @ Vt)); return (U @ D @ Vt).T

Xr = np.load(RAW / princ / 'cam_tete_repos.npz')['Xc'].astype(np.float64); Nr, Tr_, Br = repere(Xr)
peau = np.zeros(5023, bool); peau[idx('face')] = True
for k in ('left_eyeball', 'right_eyeball', 'lips', 'left_eye_region', 'right_eye_region'): peau[idx(k)] = False
tpeau = (BAR * peau[f[fi]]).sum(1) > .99
D_acc = np.zeros((len(fi), 3)); W_acc = np.zeros(len(fi)); ALB = {}; HL = {}; rap = {}
for n in views:
    bk = np.load(RAW / n / 'v5_bake_H_auto.npz'); obs = (bk['provenance'] == 1)[ok]; inc = np.clip(bk['incidence'][ok], 0, 1); px = bk['source_px'][ok]
    w = PP / f'm_{n}'; y0, y1, x0, x1 = np.load(w / 'crop_ymin_ymax_xmin_xmax.npy')[:4]
    nimg = np.asarray(Image.open(w / 'p3dmm/normals/00000.png').convert('RGB')).astype(np.float64) / 255 * 2 - 1; Hn = nimg.shape[0]
    cam = np.load(RAW / n / 'cam_tete.npz'); Xc = cam['Xc'].astype(np.float64); Nc, _, _ = repere(Xc)
    X0 = max(int(cam['uv'][:, 0].min()) - 120, 0); Y0 = max(int(cam['uv'][:, 1].min()) - 120, 0)   # recadrage de bake_vue : source_px est relatif a ce coin
    cx = (px[:, 0] + X0 - x0) * Hn / (x1 - x0) - .5; cy = (px[:, 1] + Y0 - y0) * Hn / (y1 - y0) - .5; e = 1.
    dans = obs & (cx > 1) & (cy > 1) & (cx < Hn - 2) & (cy < Hn - 2)
    Np0 = np.stack([ndi.map_coordinates(nimg[..., k], [cy, cx], order=1, mode='nearest') for k in range(3)], 1); best = None
    for sg in [np.array(s_) for s_ in ((1, 1, 1), (1, -1, -1), (1, -1, 1), (1, 1, -1), (-1, 1, 1), (-1, -1, -1), (-1, -1, 1), (-1, 1, -1))]:
        a = np.median((unit(Np0 * sg) * Nc)[dans & tpeau].sum(1)) if (dans & tpeau).sum() > 500 else -1
        if best is None or a > best[0]: best = (a, e, sg, unit(Np0 * sg), dans)
    a, e, sg, Np, dans = best; rap[n] = {'accord_normales_median': round(float(a), 3), 'signes': sg.tolist(), 'echelle': e, 'texels': int(dans.sum())}
    if a < .8: print(n, 'normales Pixel3DMM non alignees (accord', round(a, 3), '), vue ignoree'); continue
    # detail = normale Pixel3DMM moins sa version lissee, ramene dans le repere de repos
    Np = np.nan_to_num(Np); lo = unit(flou(Np, dans.astype(float), 10)); det = np.nan_to_num(Np - lo) * dans[:, None]
    R = kabsch(Xc, Xr); det_r = det @ R.T
    wv = dans * inc ** 4; D_acc += det_r * wv[:, None]; W_acc += wv
    # eclairage de la photo : SH9 sur les normales completes (maillage + plis), dans le repere camera
    Nfull = unit(Nc + GAIN * det); I = (np.asarray(Image.open(RAW / n / 'v5_atlas_H_auto.png').convert('RGB')).astype(np.float64)[ok] / 255) ** 2.2
    m = dans & tpeau & (inc > .35) & (I.sum(1) > .02) & np.isfinite(Nfull).all(1) & np.isfinite(I).all(1); Nfull = np.nan_to_num(Nfull); Y = sh9(Nfull); L = np.zeros((9, 3)); keep = m.copy()
    for it in range(3):
        for c in range(3): L[:, c] = np.linalg.lstsq(Y[keep], I[keep, c], rcond=None)[0]
        r = np.abs(I - Y @ L).sum(1); keep = m & (r < np.quantile(r[m], .8))
    Sh = np.clip(Y @ L, 1e-3, None); Sl = Sh.mean(1, keepdims=True); alb = I / np.maximum(Sl, .02 * np.median(Sl[m]))   # division par la luminance de l'eclairage seulement
    alb *= np.median(I[m], 0) / np.median(alb[m], 0)
    lum = lambda x: x @ np.array([.2126, .7152, .0722]); mod = lum(flou(alb, m.astype(float), 6) * Sl)          # modele diffus sans le grain
    q_ = lum(flou(I, dans.astype(float), 3)) / max(np.median(lum(I)[m]), 1e-4); CLARTE[n] = np.clip((q_ - .2) / .4, 0, 1)      # peau dans l'ombre : bruit et couleur fausse, peu de poids dans le grain
    HL[n] = (np.clip((lum(I) - mod) / np.maximum(mod, 1e-3), 0, 2) * m, (dans * inc ** 6) * m)                # reflets de la photo (peau grasse, zone T)
    ALB[n] = (alb, dans * inc ** 6, m); rap[n]['sh_l0'] = L[0].round(3).tolist()
    print(n, 'accord normales', 'nan Nc', int((~np.isfinite(Nc)).any(1).sum()), 'garde', int(m.sum()), round(a, 3), 'texels', int(dans.sum()), flush=True)

if not ALB: sys.exit('aucune vue exploitable')
# normal map des plis
D = np.where(W_acc[:, None] > 1e-6, D_acc / np.maximum(W_acc[:, None], 1e-6), 0); vu = W_acc > 1e-6
Wm = np.zeros((S, S)); Wm[ok] = vu; Wm = np.clip(ndi.distance_transform_edt(Wm > 0) / 12., 0, 1)[ok]   # fondu vers le maillage lisse au bord du vu
No = unit(Nr + GAIN * D * Wm[:, None])
tan = np.stack([(No * Tr_).sum(1), (No * Br).sum(1), (No * Nr).sum(1)], 1)
nm = np.zeros((S, S, 3)); nm[:] = (0, 0, 1); nm[ok] = tan; Image.fromarray(((nm * .5 + .5) * 255).round().clip(0, 255).astype(np.uint8)).save(MAPS / 'normal_plis.png')
po = np.asarray(Image.open(MAPS / 'normal_pores.png').convert('RGB')).astype(np.float64) / 255 * 2 - 1; ln = np.asarray(Image.open(MAPS / 'normal.png').convert('RGB')).astype(np.float64) / 255 * 2 - 1
Sp = po.shape[0]; rz = lambda x: cv2.resize(x.astype(np.float32), (Sp, Sp), interpolation=cv2.INTER_LINEAR).astype(np.float64); pp = rz(nm); pp[..., :2] += po[..., :2] - rz(ln)[..., :2]; pp = unit(pp)   # pores = ce que normal_pores ajoute a normal
Image.fromarray(((pp * .5 + .5) * 255).round().clip(0, 255).astype(np.uint8)).save(MAPS / 'normal_plis_pores.png')
# albedo : gains par vue calés sur la principale, fusion ponderee par l'incidence
ref = princ if princ in ALB else next(iter(ALB)); g = {}
for n, (a, w, m) in ALB.items():
    c = m & ALB[ref][2] if n != ref else m
    g[n] = np.median(ALB[ref][0][c], 0) / np.median(a[c], 0) if c.sum() > 2000 else np.median(ALB[ref][0][ALB[ref][2]], 0) / np.median(a[m], 0)
acc = np.zeros((len(fi), 3)); wa = np.zeros(len(fi))
for n, (a, w, m) in ALB.items(): acc += a * g[n] * w[:, None]; wa += w
tete_ok = np.ones(5023, bool)
for k in ('neck', 'boundary'):
    try: tete_ok[idx(k)] = False                                  # le cou : main, col, bijoux sur les photos -> FreeUV
    except Exception: pass
tok = (BAR * tete_ok[f[fi]]).sum(1) > .99
fus = acc / np.maximum(wa[:, None], 1e-9); vu = (wa > 1e-6) & tok
fr = (np.asarray(Image.open(MAPS / REMP).convert('RGB')).astype(np.float64)[ok] / 255) ** 2.2
cal = vu & tpeau; fr = fr * (np.median(fus[cal], 0) / np.median(fr[cal], 0))
# raccord : rapport basse frequence vu/FreeUV, mesure sur le vu et prolonge partout, puis fondu large
rap_bf = np.log(np.maximum(flou(fus, vu.astype(float), 25), 1e-4)) - np.log(np.maximum(flou(fr, vu.astype(float), 25), 1e-4))
Wl = np.zeros((S, S)); Wl[ok] = vu; Wb = ndi.gaussian_filter(Wl, 60)
R3 = np.zeros((len(fi), 3))
for j in range(3): I_ = np.zeros((S, S)); I_[ok] = rap_bf[:, j] * vu; R3[:, j] = (ndi.gaussian_filter(I_, 60)[ok] / np.maximum(Wb[ok], 1e-6))
R3 = np.where(vu[:, None], rap_bf, R3); fr = fr * np.exp(np.clip(R3, -1, 1))
Wv = np.zeros((S, S)); Wv[ok] = vu; Wv = np.clip(ndi.distance_transform_edt(ndi.binary_erosion(Wv > 0, iterations=3)) / 30., 0, 1)[ok][:, None]
out = fus * Wv + fr * (1 - Wv)
if COULEUR == 'base':   # couleur d'ensemble = albedo de remplissage (harmonise), on ne prend aux photos que le detail fin (grain, taches, rougeurs)
    base = (np.asarray(Image.open(MAPS / REMP).convert('RGB')).astype(np.float64)[ok] / 255) ** 2.2
    # grain calcule photo par photo, puis fondu : calcule apres la fusion, chaque frontiere entre deux photos devenait un trait
    num = np.zeros_like(fus); den = np.zeros(len(fi))
    for n, (a, w, m) in ALB.items():
        vm = (w > 1e-6) & tok; dt = np.log(np.maximum(a, 1e-4)) - np.log(np.maximum(flou(a, vm.astype(float), 8), 1e-4)); dt = mesure_detail(dt); ec = CLARTE[n]; M_ = np.zeros((S, S), bool); M_[ok] = vm; bd = np.clip((ndi.distance_transform_edt(ndi.binary_opening(M_, iterations=2))[ok] - 3) / 24., 0, 1); p_ = w * bd * ec; num += np.nan_to_num(dt) * p_[:, None]; den += p_
    den_ = np.zeros((S, S)); den_[ok] = den; f_ = np.clip(den / .02, 0, 1)[:, None]; det_c = np.exp(np.clip(num / np.maximum(den, 1e-9)[:, None], -.55, .5)); det_c = 1 + (det_c - 1) * Wv * f_
    out = base * np.where(vu[:, None], det_c, 1.)
fa = np.asarray(Image.open(MAPS / REMP).convert('RGB')).copy(); fa[ok] = (np.clip(out, 0, 1) ** (1 / 2.2) * 255).round().astype(np.uint8)
Image.fromarray(fa).save(MAPS / 'albedo_plis.png')
# --- carte speculaire : zones existantes moduleees par les reflets vus sur les photos ---
h = sum(a * w for a, w in HL.values()) / np.maximum(sum(w for _, w in HL.values()), 1e-9); hv = sum(w for _, w in HL.values()) > 1e-6
h = flou(h[:, None], hv.astype(float), 4)[:, 0]; q = np.quantile(h[hv], .97) if hv.sum() > 1000 else 1.
spz = np.asarray(Image.open(MAPS / 'specular_zones.png')).astype(np.float64); Sz = spz.shape[0]
hn = np.clip(h / max(q, 1e-3), 0, 1); med = float(np.median(hn[hv])) if hv.sum() else .35
hm = np.full((S, S), med); hm[ok] = np.where(hv, hn, med); Wh = np.zeros((S, S)); Wh[ok] = hv
Wh = np.clip(ndi.distance_transform_edt(ndi.binary_erosion(Wh > 0, iterations=2)) / 25., 0, 1); hm = ndi.gaussian_filter(hm, 2) * Wh + med * (1 - Wh)
if Sz != S: hm = cv2.resize(hm.astype(np.float32), (Sz, Sz)).astype(np.float64)
Image.fromarray((spz * (1 + 1.2 * (hm - med))).clip(0, 255).round().astype(np.uint8)).save(MAPS / 'specular_plis.png')
# --- carte SSS (R : force de diffusion, G : finesse pour la lumiere qui traverse, B : 0) en UV, par regions FLAME ---
fr_, tr_ = np.full(5023, 1.), np.zeros(5023)
for k, a_, t_ in (('scalp', .7, 0.), ('forehead', .8, 0.), ('nose', 1.15, .06), ('lips', 1.35, 0.), ('left_ear', 1.3, .9), ('right_ear', 1.3, .9), ('neck', .9, 0.), ('eye_region', 1.05, 0.)):
    v_ = idx(k); fr_[v_] = a_; tr_[v_] = t_
for k in ('left_eyeball', 'right_eyeball'): fr_[idx(k)] = 0
SSSm = np.zeros((S, S, 3))
for i_ in range(len(f)):
    p_ = np.stack([cuv[i_, :, 0] * S - .5, (1 - cuv[i_, :, 1]) * S - .5], 1); x0_, y0_ = np.maximum(np.floor(p_.min(0)).astype(int), 0); x1_, y1_ = np.minimum(np.ceil(p_.max(0)).astype(int) + 1, S)
    a0, b_, c_ = p_[0], p_[1] - p_[0], p_[2] - p_[0]; dt = b_[0] * c_[1] - b_[1] * c_[0]
    if abs(dt) < 1e-9 or x1_ <= x0_ or y1_ <= y0_: continue
    gx, gy = np.meshgrid(np.arange(x0_, x1_) - a0[0], np.arange(y0_, y1_) - a0[1]); u_ = (gx * c_[1] - gy * c_[0]) / dt; w_ = (b_[0] * gy - b_[1] * gx) / dt; m_ = (u_ >= -.02) & (w_ >= -.02) & (u_ + w_ <= 1.02)
    bb = np.stack([1 - u_ - w_, u_, w_], -1); tri = f[i_]
    SSSm[y0_:y1_, x0_:x1_][m_] = np.stack([(bb * fr_[tri]).sum(-1), (bb * tr_[tri]).sum(-1), np.zeros_like(u_)], -1)[m_]
lv = np.asarray(Image.open(MAPS / 'albedo_plis.png').convert('RGB')).astype(np.float64) / 255     # un peu plus de diffusion la ou la peau est rouge (joues, levres)
rouge = np.clip((lv[..., 0] - lv[..., 1]) * 4 - .3, 0, .5); SSSm[..., 0] = SSSm[..., 0] * (1 + .3 * rouge)
SSSm = np.stack([ndi.gaussian_filter(SSSm[..., c], 6) for c in range(3)], -1)
Image.fromarray((SSSm / 1.5 * 255).clip(0, 255).round().astype(np.uint8)).save(MAPS / 'sss.png')   # R = force / 1,5
rap['gains'] = {n: x.round(3).tolist() for n, x in g.items()}; json.dump(rap, open(MAPS / 'peau_detail.json', 'w'), indent=1)
print('ecrit : normal_plis.png, normal_plis_pores.png, albedo_plis.png, specular_plis.png, sss.png')
