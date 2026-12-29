"""Fix « zones vides remplies par un autre moteur » : la peau que les photos ne voient pas est prise sur une tete en splats faite par un autre moteur. worker, -I.
usage : remplir_texture.py <dossier tete> <moteur>   (avatar, facelift)
La tete en splats est creee d'abord si elle manque. Ecrit remplissage/<moteur>/tete.glb, albedo.png et remplissage.json ; rien d'autre ne change.
Ce que la photo voit reste au pixel pres, sauf un raccord de 5 mm au bord. Le reste est imagine par l'autre moteur : ce n'est pas une mesure."""
import sys, json, math, os, struct, subprocess, io
from pathlib import Path
T = Path(__file__).parent; sys.path.insert(0, str(T))
import numpy as np, cv2
from PIL import Image
MOTEURS = {'avatar': ('FlexAvatar', 'avatar_photo.ply'), 'facelift': ('FaceLift', 'tete_facelift.ply')}
VUES = [(0, 0), (-30, 0), (30, 0), (-60, 0), (60, 0), (-90, 0), (90, 0), (-130, 0), (130, 0), (180, 0), (0, 40), (0, -40), (90, 50), (-90, 50)]   # lacet, tangage
VU = 12                                                                  # somme RVB au-dessus de laquelle la photo a vu ce point


def lit_glb(b):
    n = struct.unpack('<I', b[12:16])[0]; j = json.loads(b[20:20 + n]); return j, b[28 + n:28 + n + struct.unpack('<I', b[20 + n:24 + n])[0]]


def ecrit_glb(j, vues):
    B = b''
    for v, d in zip(j['bufferViews'], vues): v['buffer'] = 0; v['byteOffset'] = len(B); v['byteLength'] = len(d); B += d + b'\0' * (-len(d) % 4)
    j['buffers'] = [{'byteLength': len(B)}]; s = json.dumps(j, separators=(',', ':')).encode(); s += b' ' * (-len(s) % 4)
    return struct.pack('<4sII', b'glTF', 2, 28 + len(s) + len(B)) + struct.pack('<I4s', len(s), b'JSON') + s + struct.pack('<I4s', len(B), b'BIN\0') + B


def change_couleur(b, f):
    """GLB dont la couleur de peau passe par f(image) ; le reste est recopie tel quel"""
    j, B = lit_glb(b); V = [B[v.get('byteOffset', 0):v.get('byteOffset', 0) + v['byteLength']] for v in j['bufferViews']]
    m = next(m for m in j['materials'] if 'baseColorTexture' in m.get('pbrMetallicRoughness', {})); i = j['images'][j['textures'][m['pbrMetallicRoughness']['baseColorTexture']['index']]['source']]
    im = np.asarray(Image.open(io.BytesIO(V[i['bufferView']])).convert('RGB'), np.float32); o = f(im); s = io.BytesIO(); Image.fromarray(o.round().clip(0, 255).astype(np.uint8)).save(s, 'PNG'); V[i['bufferView']] = s.getvalue(); i['mimeType'] = 'image/png'
    return ecrit_glb(j, V)


