"""Rendu des tetes FLAME avec albedo/normal/specular/roughness, camera fixe, lumiere qui tourne. Numpy seul, local.
usage : render_heads.py still <sortie.jpg> | render_heads.py video <sortie.mp4|.gif>"""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__)) + '/../tete'); import chemins as _ch; RAC = _ch.RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, io, zipfile, pickle, numpy as np, cv2
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
mode, out = sys.argv[1], sys.argv[2]
sys.path.insert(0, (_ch.CODE + '/scripts')); import cheveux_3d, corps_3d
import os
ALB = os.environ.get('ALB', 'albedo_details.png'); COV = os.environ.get('COV', 'source_vue.png')
class Safe(pickle.Unpickler):
    def find_class(self, mod, name):
        if mod.split('.')[0] == 'numpy' or (mod, name) == ('_codecs', 'encode'): return super().find_class(mod, name)
        raise pickle.UnpicklingError(f'refuse : {mod}.{name}')
z = zipfile.ZipFile((RAC + '/FLAME/zips/FLAME_masks.zip')); MK = Safe(io.BytesIO(z.read([n for n in z.namelist() if n.endswith('.pkl')][0])), encoding='latin1').load()
A = np.load((RAC + '/Face3D/RealDenseFace/weights/flame/flame_assets.npz')); f = A['faces'].astype(int); cuv = A['uvs'][A['uv_faces']].astype(np.float64)
unit = lambda x: x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-12)
eyev = np.zeros(5023, bool)
for n in ('left_eyeball', 'right_eyeball'): eyev[np.asarray(MK[n]).astype(int)] = True
R = int(os.environ.get('TETE_TAILLE', '540')); SS = 2; N = R * SS
people = []                                                              # TETE_PEOPLE : [[titre, dossier, camera], ...]
if os.environ.get('TETE_PEOPLE'): people = [tuple(x) for x in __import__('json').loads(os.environ['TETE_PEOPLE'])]
_HC = {}; _BD = {}; _GAIN = {}
def prep(who, cam, NORMAL=os.environ.get('TETE_NORMAL', 'normal_pores.png'), zoom=None):
    X = np.load(cam if cam.endswith('.npz') else f'{RAC}/Face3D/tmp/{cam}.npz')['Xc'].astype(np.float64)
    c = lambda k: X[np.asarray(MK[k]).astype(int)].mean(0)
    le, re_, li = c('left_eyeball'), c('right_eyeball'), c('lips')
    ex = unit(le - re_); up = (le + re_) / 2 - li; up = unit(up - ex * (up @ ex)); ez = np.cross(ex, up)
    if (c('nose') - (le + re_) / 2) @ ez < 0: ex, ez = -ex, -ez
    V = (X - ((le + re_) / 2 + li) / 2) @ np.stack([ex, up, ez], 1)
    y_ = np.radians(float(os.environ.get('YAW', '0'))); Ry = np.array([[np.cos(y_), 0, -np.sin(y_)], [0, 1, 0], [np.sin(y_), 0, np.cos(y_)]]); V = V @ Ry
    HC = None; cz = os.environ.get('TETE_OUT', (RAC + '/TESTS/Outputs/')) + f'9F-maps-20261216/{who}/cheveux.npz'
    if os.environ.get('CHEVEUX') == '1' and os.path.exists(cz):
        if who not in _HC: _HC[who] = cheveux_3d.construire(cz, cam if cam.endswith('.npz') else f'{RAC}/Face3D/tmp/{cam}.npz', f, MK['scalp'])
        HC = _HC[who]
    if HC: VH = (HC['P'] - ((le + re_) / 2 + li) / 2) @ np.stack([ex, up, ez], 1) @ Ry
    BD = None; bz = os.environ.get('TETE_OUT', (RAC + '/TESTS/Outputs/')) + f'9F-maps-20261216/{who}/corps.npz'
    if os.environ.get('CORPS') == '1' and os.path.exists(bz):
        if who not in _BD: _BD[who] = corps_3d.construire(bz, cam if cam.endswith('.npz') else f'{RAC}/Face3D/tmp/{cam}.npz', f)
        BD = _BD[who]; VB_ = (BD['V'] - ((le + re_) / 2 + li) / 2) @ np.stack([ex, up, ez], 1) @ Ry
    t = V[f]; fn = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    if (unit(fn) * unit(t.mean(1) - V.mean(0))).sum(1).mean() < 0: fn = -fn
    VN = np.zeros_like(V); VT = np.zeros_like(V); VB = np.zeros_like(V)
    e1, e2 = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]; d1, d2 = cuv[:, 1] - cuv[:, 0], cuv[:, 2] - cuv[:, 0]; det = d1[:, 0]*d2[:, 1] - d1[:, 1]*d2[:, 0]
    Tf = unit((e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) / det[:, None]); Bf = unit((e2 * d1[:, :1] - e1 * d2[:, :1]) / det[:, None])
    for k in range(3): np.add.at(VN, f[:, k], fn); np.add.at(VT, f[:, k], Tf); np.add.at(VB, f[:, k], Bf)
    VN = unit(VN); sc = N * (.60 if HC else .80) / np.ptp(V[:, 1]); ymid = (V[:, 1].max() + V[:, 1].min())/2
    if BD:
        yb = VB_[np.unique(BD['f']), 1].min(); yt = V[:, 1].max() + .04; sc = N * .94 / (yt - yb); ymid = (yt + yb) / 2
    Dm = float(os.environ.get('TETE_DIST', '0')) or 1e6; zr = V[:, 2].max() - .04
    proj = lambda Q: np.stack([N/2 + Q[:, 0]*sc*Dm/(Dm + zr - Q[:, 2]), N/2 - (Q[:, 1] - ymid)*sc*Dm/(Dm + zr - Q[:, 2])], 1); P = proj(V)
    if zoom: zc = np.array([N/2 + zoom[0]*sc*np.ptp(V[:, 1]), N/2 - zoom[1]*sc*np.ptp(V[:, 1])]); P = (P - zc) * zoom[2] + N/2
    zb = np.full((N, N), -1e9); fid = np.full((N, N), -1); bar = np.zeros((N, N, 3))
    for i, tri in enumerate(f):
        p = P[tri]; x0, y0 = np.maximum(np.floor(p.min(0)).astype(int), 0); x1, y1 = np.minimum(np.ceil(p.max(0)).astype(int) + 1, N)
        a, b_, c_ = p[0], p[1] - p[0], p[2] - p[0]; dt = b_[0]*c_[1] - b_[1]*c_[0]
        if abs(dt) < 1e-9 or x1 <= x0 or y1 <= y0: continue
        gx, gy = np.meshgrid(np.arange(x0, x1) + .5 - a[0], np.arange(y0, y1) + .5 - a[1]); u = (gx*c_[1] - gy*c_[0]) / dt; v = (b_[0]*gy - b_[1]*gx) / dt
        zz = V[tri[0], 2]*(1-u-v) + V[tri[1], 2]*u + V[tri[2], 2]*v; m = (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6) & (zz > zb[y0:y1, x0:x1])
        zb[y0:y1, x0:x1][m] = zz[m]; fid[y0:y1, x0:x1][m] = i; bar[y0:y1, x0:x1][m] = np.stack([1-u-v, u, v], -1)[m]
    hit = fid >= 0; fi = fid[hit]; b = bar[hit][..., None]
    Ns = unit((b * VN[f[fi]]).sum(1)); T = (b * VT[f[fi]]).sum(1); T = unit(T - Ns * (T*Ns).sum(1, keepdims=True)); B = np.cross(Ns, T); B *= np.sign((B * (b * VB[f[fi]]).sum(1)).sum(1, keepdims=True))
    UV = (b * cuv[fi]).sum(1); eye = (b[..., 0] * eyev[f[fi]]).sum(1) > .5
    d = __import__('os').environ.get('TETE_OUT', (RAC + '/TESTS/Outputs/')) + f'9F-maps-20261216/{who}/'; S = 1024
    obs = np.array(Image.open(d + COV)) > 0; ok = ndi.binary_erosion(obs, iterations=4)
    alb = np.array(Image.open(d + ALB).convert('RGB')).astype(np.float64) / 255
    idx = ndi.distance_transform_edt(~ok, return_distances=False, return_indices=True); fl = alb[idx[0], idx[1]]
    fl = np.stack([ndi.gaussian_filter(fl[..., k], 14) for k in range(3)], -1)
    w = np.clip(ndi.distance_transform_edt(ok) / 14., 0, 1)[..., None]; alb = alb * w + fl * (1 - w)
    nm = np.array(Image.open(d + NORMAL).convert('RGB')).astype(np.float64) / 255 * 2 - 1; Sn = nm.shape[0]
    if NORMAL == 'normal.png': nm = nm * w + np.array([0, 0, 1.]) * (1 - w)
    spv = np.array(Image.open(d + os.environ.get('TETE_SPEC', 'specular_zones.png'))).astype(np.float64) / 255; ro = np.array(Image.open(d + 'roughness.png')).astype(np.float64) / 255
    xy = [(1 - UV[:, 1]) * S - .5, UV[:, 0] * S - .5]
    s = lambda img: ndi.map_coordinates(img, xy, order=1, mode='nearest')
    a_ = np.stack([s(alb[..., k]) for k in range(3)], 1) ** 2.2; xyn = [(1 - UV[:, 1]) * Sn - .5, UV[:, 0] * Sn - .5]; n_ = unit(np.stack([ndi.map_coordinates(nm[..., k], xyn, order=1, mode='nearest') for k in range(3)], 1))
    nw = unit(T * n_[:, :1] + B * n_[:, 1:2] + Ns * n_[:, 2:]); sp_, ro_ = s(spv), s(ro)
    # yeux : sclere claire + iris sombre neutre (aucune carte pour les yeux)
    Pw = (b * V[f[fi]]).sum(1); ir = (np.array(Image.open(d + 'iris.png').convert('RGB')).astype(np.float64) / 255) ** 2.2; Ti = ir.shape[0]
    for k in ('left_eyeball', 'right_eyeball'):
        vi = np.asarray(MK[k]).astype(int); ctr = V[vi].mean(0); rad = np.ptp(V[vi][:, 0]) / 2
        g_ = unit(V[{'left_eyeball': 4051, 'right_eyeball': 4597}[k]] - ctr) @ Ry.T          # iris autour du pole du globe (sens du regard), pas droit devant
        ctr = ctr + (np.array([g_[0], g_[1], 0.]) @ Ry) * rad; r_ = np.linalg.norm(Pw[:, :2] - ctr[:2], axis=1) / rad; m = eye & (r_ < 1.3)
        q = (Pw[m, :2] - ctr[:2]) / (.5 * rad) * .86 * (Ti / 2.1); ic = np.stack([ndi.map_coordinates(ir[..., j], [Ti/2 - q[:, 1], Ti/2 + q[:, 0]], order=1, mode='nearest') for j in range(3)], 1) * 1.25
        t_ = np.clip((.52 - r_[m]) / .06, 0, 1)[:, None]; limb = 1 - .55 * np.exp(-((r_[m] - .47) / .045) ** 2)[:, None]
        a_[m] = (ic * t_ + np.array([.55, .52, .50]) * (1 - t_)) * limb
    dy = os.environ.get('TETE_YEUX', d); coat = None
    if os.path.exists(dy + 'oeil_left.png') and os.path.exists(dy + 'oeil_right.png'):      # yeux GNM (texture des photos) a la place de l'iris dessine
        __import__('sys').path.insert(0, (_ch.CODE + '/tete')); import gnm_yeux; yx = gnm_yeux.charger(dy); cs = {s_: V[np.asarray(MK[s_ + '_eyeball']).astype(int)].mean(0) for s_ in yx}
        for s_, o_ in cs.items():
            m = eye & (np.linalg.norm(Pw - o_, axis=1) < .02); u_, v_, _z = gnm_yeux.uv_oeil(Pw[m], o_, V[gnm_yeux.POLES[s_]], np.array([0., 1., 0.])); a_[m] = gnm_yeux.lire(yx[s_], u_, v_)
            if os.environ.get('TETE_CORNEE') == '1':                          # cornee : couche transparente bombee (rayon 7,8 mm sur l'iris, globe ailleurs)
                coat = np.zeros((len(Pw), 4)) if coat is None else coat; g_ = unit(V[gnm_yeux.POLES[s_]] - o_); g_ = unit(g_ * np.array([1., 0., 1.])); r_, h_ = gnm_yeux.base(g_, np.array([0., 1., 0.])); rr_ = np.hypot(u_, v_)
                t_ = np.clip((.50 - rr_) / .16, 0, 1); t_ = (t_ * t_ * (3 - 2 * t_))[:, None]; l_ = (u_[:, None] * r_ + v_[:, None] * h_) * gnm_yeux.RG * (1 + t_ * (.0145 / .0078 - 1)) / .0145
                coat[m, :3] = l_ + g_ * np.sqrt(np.maximum(1 - (l_ ** 2).sum(1, keepdims=True), .04)); coat[m, 3] = 1
    nw[eye] = Ns[eye]; sp_[eye] = .9 if os.environ.get('TETE_CORNEE') != '1' else .25; ro_[eye] = .15
    hair = None; body = None; cils_ = None; cp = os.environ.get('TETE_CILS', '')
    for cp in [c_ for c_ in cp.split(';') if c_ and os.path.exists(c_)]:     # sourcils, cils : bandes texturees ; les cils font une ombre sur l'oeil
        sys.path.insert(0, (_ch.CODE + '/tete')); import cils; LC = cils.charger(cp); VC = LC['P'] @ Ry; cils_ = (cils_ or []) + [{'coul': LC['couleur'], **cils.rasteriser(LC, VC, proj(VC), zb, N, Ry, sc / 1000), 'peau': 'rgb' in LC, 'humide': float(LC.get('humide', 0))}]; Pt = Pw @ Ry.T
        for s_ in ('left', 'right'):
            if s_ + '_haut' in LC: h_ = LC[s_ + '_haut']; m = eye & (np.sign(Pt[:, 0]) == np.sign(h_[:, 0].mean())); a_[m] *= (1 - .62 * np.exp(-np.maximum(np.interp(Pt[m, 0], h_[:, 0], h_[:, 1]) - Pt[m, 1], 0) / .0019))[:, None]
    if BD: body = corps_3d.rasteriser(BD, VB_, proj(VB_), zb, N); zb = np.maximum(zb, body['z'])
    if HC:
        hw = (b[..., 0] * HC['scalp'][f[fi]]).sum(1)[:, None]; a_ = a_ * (1 - hw) + HC['med'] * .42 * hw; sp_ = sp_ * (1 - .85 * hw[:, 0]); ro_ = ro_ * (1 - hw[:, 0]) + .8 * hw[:, 0]
        hair = cheveux_3d.rasteriser(HC, VH, proj(VH), zb, N)
    if BD and BD['peau'] is not None:   # accorde la peau de la tete a celle de la photo du corps
        L0 = unit(np.array([np.sin(.25), .35, np.cos(.25) * .75 + .35])); lit = 2.1 * np.clip((nw @ L0 + .25) / 1.25, 0, 1)[:, None] + .22 + .16 * np.clip(nw[:, 1:2], -1, 1)
        if who not in _GAIN:
            fv = np.zeros(5023, bool); fv[np.asarray(MK['face']).astype(int)] = True; m_ = (b[..., 0] * fv[f[fi]]).sum(1) > .9; m_ &= ~eye
            _GAIN[who] = np.clip(BD['peau'] / np.median((a_ * lit)[m_], 0), .25, 1.6)
        a_[~eye] = a_[~eye] * _GAIN[who]; sp_[~eye] *= .5
    return dict(hit=hit, a=a_, n=nw, sp=sp_, ro=np.clip(ro_, .12, 1), hair=hair, body=body, coat=coat, cils=cils_)
