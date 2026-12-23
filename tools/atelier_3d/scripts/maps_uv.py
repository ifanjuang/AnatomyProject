"""Normal map (tangente, OpenGL, depuis la profondeur Sapiens alignee) et specularite approchee (residu Intrinsic) en UV FLAME, fusion par meilleure incidence, memes texels que l'atlas.
usage : maps_uv.py <personne> <nom=cam.npz,...> <sortie.jpg>"""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__)) + '/../tete'); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, json, numpy as np, cv2
from PIL import Image, ImageOps, ImageDraw
from scipy import ndimage as ndi
who = sys.argv[1]; O = __import__('os').environ.get('TETE_OUT', (RAC + '/TESTS/Outputs/')); RAW = O + f'9F-bake-uv-{who}-multi-20261216/'; DST = O + '9F-intrinsic-20261216/'
spec_ = [x.split('=') for x in sys.argv[2].split(',')]
FA = np.load((RAC + '/Face3D/RealDenseFace/weights/flame/flame_assets.npz')); f = FA['faces'].astype(int); cuv = FA['uvs'][FA['uv_faces']].astype(np.float64); S = 1024
def samp(img, x, y): return ndi.map_coordinates(img, [y, x], order=1, mode='constant')
unit = lambda x: x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-12)
NM = np.zeros((S, S, 3)); SP = np.zeros((S, S)); best = np.full((S, S), -1.)
for n, cam in spec_:
    C = np.load(cam); X = C['Xc'].astype(np.float64); K = C['K'].astype(np.float64); u = C['uv']
    X0, Y0 = max(int(u[:, 0].min()) - 120, 0), max(int(u[:, 1].min()) - 120, 0)
    d = np.load(RAW + f'{n}/v5_bake_H_auto.npz'); obs = (d['provenance'] == 1) & (d['face'] >= 0); yy, xx = np.where(obs); fi = d['face'][yy, xx]
    px = d['source_px'][yy, xx].astype(np.float64) + [X0, Y0]
    al = json.load(open(RAW + f'{n}/bake_v5.json'))['alignement']; Sp = np.load(RAW + f'{n}/sapiens_raw_0.npz'); sx, sy = Sp['crop_xy']
    ok = np.isfinite(Sp['points'][..., 2]) & (Sp['points'][..., 2] > 0) & (Sp['alpha'] > .5); Z = np.where(ok, al['a'] * Sp['points'][..., 2] + al['b'], 0.)
    face_w = u[:, 0].max() - u[:, 0].min(); s = max(1., face_w * .004)
    w = ndi.gaussian_filter(ok.astype(float), s); Z = ndi.gaussian_filter(Z, s) / np.maximum(w, 1e-6)
    h_, w_ = Z.shape; U, Vv = np.meshgrid(np.arange(w_) + sx, np.arange(h_) + sy)
    P = np.stack([(U - K[0, 2]) * Z / K[0, 0], (Vv - K[1, 2]) * Z / K[1, 1], Z], -1)
    N = unit(np.cross(np.gradient(P, axis=1), np.gradient(P, axis=0))); N *= -np.sign((N * P).sum(-1, keepdims=True))
    valid = ndi.binary_erosion(ok, iterations=3)
    mx, my = (px[:, 0] - sx).astype(np.float32)[None], (px[:, 1] - sy).astype(np.float32)[None]
    nc = unit(np.stack([samp(N[..., c], mx[0], my[0]) for c in range(3)], -1))
    vok = samp(valid.astype(np.float32), mx[0], my[0]) > .99
    tri = X[f]; e1, e2 = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]; fn = np.cross(e1, e2); VN = np.zeros_like(X)
    for k in range(3): np.add.at(VN, f[:, k], fn)
    VN = unit(VN); du1, du2 = cuv[:, 1] - cuv[:, 0], cuv[:, 2] - cuv[:, 0]; det = du1[:, 0] * du2[:, 1] - du1[:, 1] * du2[:, 0]
    Tf = (e1 * du2[:, 1:2] - e2 * du1[:, 1:2]) / det[:, None]; Bf = (e2 * du1[:, :1] - e1 * du2[:, :1]) / det[:, None]; VT = np.zeros_like(X); VB = np.zeros_like(X)
    for k in range(3): np.add.at(VT, f[:, k], unit(Tf)); np.add.at(VB, f[:, k], unit(Bf))
    c = cuv[fi] * [S, -S] + [-.5, S - .5]; a0, ab, ac = c[:, 0], c[:, 1] - c[:, 0], c[:, 2] - c[:, 0]; dt = ab[:, 0]*ac[:, 1] - ab[:, 1]*ac[:, 0]
    dx, dy = xx - a0[:, 0], yy - a0[:, 1]; b1 = (dx*ac[:, 1] - dy*ac[:, 0]) / dt; b2 = (ab[:, 0]*dy - ab[:, 1]*dx) / dt; b = np.stack([1-b1-b2, b1, b2], 1)[..., None]
    Ns = unit((b * VN[f[fi]]).sum(1)); T = (b * VT[f[fi]]).sum(1); T = unit(T - Ns * (T * Ns).sum(1, keepdims=True)); Bs = np.cross(Ns, T)
    Bs *= np.sign((Bs * (b * VB[f[fi]]).sum(1)).sum(1, keepdims=True))
    if 'normales' in Sp:                                              # normales Sapiens2 5B, plus fines et plus stables que la pente de la profondeur
        Ns2 = Sp['normales'].astype(np.float64); nc = unit(np.stack([samp(Ns2[..., c], mx[0], my[0]) for c in range(3)], -1)); w_r = np.ones(vok.sum())
        for _ in range(8):                                            # petite rotation commune : le modele voit un recadrage, pas la vraie direction de la camera
            U_, _, Vt = np.linalg.svd((nc[vok] * w_r[:, None]).T @ Ns[vok]); R_ = Vt.T @ np.diag([1, 1, np.sign(np.linalg.det(Vt.T @ U_.T))]) @ U_.T
            w_r = 1 / (1 + (np.degrees(np.arccos(np.clip((nc[vok] @ R_.T * Ns[vok]).sum(1), -1, 1))) / 10) ** 2)
        nc = nc @ R_.T
    tn = np.stack([(nc * T).sum(1), (nc * Bs).sum(1), np.maximum((nc * Ns).sum(1), .2)], 1); tn = unit(tn)
    spimg = np.asarray(ImageOps.exif_transpose(Image.open(DST + f'spec/{who}/{n}.png')).convert('L'), dtype=np.float32)
    sv = samp(spimg, px[:, 0], px[:, 1])
    inc = d['incidence'][yy, xx]; take = inc > best[yy, xx]; y_, x_ = yy[take], xx[take]; best[y_, x_] = inc[take]
    SP[y_, x_] = sv[take]; NM[y_, x_] = np.where(vok[take, None], tn[take], [0, 0, 1])
