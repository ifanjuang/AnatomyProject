"""Texture GNM cuite depuis les photos + export GLB pour le studio.
usage : gnm_texture.py <gnm.npz> <dossier sortie> [<cam_tete_repos.npz de la photo principale>] [cote texture]
- chaque texel (UV GNM par triangle) est projete dans chaque photo, garde s'il est vu (tampon de profondeur), pondere par le cosinus
  (photo principale x3) ; les trous sont combles par diffusion.
- GLB : maillage pose dans la camera de la photo principale ; avec cam_tete_repos (FLAME du pipeline), il est exprime dans le
  repere tete du studio (le meme que l'export), sinon en repere camera (y et z retournes).
Ecrit gnm_texture.png, gnm.glb, gnm_texture.json"""
import sys, json, struct
from pathlib import Path
import numpy as np, cv2
from PIL import Image, ImageOps
sys.path.insert(0, str(Path(__file__).parent)); from chemins import donnee

G = np.load(sys.argv[1]); O = Path(sys.argv[2]); O.mkdir(parents=True, exist_ok=True)
CAMF = sys.argv[3] if len(sys.argv) > 3 and sys.argv[3] not in ('', '-') else None
N = int(sys.argv[4]) if len(sys.argv) > 4 else 2048
# 5e argument (option) : dossier des vues brutes du pipeline ; avec gnm/job.json ('vues', meme ordre que les photos), la segmentation
# Sapiens2 de chaque photo retire de la cuisson le fond, les vetements, les lunettes et les CHEVEUX (meches devant la peau)
RAWD = Path(sys.argv[5]) if len(sys.argv) > 5 and sys.argv[5] not in ('', '-') else None
EXCLU = [0, 1, 2, 4]
F = G['triangles'].astype(np.int64); UV = G['triangle_uvs'].astype(np.float64); Vs = G['vertices'].astype(np.float64); Ks = G['K'].astype(np.float64)
photos = [str(p) for p in G['photos']]; nf = len(photos)


def raster(P2, z, taille, attr=None):
    """tampon : pour chaque pixel, triangle le plus proche et barycentriques. P2 (T,3,2) pixels, z (T,3)"""
    W, H = taille; zb = np.full((H, W), np.inf, np.float32); tid = np.full((H, W), -1, np.int32); bc = np.zeros((H, W, 3), np.float32)
    x0 = np.clip(np.floor(P2[..., 0].min(1)), 0, W - 1).astype(int); x1 = np.clip(np.ceil(P2[..., 0].max(1)), 0, W - 1).astype(int)
    y0 = np.clip(np.floor(P2[..., 1].min(1)), 0, H - 1).astype(int); y1 = np.clip(np.ceil(P2[..., 1].max(1)), 0, H - 1).astype(int)
    for t in range(len(P2)):
        if x1[t] < x0[t] or y1[t] < y0[t]: continue
        a, b, c = P2[t]; d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(d) < 1e-12: continue
        xs, ys = np.meshgrid(np.arange(x0[t], x1[t] + 1) + .5, np.arange(y0[t], y1[t] + 1) + .5)
        l0 = ((b[1] - c[1]) * (xs - c[0]) + (c[0] - b[0]) * (ys - c[1])) / d; l1 = ((c[1] - a[1]) * (xs - c[0]) + (a[0] - c[0]) * (ys - c[1])) / d; l2 = 1 - l0 - l1
        m = (l0 >= -1e-4) & (l1 >= -1e-4) & (l2 >= -1e-4)
        if not m.any(): continue
        zz = l0 * z[t, 0] + l1 * z[t, 1] + l2 * z[t, 2]; iy, ix = ys[m].astype(int), xs[m].astype(int); zz = zz[m]
        ok = zz < zb[iy, ix]; iy, ix = iy[ok], ix[ok]
        zb[iy, ix] = zz[ok]; tid[iy, ix] = t; bc[iy, ix] = np.stack([l0[m][ok], l1[m][ok], l2[m][ok]], 1)
    return zb, tid, bc