def shade(g, ang):
    L = unit(np.array([np.sin(ang), .35, np.cos(ang) * .75 + .35])); Vd = np.array([0, 0, 1.]); H = unit(L + Vd)
    n = g['n']; nl = np.clip(n @ L, 0, 1); nv = np.clip(n[:, 2], 1e-3, 1); nh = np.clip(n @ H, 0, 1); vh = max(Vd @ H, 0)
    al = g['ro'] ** 2; D = al**2 / (np.pi * (nh**2 * (al**2 - 1) + 1) ** 2); k = al / 2; G = nl / (nl*(1-k) + k) * nv / (nv*(1-k) + k)
    F0 = .056 * g['sp']; F = F0 + (1 - F0) * (1 - vh) ** 5; spec = D * G * F / np.maximum(4 * nv, 1e-3)
    wrap = np.clip((n @ L + .25) / 1.25, 0, 1)
    c = g['a'] * (2.1 * wrap[:, None] + (.22 + .16 * np.clip(n[:, 1:2], -1, 1))) + 2.6 * np.pi * spec[:, None] * .55
    if g.get('coat') is not None:                                          # reflet de la source (fenetre carree) et du ciel sur la cornee : suit la lumiere
        e_ = g['coat'][:, 3] > 0; nc = unit(g['coat'][e_, :3]); rf = 2 * nc[:, 2:3] * nc - Vd; tx = unit(np.cross([0., 1., 0.], L)); ty = np.cross(L, tx); dz = np.maximum(rf @ L, 1e-3)
        bx = lambda q, w: np.clip((w - np.abs(q)) / .05 + .5, 0, 1); fen = bx(rf @ tx / dz, .17) * bx(rf @ ty / dz, .22) * (rf @ L > 0); Fc = .04 + .96 * (1 - np.clip(nc[:, 2], 0, 1)) ** 5
        c[e_] += (Fc * (20 * fen + .9 * np.clip(rf[:, 1] * .5 + .5, 0, 1) ** 2))[:, None]
    UNLIT = __import__('os').environ.get('TETE_UNLIT') == '1'   # sans eclairage : la couleur de la texture telle quelle
    if UNLIT: c = g['a']
    img = np.full((N, N, 3), .012); img[g['hit']] = c
    b_ = g['body']
    if b_ is not None: img[b_['m']] = b_['c'] * (1. if UNLIT else (.75 + .5 * np.clip(b_['n'] @ L, 0, 1))[:, None])
    for q_ in sorted(g.get('cils') or [], key=lambda q: (not q['peau'], -q['humide'])):       # le filet humide d'abord, les poils par-dessus
        if q_['humide']:
            if UNLIT: continue
            n_ = q_['n']; rf = 2 * n_[:, 2:3] * n_ - Vd; F_ = .05 + .95 * (1 - np.clip(n_[:, 2], 0, 1)) ** 5; sc_ = np.clip(rf @ L, 0, 1); re_ = F_ * (26 * np.clip((sc_ - .80) / .12, 0, 1) + 2.2 * np.clip(rf[:, 1] * .5 + .5, 0, 1) ** 1.5) * q_['humide']
            a_ = q_['a']; img[q_['m']] = img[q_['m']] * (1 - .22 * a_) + a_ * np.minimum(re_, 1.6)[:, None]; continue
        if q_['peau'] and not UNLIT:                                        # muqueuse : diffus doux (peau fine) et reflet mouille
            n_ = q_['n']; rf = 2 * n_[:, 2:3] * n_ - Vd; F_ = .028 + .97 * (1 - np.clip(n_[:, 2], 0, 1)) ** 5; e_ = 20 + 400 * np.clip(q_['g'] - .6, 0, 1); cc = q_['coul'] * (.45 + 1.7 * np.clip((n_ @ L + .4) / 1.4, 0, 1))[:, None] + (F_ * (14 * np.clip(rf @ L, 0, 1) ** e_ + .8 * np.clip(rf[:, 1] * .5 + .5, 0, 1)))[:, None]; img[q_['m']] = img[q_['m']] * (1 - q_['a']) + cc * q_['a']; continue
        nc_ = q_['n']; sp = np.clip(nc_ @ H, 0, 1) ** (8 + 60 * q_['g']) * q_['g'] * .10; cc = q_['coul'] * (1. if UNLIT else (.5 + 1.8 * np.clip((nc_ @ L + .3) / 1.3, 0, 1))[:, None]) + (0 if UNLIT else sp[:, None]); img[q_['m']] = img[q_['m']] * (1 - q_['a']) + cc * q_['a']
    h_ = g['hair']
    if h_ is not None: hc = h_['c'] * (1. if UNLIT else (.7 + .65 * np.clip(h_['n'] @ L, 0, 1))[:, None]); img[h_['m']] = img[h_['m']] * (1 - h_['a']) + hc * h_['a']
    img = cv2.resize(img.astype(np.float32), (R, R), interpolation=cv2.INTER_AREA); img = img if UNLIT else img / (1 + .18 * img)
    return (np.clip(img, 0, 1) ** (1 / 2.2) * 255).astype(np.uint8)