def flou(a, m, s):
    """moyenne locale de a la ou m > 0, prolongee ailleurs"""
    k = max(1, int(s / 4)); h, l = m.shape; r = lambda b: cv2.GaussianBlur(cv2.resize(b.astype(np.float32), (l // k, h // k), interpolation=cv2.INTER_AREA), (0, 0), s / k)
    w = r(m); return np.dstack([cv2.resize(r(a[..., c] * m) / np.maximum(w, 1e-5), (l, h), interpolation=cv2.INTER_LINEAR) for c in range(a.shape[2])]), cv2.resize(w, (l, h), interpolation=cv2.INTER_LINEAR)


def melange(im, vu, L, W, visage, traits, mm, plein):
    """im : texture (0-255) ; vu : pixels de la photo ; L : log lineaire de l'autre moteur ; W : sa confiance ; traits : yeux, sourcils, nez, levres.
    L'autre moteur ne donne que les traits et le detail du visage : sa lumiere est retiree, et le crane, le cou et les cheveux recoivent la teinte de la peau"""
    old = np.log((im / 255.) ** 2.2 + .004); dans = lambda m, k: cv2.erode(m.astype(np.uint8), np.ones((3, 3)), iterations=max(1, int(k * mm))) > 0; sur = dans(vu, 2); com = sur & (W > .5) & visage; Y = lambda a: a.mean(-1)
    if com.sum() < 500: raise SystemExit("l'autre moteur ne recouvre pas assez la photo pour accorder les couleurs")
    peau = np.median(old[com], 0); clair = np.abs(Y(old) - Y(peau)) < .8; T = np.broadcast_to(peau, L.shape).copy()      # teinte visee : la peau vue, prolongee puis la mediane au loin
    for s, f in ((40, .6), (14, .9)): g, w = flou(old, (sur & visage & clair & ~traits).astype(np.float32), s * mm); t = np.clip(w / .25, 0, 1)[..., None] * f; T = T * (1 - t) + np.clip(g, peau - .5, peau + .5) * t
    ref = np.median(Y(L)[com]); gros = cv2.GaussianBlur(np.clip(Y(L), ref - 2, ref + .3).astype(np.float32), (0, 0), 5 * mm) < ref - .75; poil = (~traits & (Y(L) < ref - .9)) | (traits & gros); bon = visage & (W > .15) & ~(cv2.dilate(poil.astype(np.uint8), np.ones((3, 3)), iterations=max(1, int(1.5 * mm))) > 0)
    bon = cv2.morphologyEx(bon.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3)), iterations=max(1, int(2 * mm))) > 0
    lum, w = flou(L, (bon & ~traits).astype(np.float32), 16 * mm); large, _ = flou(L, (bon & ~traits).astype(np.float32), 45 * mm); t = np.clip(w / .15, 0, 1)[..., None]; lum = lum * t + large * (1 - t)      # sa lumiere
    lum = np.where(np.isfinite(lum), lum, np.median(L[com], 0)); N = T + np.clip(L - lum, -2.5, .35)
    b = np.clip(cv2.distanceTransform(bon.astype(np.uint8), cv2.DIST_L2, 5) / (6 * mm), 0, 1); b = (b * b * (3 - 2 * b))[..., None]; N = N * b + T * (1 - b)
    a = np.clip(cv2.distanceTransform(vu.astype(np.uint8), cv2.DIST_L2, 5) / (5 * mm), 0, 1); a = (a * a * (3 - 2 * a))[..., None]      # raccord fondu sur 5 mm, du cote photo
    r = np.clip(np.exp(old * a + N * (1 - a)) - .004, 0, 1) ** (1 / 2.2) * 255; return np.where((a >= 1) | ~plein[..., None], im, r), bon


def points(S):
    """triangle et barycentre de chaque texel, tete entiere sans les globes des yeux"""
    import chemins; from flame_outils import idx
    A = np.load(chemins.CH['FLAME_ASSETS']); f = A['faces'].astype(int); uv = A['uvs'][A['uv_faces']].astype(np.float64); fid = np.full((S, S), -1); bar = np.zeros((S, S, 3), np.float32); oeil = np.zeros(5023, bool)
    for s in ('left', 'right'): oeil[idx(f'{s}_eyeball')] = True
    for i in np.where(~oeil[f].any(1))[0]:
        p = np.stack([uv[i, :, 0] * S - .5, (1 - uv[i, :, 1]) * S - .5], 1); lo, hi = np.maximum(np.floor(p.min(0)).astype(int), 0), np.minimum(np.ceil(p.max(0)).astype(int) + 1, S); e1, e2 = p[1] - p[0], p[2] - p[0]; d = e1[0] * e2[1] - e1[1] * e2[0]
        if abs(d) < 1e-9: continue
        x, y = np.meshgrid(np.arange(lo[0], hi[0]) - p[0, 0], np.arange(lo[1], hi[1]) - p[0, 1]); u, w = (x * e2[1] - y * e2[0]) / d, (e1[0] * y - e1[1] * x) / d; m = (u >= -.02) & (w >= -.02) & (u + w <= 1.02)
        fid[lo[1]:hi[1], lo[0]:hi[0]][m] = i; bar[lo[1]:hi[1], lo[0]:hi[0]][m] = np.stack([1 - u - w, u, w], -1)[m]
    return f, fid, bar


def couleurs(ply, X, S):
    """couleur de l'autre moteur sur chaque texel : la tete en splats vue tout autour, gardee la ou elle touche notre surface"""
    import gsplat_env, gsplat, torch, torch.nn.functional as F
    from plyfile import PlyData
    from flame_outils import idx
    f, fid, bar = points(1024); ok = fid >= 0; fn = np.cross(X[f[:, 1]] - X[f[:, 0]], X[f[:, 2]] - X[f[:, 0]]); N = np.zeros_like(X); [np.add.at(N, f[:, k], fn) for k in range(3)]; N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-12
    if N[idx('nose')].mean(0)[2] > 0: N = -N
    def carte(V):
        a = np.where(ok[..., None], (bar[..., None] * V[f[np.maximum(fid, 0)]]).sum(2), 0).astype(np.float32); i = cv2.distanceTransformWithLabels((~ok).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)[1]; t = np.zeros((i.max() + 1, V.shape[1]), np.float32); t[i[ok]] = a[ok]; return cv2.resize(t[i].reshape(*i.shape, -1), (S, S), interpolation=cv2.INTER_LINEAR)
    P, Nq = (torch.from_numpy(carte(V)).cuda() for V in (X, N)); plein = cv2.resize(ok.astype(np.uint8), (S, S), interpolation=cv2.INTER_NEAREST) > 0; marque = lambda *n: carte(np.isin(np.arange(5023), np.concatenate([idx(k) for k in n])).astype(np.float64)[:, None]).reshape(S, S) > .5; visage = marque('face'); traits = marque('eye_region', 'lips', 'nose')
    e = PlyData.read(str(ply))['vertex'].data; g = lambda *n: torch.from_numpy(np.stack([e[k] for k in n], 1).astype(np.float32)).cuda()
    G = (g('x', 'y', 'z'), g('rot_0', 'rot_1', 'rot_2', 'rot_3'), g('scale_0', 'scale_1', 'scale_2').exp(), g('opacity').sigmoid()[:, 0], (g('f_dc_0', 'f_dc_1', 'f_dc_2') * .28209479177387814 + .5).clamp(0, 1))
    ctr = (X.min(0) + X.max(0)) / 2; n = 1536; som = torch.zeros(S, S, 3).cuda(); pds = torch.zeros(S, S).cuda(); mx = torch.zeros(S, S).cuda()
    for y, h in VUES:
        q, r = math.radians(y), math.radians(h); av = np.array([math.sin(q) * math.cos(r), -math.sin(r), -math.cos(q) * math.cos(r)]); c = ctr + 1.4 * av; z = -av; x = np.cross([0, 1., 0], z); x /= np.linalg.norm(x); R = np.stack([x, np.cross(z, x), z]); V = np.eye(4); V[:3, :3] = R; V[:3, 3] = -R @ c; fo = n * 1.4 / .42; K = np.array([[fo, 0, n / 2], [0, fo, n / 2], [0, 0, 1]]); V, K = (torch.from_numpy(a.astype(np.float32)).cuda() for a in (V, K))
        i, al, _ = gsplat.rasterization(*G, V[None], K[None], n, n, near_plane=.01, packed=False, render_mode='RGB+ED', rasterize_mode='antialiased'); i, al = i[0], al[0]; Q = P @ V[:3, :3].T + V[:3, 3]; w = torch.stack([(fo * Q[..., 0] / Q[..., 2] + n / 2) / n * 2 - 1, (fo * Q[..., 1] / Q[..., 2] + n / 2) / n * 2 - 1], -1)[None]
        t = lambda b: F.grid_sample(b.permute(2, 0, 1)[None], w, mode='bilinear', align_corners=False)[0].permute(1, 2, 0); d = F.normalize(torch.from_numpy(c.astype(np.float32)).cuda() - P, dim=-1); inc = (F.normalize(Nq, dim=-1) * d).sum(-1)
        p = ((inc - .15) / .5).clamp(0, 1) * (t(al)[..., 0] > .9) * ((.016 - (Q[..., 2] - t(i[..., 3:])[..., 0]).abs()) / .006).clamp(0, 1); l = torch.log((t(i[..., :3]) / t(al).clamp(min=.5)).clamp(0, 1) ** 2.2 + .004); mx = torch.maximum(mx, p); som += l * (p ** 4)[..., None]; pds += p ** 4
    return (som / pds.clamp(min=1e-8)[..., None]).cpu().numpy(), (mx * torch.from_numpy(plein).cuda()).cpu().numpy(), visage, traits, plein


def cree(R, m):
    """tete en splats de l'autre moteur ; gardee si elle existe deja"""
    f = R / 'splats' / MOTEURS[m][1]
    if f.is_file(): print(f'{MOTEURS[m][0]} deja cree, repris', flush=True); return f, False
    import moteurs; (R / 'splats').mkdir(exist_ok=True); print(f'{MOTEURS[m][0]} absent, creation', flush=True)
    c = [T / 'moteurs.py', R, m, '{}'] if moteurs.MOTEURS[m]['externe'] else [T / 'splats_choix.py', R, m]
    r = subprocess.run([sys.executable, '-I', '-W', 'ignore', '-X', 'utf8', *map(str, c)], capture_output=True, text=True, encoding='utf-8', errors='replace')
    if r.returncode or not f.is_file(): sys.exit(f'{MOTEURS[m][0]} en echec : ' + (r.stdout + r.stderr).strip()[-600:])
    return f, True


if __name__ == '__main__':
    R = Path(sys.argv[1]).resolve(); m = sys.argv[2]
    if m not in MOTEURS: sys.exit('moteur inconnu')
    glb = R / 'studio' / f'{R.name}.glb'; alb = R / 'textures/albedo.png'; O = R / 'remplissage' / m
    if not glb.is_file() or not alb.is_file(): sys.exit('il faut une tete avec maillage et texture')
    b = glb.read_bytes(); ply, neuf = cree(R, m)                          # lu avant : creer des splats peut faire refaire le GLB du studio
    raw = next(R.glob('travail/9F-bake-uv-*')); pr = json.loads((raw / 'forme.json').read_text(encoding='utf-8'))['principale']; X = np.load(raw / pr / 'cam_tete.npz')['Xc'].astype(np.float64); info = {}
    def remplit(im):
        S = im.shape[0]; vu = cv2.resize(np.asarray(Image.open(alb).convert('RGB')), (S, S), interpolation=cv2.INTER_AREA).sum(2, dtype=np.int32) > VU; L, W, visage, traits, plein = couleurs(ply, X, S)
        r, bon = melange(im, vu & plein, L, W, visage, traits, S / 1024 * 2.2, plein); vide = plein & ~vu; info.update(vu=float(vu[plein].mean()), rempli=float((bon & vide).sum() / max(vide.sum(), 1)), visage_rempli=float((bon & vide & visage).sum() / max((vide & visage).sum(), 1))); O.mkdir(parents=True, exist_ok=True); Image.fromarray(r.round().clip(0, 255).astype(np.uint8)).save(O / 'albedo.png'); return r
    n = change_couleur(b, remplit); tmp = O / 'tete.partiel'; tmp.write_bytes(n); os.replace(tmp, O / 'tete.glb')
    (O / 'remplissage.json').write_text(json.dumps({'moteur': m, 'nom': MOTEURS[m][0], 'cree': neuf, 'metric_validated': False, **info}), encoding='utf-8')
    print(f"OK {MOTEURS[m][0]} : la photo voit {100 * info['vu']:.0f} % de la peau ; {100 * info['rempli']:.0f} % du reste rempli ({100 * info['visage_rempli']:.0f} % sur le visage), le reste est fondu")