# 1. UV GNM en UDIM : tuile 1001 peau, 1002-1005 yeux, 1006-1007 dents, langue, interieur de bouche (sans photo : couleur unie)
grp_v = G['vertex_groups']                                                        # 0 : cou et epaules
UD = np.load(donnee('gnm_udim.npz')); TU = UD['tuiles']; UVd = UD['uv_udim'].astype(np.float64)
assert len(TU) == len(F)
UVl = UVd - np.stack([(TU - 1001) % 10, (TU - 1001) // 10], -1)[:, None, :]        # coordonnees locales a la tuile
CUIRE = {1001: ('peau', N), **{t: (f'oeil_{t}', max(256, N // 4)) for t in (1002, 1003, 1004, 1005)}}   # 1002-1005 : les deux yeux (globe + cornee)

vues = []                                                                           # par photo : image, tampon de profondeur, echelle
for k in range(nf):
    V = Vs[k]; K = Ks[k]
    im = np.array(ImageOps.exif_transpose(Image.open(photos[k])).convert('RGB')); H, W = im.shape[:2]
    s = min(1., 1600 / max(H, W)); Wd, Hd = int(W * s), int(H * s)
    T3 = V[F]; p = T3 @ K.T; P2 = p[..., :2] / p[..., 2:] * s
    zb, _, _ = raster(P2, T3[..., 2], (Wd, Hd))
    n = np.cross(T3[:, 1] - T3[:, 0], T3[:, 2] - T3[:, 0]); n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
    seg = None
    if RAWD and (Path(sys.argv[1]).parent / 'job.json').exists():
        vj = json.load(open(Path(sys.argv[1]).parent / 'job.json', encoding='utf-8')).get('vues', [])
        f_s = RAWD / vj[k] / 'sapiens_raw_0.npz' if k < len(vj) else None
        if f_s and f_s.exists():
            S_ = np.load(f_s); ok_ = (S_['alpha'] > .5) & ~np.isin(S_['seg'], EXCLU)
            seg = np.zeros((H, W), bool); x0_, y0_ = [int(v) for v in S_['crop_xy']]; h_, w_ = ok_.shape
            seg[y0_:y0_ + h_, x0_:x0_ + w_] = ok_[:max(0, min(h_, H - y0_)), :max(0, min(w_, W - x0_))]
            seg = cv2.erode(seg.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0          # marge au bord des meches
            print(f'photo {k} : masque Sapiens2, {100 * (1 - ok_.mean()):.0f} % du cadrage exclu', flush=True)
    vues.append((im, zb, s, T3, n, K, seg))


def cuire(tuile, Nt):
    sel = TU == tuile
    uvp = np.stack([UVl[..., 0] * Nt, (1 - UVl[..., 1]) * Nt], -1)
    _, TT, BB = raster(np.where(sel[:, None, None], uvp, -10.), np.zeros(F.shape), (Nt, Nt))
    tex_ok = TT >= 0; ty, tx = np.nonzero(tex_ok); tt = TT[ty, tx]; bb = BB[ty, tx]
    cols, ws = [], []
    for k, (im, zb, s, T3, n, K, seg) in enumerate(vues):
        H, W = im.shape[:2]; Hd, Wd = zb.shape
        X = (T3[tt] * bb[..., None]).sum(1); q = X @ K.T; u = q[:, :2] / q[:, 2:]
        cs = np.abs((n[tt] * X / np.linalg.norm(X, axis=1, keepdims=True)).sum(1))      # orientation des triangles GNM non coherente
        ui, vi = np.clip((u[:, 0] * s).astype(int), 0, Wd - 1), np.clip((u[:, 1] * s).astype(int), 0, Hd - 1)
        dans = (u[:, 0] >= 0) & (u[:, 0] < W) & (u[:, 1] >= 0) & (u[:, 1] < H)
        vu = dans & (X[:, 2] <= zb[vi, ui] + .004) & (cs > .25)
        if seg is not None: vu &= seg[np.clip(u[:, 1].astype(int), 0, H - 1), np.clip(u[:, 0].astype(int), 0, W - 1)]
        n_ = len(u); L_ = (n_ + 1023) // 1024 * 1024; mx = np.zeros(L_, np.float32); my = np.zeros(L_, np.float32); mx[:n_], my[:n_] = u[:, 0], u[:, 1]
        col = cv2.remap(im, mx.reshape(-1, 1024), my.reshape(-1, 1024), cv2.INTER_LINEAR).reshape(-1, 3)[:n_].astype(np.float32) / 255
        w = np.where(vu, np.clip((cs - .25) / .5, 0, 1) ** 2 * (3. if k == 0 else 1.), 0.)
        cols.append(col); ws.append(w)
    # exposition : gain par canal VARIABLE dans l'espace (eclairage different d'une photo a l'autre) : rapport photo principale / photo k,
    # moyenne locale sur les texels vus franchement par les deux, prolonge par inpainting la ou seule la photo k voit (tempe, profil)
    nl = 48; ix_ = (tx * nl // Nt).clip(0, nl - 1); iy_ = (ty * nl // Nt).clip(0, nl - 1); gains = []
    def carte(v, m):
        a = np.zeros((nl, nl, v.shape[1] if v.ndim > 1 else 1)); np.add.at(a, (iy_[m], ix_[m]), v[m].reshape(m.sum(), -1)); return a
    for k in range(1, len(cols)):
        ov = (ws[0] > .3) & (ws[k] > .3) & (cols[0].max(1) < .95) & (cols[k].max(1) < .95)
        if ov.sum() < 2000: gains.append('-'); continue
        g_glob = np.clip(np.median(cols[0][ov], 0) / np.maximum(np.median(cols[k][ov], 0), 1e-3), .75, 1.35)
        n_ = carte(np.ones(len(tt)), ov)[..., 0]; r = carte(cols[0], ov) / np.maximum(carte(cols[k], ov), 1e-3)
        bon = n_ > 30; r[~bon] = g_glob
        r = np.clip(r, .6, 1.6); lr = np.log(r).astype(np.float32)
        if (~bon).any() and bon.any():                                             # prolonge les rapports mesures vers les cases sans recouvrement
            for _ in range(60):
                lb = cv2.blur(lr, (3, 3)); lr = np.where(bon[..., None], lr, lb)
        lr = cv2.GaussianBlur(lr, (0, 0), 2.); gmap = np.exp(cv2.resize(lr, (Nt, Nt), interpolation=cv2.INTER_CUBIC))   # interpolation lisse
        gk = gmap[ty, tx]; cols[k] = np.clip(cols[k] * gk, 0, 1)
        gains.append([round(float(x), 2) for x in np.percentile(gk[ws[k] > 0].mean(1), [5, 50, 95])])
    # ombres portees (meches) sur le cou : texels du cou nettement plus sombres que la peau du cou vue -> ecartes
    cou = (grp_v[F[tt]] == 0).all(1)
    if cou.any():
        for k in range(len(cols)):
            L = cols[k].mean(1); vk = (ws[k] > 0) & cou
            if vk.sum() > 500:
                ref = np.percentile(L[vk], 70); ws[k] = np.where(cou & (L < .72 * ref), 0., ws[k])
    print(f'  tuile {tuile} : gain local photo -> principale (p5, mediane, p95) {gains}', flush=True)
    acc = sum(c * w[:, None] for c, w in zip(cols, ws)); wsum = sum(ws)
    tex = np.zeros((Nt, Nt, 3), np.float32); have = np.zeros((Nt, Nt), bool)
    ok = wsum > 1e-6; tex[ty[ok], tx[ok]] = acc[ok] / wsum[ok, None]; have[ty[ok], tx[ok]] = True
    # bord des zones vues (vue rasante, fond de la photo) : retire 3 texels de bord, sauf au bord de l'ile UV
    e = max(1, Nt // 680); ile = cv2.erode(tex_ok.astype(np.uint8), np.ones((2 * e + 1, 2 * e + 1), np.uint8)) > 0
    have &= (cv2.erode(have.astype(np.uint8), np.ones((2 * e + 1, 2 * e + 1), np.uint8)) > 0) | ~ile
    # trous : inpainting a basse resolution (fondu lisse depuis les texels vus), puis texels vus a pleine resolution
    nb = 256 if Nt > 256 else 128; e8 = lambda x: (np.clip(x, 0, 1) * 255).astype(np.uint8)
    m = have.astype(np.float32); a = cv2.resize(tex * m[..., None], (nb, nb), interpolation=cv2.INTER_AREA); b = cv2.resize(m, (nb, nb), interpolation=cv2.INTER_AREA)
    petit = a / np.maximum(b, 1e-6)[..., None]; trou = (b < .5).astype(np.uint8)
    petit = cv2.inpaint(e8(petit), trou, 9, cv2.INPAINT_TELEA).astype(np.float32) / 255 if trou.any() and (~trou.astype(bool)).any() else petit
    fond = cv2.GaussianBlur(cv2.resize(petit, (Nt, Nt), interpolation=cv2.INTER_CUBIC), (0, 0), Nt / 512)
    if tuile == 1001 and have.any():
        # loin des zones vues (crane, nuque) : teinte de peau unique (mediane des texels vus de la photo principale), raccord progressif
        t0 = np.zeros((Nt, Nt), bool); v0 = ws[0] > 0; t0[ty[v0], tx[v0]] = True; t0 &= have
        peau_c = np.median(tex[t0 if t0.sum() > 1000 else have], 0)
        d = cv2.distanceTransform((~have).astype(np.uint8), cv2.DIST_L2, 5)
        a_ = np.clip(d / (.04 * Nt), 0, 1)[..., None]; a_ = a_ * a_ * (3 - 2 * a_)
        fond = fond * (1 - a_) + peau_c * a_
        # raccord : bord des zones vues plus large et fondu vers le remplissage
        w_ = np.clip(cv2.distanceTransform(have.astype(np.uint8), cv2.DIST_L2, 5) / (.006 * Nt), 0, 1)
    else:
        w_ = cv2.GaussianBlur(have.astype(np.float32), (0, 0), max(1., Nt / 1024))           # raccord doux au bord des zones vues
        w_ = np.where(have, np.maximum(w_, .999), w_ * 0)
    out = tex * w_[..., None] + fond * (1 - w_[..., None])
    return out, round(100 * have.sum() / max(tex_ok.sum(), 1), 1)


pct = {}
for tuile, (nom, Nt) in CUIRE.items():
    out, pct[nom] = cuire(tuile, Nt)
    cv2.imwrite(str(O / f'gnm_texture_{nom}.png' if nom != 'peau' else O / 'gnm_texture.png'), cv2.cvtColor((np.clip(out, 0, 1) * 255).astype(np.uint8), cv2.COLOR_RGB2BGR))
    print(f'tuile {tuile} ({nom}) : {pct[nom]} % des texels vus', flush=True)

# 2. GLB : une primitive par tuile cuite + une pour la bouche (couleur unie). Sommets desoudes (UV par triangle)
V0 = Vs[0]
if CAMF:
    sys.path.insert(0, str(Path(__file__).parent)); from studio_serveur import repere
    o0, R0 = repere(np.load(CAMF)['Xc'].astype(np.float64)); P = (V0 - o0) @ R0
else: P = V0 * [1, -1, -1]
nrm = np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]); nrm /= np.linalg.norm(nrm, axis=1, keepdims=True) + 1e-12
peau_t = TU == 1001; ctr = P[F[peau_t]].mean((0, 1))
sens = np.sign(((P[F].mean(1) - ctr) * nrm).sum(1)); sens[sens == 0] = 1      # par triangle : normale vers l'exterieur de la tete
nrm = nrm * sens[:, None]
vn = np.zeros_like(P); np.add.at(vn, F.reshape(-1), np.repeat(nrm, 3, 0)); vn /= np.linalg.norm(vn, axis=1, keepdims=True) + 1e-12
blobs, bv, acc_, prims, mats, texs, imgs = [], [], [], [], [], [], []
def ajoute(b, cible=None):
    blobs.append(b); bv.append({'buffer': 0, 'byteLength': len(b), **({'target': cible} if cible else {})}); return len(bv) - 1
groupes = [(tuile, TU == tuile, nom) for tuile, (nom, _) in CUIRE.items()] + [(0, ~np.isin(TU, list(CUIRE)), 'bouche')]
for tuile, sel, nom in groupes:
    Fi = F[sel]; pos = P[Fi].reshape(-1, 3).astype(np.float32); nr = vn[Fi].reshape(-1, 3).astype(np.float32)
    uv = np.stack([UVl[sel][..., 0], 1 - UVl[sel][..., 1]], -1).reshape(-1, 2).astype(np.float32)
    idx = np.arange(len(pos), dtype=np.uint32).reshape(-1, 3)
    inv_ = sens[sel] < 0; idx[inv_] = idx[inv_][:, ::-1]                        # ordre direct (exterieur) pour glTF
    a0 = len(acc_)
    acc_ += [{'bufferView': ajoute(pos.tobytes(), 34962), 'componentType': 5126, 'count': len(pos), 'type': 'VEC3', 'min': pos.min(0).tolist(), 'max': pos.max(0).tolist()},
             {'bufferView': ajoute(nr.tobytes(), 34962), 'componentType': 5126, 'count': len(nr), 'type': 'VEC3'},
             {'bufferView': ajoute(uv.tobytes(), 34962), 'componentType': 5126, 'count': len(uv), 'type': 'VEC2'},
             {'bufferView': ajoute(idx.tobytes(), 34963), 'componentType': 5125, 'count': idx.size, 'type': 'SCALAR'}]
    if tuile:
        f_png = O / ('gnm_texture.png' if nom == 'peau' else f'gnm_texture_{nom}.png')
        imgs.append({'bufferView': ajoute(f_png.read_bytes()), 'mimeType': 'image/png'}); texs.append({'source': len(imgs) - 1, 'sampler': 0})
        mats.append({'name': nom, 'pbrMetallicRoughness': {'baseColorTexture': {'index': len(texs) - 1}, 'metallicFactor': 0, 'roughnessFactor': .6 if nom == 'peau' else .2}, 'doubleSided': True})
    else:
        mats.append({'name': nom, 'pbrMetallicRoughness': {'baseColorFactor': [.55, .25, .25, 1], 'metallicFactor': 0, 'roughnessFactor': .5}, 'doubleSided': True})
    prims.append({'attributes': {'POSITION': a0, 'NORMAL': a0 + 1, 'TEXCOORD_0': a0 + 2}, 'indices': a0 + 3, 'material': len(mats) - 1})
off = 0
for b, v in zip(blobs, bv): v['byteOffset'] = off; off += (len(b) + 3) // 4 * 4
bin_ = b''.join(b + b'\0' * ((4 - len(b) % 4) % 4) for b in blobs)
gl = {'asset': {'version': '2.0', 'generator': 'gnm_texture.py'}, 'scene': 0, 'scenes': [{'nodes': [0]}], 'nodes': [{'mesh': 0, 'name': 'GNM'}],
      'meshes': [{'primitives': prims}], 'materials': mats, 'textures': texs, 'samplers': [{'magFilter': 9729, 'minFilter': 9987}], 'images': imgs,
      'buffers': [{'byteLength': len(bin_)}], 'bufferViews': bv, 'accessors': acc_}
js = json.dumps(gl).encode(); js += b' ' * ((4 - len(js) % 4) % 4)
with open(O / 'gnm.glb', 'wb') as f:
    f.write(struct.pack('<III', 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(bin_))); f.write(struct.pack('<II', len(js), 0x4E4F534A)); f.write(js)
    f.write(struct.pack('<II', len(bin_), 0x004E4942)); f.write(bin_)
json.dump({'texels_vus_pct': pct, 'photos': photos, 'repere': 'tete (studio)' if CAMF else 'camera'}, open(O / 'gnm_texture.json', 'w'), indent=1)
print('OK texture', O / 'gnm_texture.png', 'vus', pct, '; glb', O / 'gnm.glb')