o = best >= 0
nimg = np.zeros((S, S, 3), np.uint8); nimg[:] = (128, 128, 255); nimg[o] = ((NM[o] * .5 + .5) * 255).round().astype(np.uint8); Image.fromarray(nimg).save(DST + f'{who}_normal.png')
simg = np.zeros((S, S), np.uint8); simg[o] = SP[o].clip(0, 255).astype(np.uint8); Image.fromarray(simg).save(DST + f'{who}_specular.png')
alb = Image.open(DST + f'{who}_albedo_grain.png').convert('RGB')
disp = (255 * np.clip(simg / max(np.quantile(simg[o], .995), 1), 0, 1)).astype(np.uint8)
ps = [('albedo + grain', alb), ('normal (tangente)', Image.fromarray(nimg)), ('specular approche (contraste etire)', Image.fromarray(disp).convert('RGB'))]
im = Image.new('RGB', (3*640, 660), (30, 30, 30))
for i, (t, p) in enumerate(ps): im.paste(p.crop((100, 60, 960, 960)).resize((640, 640)), (i*640, 20)); ImageDraw.Draw(im).text((i*640+6, 4), f'{who} - {t}', fill=(255, 255, 255))
im.save(sys.argv[3], quality=88); print(who, 'texels', int(o.sum()), 'ecart angulaire median au maillage lisse (deg)', float(np.median(np.degrees(np.arccos(np.clip(NM[o][:, 2], -1, 1))))), 'spec p50/p99', np.quantile(simg[o], [.5, .99]).tolist())