if mode.startswith('close'):
    Z = (-.17, -.02, 3.4); who_ = people[0]; G_ = [prep(who_[1], who_[2], 'normal.png', Z), prep(who_[1], who_[2], 'normal_pores.png', Z)]
    people = [('sans pores', '', ''), ('avec pores et rides', '', '')]
elif mode != 'tourne': G_ = [prep(w, c) for _, w, c in people]
else: G_ = [None] * len(people)
def frame(ang):
    im = Image.fromarray(np.concatenate([shade(g, ang) for g in G_], 1)); dr = ImageDraw.Draw(im)
    for i, (t, _, _) in enumerate(people): dr.text((i*R + 12, 10), t, fill=(210, 210, 210))
    return im
if mode in ('still', 'close') and out.endswith('.jpg'):
    a = [frame(x) for x in (-1.25, 0., 1.25)]; im = Image.new('RGB', (len(G_)*R, 3*R))
    for i, x in enumerate(a): im.paste(x, (0, i*R))
    im.save(out, quality=90)
else:
    n = 120
    if mode == 'tourne':
        n = 72
        def _tour():
            global G_
            for i in range(n):
                os.environ['YAW'] = str(38 * np.sin(2*np.pi*i/n)); G_ = [prep(w, c) for _, w, c in people]; yield frame(.25)
        fr = _tour()
    else: fr = (frame(1.35 * np.sin(2*np.pi*i/n)) for i in range(n))
    if out.endswith('.mp4'):
        import imageio_ffmpeg
        wri = imageio_ffmpeg.write_frames(out, (len(G_)*R, R), fps=24, codec='libx264', pix_fmt_out='yuv420p', macro_block_size=2, output_params=['-crf', '22', '-movflags', '+faststart']); wri.send(None)
        for x in fr: wri.send(np.asarray(x).tobytes())
        wri.close()
    else:
        L_ = [x.resize((R*3*2//3, R*2//3)) for j, x in enumerate(fr) if j % 2 == 0]; L_[0].save(out, save_all=True, append_images=L_[1:], duration=83, loop=0)
print('OK', out)
