"""Exporte une tete dans plusieurs formats, avec une transformation choisie (echelle xyz, rotation, translation). worker, -I.
usage : export_tete.py <dossier tete> <nom> <cam_tete_repos.npz> <reglages json>
reglages : {"formats": ["obj", "ply", "glb", "usda", "splats_ply", "splat"], "echelle": [1,1,1], "rotation_deg": [0,0,0] (X puis Y puis Z),
            "translation_m": [0,0,0], "unite": "m"|"cm", "textures": "textures" (dossier des textures a utiliser)}
Repere : celui de la visionneuse et des rendus (origine entre les yeux et la bouche, x a droite, y en haut, z vers l'avant, metres),
c'est aussi le repere glTF. Les splats (dossier splats/, repere camera de la photo principale) sont ramenes dans ce repere,
leurs covariances transformees exactement (echelle non uniforme comprise). Ecrit <dossier>/export/."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC, moteur; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, io, json, struct, math, zipfile, pickle, shutil, numpy as np
from pathlib import Path
from PIL import Image
sys.path.insert(0, str(Path(__file__).parent))
R, who, cam, RG = Path(sys.argv[1]), sys.argv[2], sys.argv[3], {'formats': ['obj', 'glb', 'splats_ply'], **json.loads(sys.argv[4])}
O = R / RG.get('dossier', 'export'); O.mkdir(exist_ok=True); TX = R / RG.get('textures', 'textures')
class Safe(pickle.Unpickler):
    def find_class(self, mod, name):
        if mod.split('.')[0] == 'numpy' or (mod, name) == ('_codecs', 'encode'): return super().find_class(mod, name)
        raise pickle.UnpicklingError(f'refuse : {mod}.{name}')
z = zipfile.ZipFile((RAC + '/FLAME/zips/FLAME_masks.zip')); MK = Safe(io.BytesIO(z.read([n for n in z.namelist() if n.endswith('.pkl')][0])), encoding='latin1').load()
A = np.load((RAC + '/Face3D/RealDenseFace/weights/flame/flame_assets.npz')); f = A['faces'].astype(int); uvf = A['uv_faces'].astype(int); uvs = A['uvs'].astype(np.float64)
unit = lambda x: x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-12)
X = np.load(cam)['Xc'].astype(np.float64); c = lambda k: X[np.asarray(MK[k]).astype(int)].mean(0)
le, re_, li = c('left_eyeball'), c('right_eyeball'), c('lips'); ex = unit(le - re_); up = (le + re_) / 2 - li; up = unit(up - ex * (up @ ex)); ez = np.cross(ex, up)
if (c('nose') - (le + re_) / 2) @ ez < 0: ex, ez = -ex, -ez
o0, R0 = ((le + re_) / 2 + li) / 2, np.stack([ex, up, ez], 1)          # camera -> tete : (x - o0) @ R0

def rot(deg):
    rx, ry, rz = np.radians(deg); cx, sx, cy, sy, cz, sz = math.cos(rx), math.sin(rx), math.cos(ry), math.sin(ry), math.cos(rz), math.sin(rz)
    return np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]) @ np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]) @ np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
u_ = 100.0 if RG.get('unite') == 'cm' else 1.0
CJ = R / 'corps' / 'corps.json'; DROIT = np.array(json.loads(CJ.read_text())['rotation']) if CJ.exists() and RG.get('corps', True) and RG.get('dossier', 'export') == 'export' else np.eye(3)      # avec un corps : debout, pas penche comme le repere de la tete
M = rot(RG.get('rotation_deg', [0, 0, 0])) @ np.diag(np.asarray(RG.get('echelle', [1, 1, 1]), float)) @ DROIT * u_     # lineaire, applique apres le repere tete
if RG.get('corps', True) and RG.get('dossier', 'export') == 'export':
    import mesures; M = M * mesures.facteur_stature(R)                         # stature connue, si la personne demande de caler l'export dessus
Tt = np.asarray(RG.get('translation_m', [0, 0, 0]), float) * u_
vers = lambda P: ((P - o0) @ R0) @ M.T + Tt                            # points camera -> export
EX = {k: float(v) for k, v in (RG.get('expression') or {}).items()}; XJ, XB, Dx = None, b'', 0.                     # expression choisie dans le studio (expressions.py) : memes deplacements qu'a l'ecran
if EX:
    XJ = json.loads((R / 'studio' / 'expressions.json').read_text(encoding='utf-8')); XB = (R / 'studio' / 'expressions.bin').read_bytes(); zx = np.load(R / 'studio' / 'expressions.npz'); nx = list(zx['noms']); EX = {k: v for k, v in EX.items() if k in nx}
    Dx = sum((v * zx['D'][nx.index(k)] + 4 * v * (1 - v) * zx['B'][nx.index(k)] for k, v in EX.items()), np.zeros((5023, 3))) @ M.T
def bouge(couche, P):
    """sommets d'une couche (cils, cornee, dents...) avec l'expression, repere de la tete"""
    c = XJ['couches'].get(couche) if EX else None; P = np.array(P, np.float64)
    if not c or c['n'] != len(P): return P
    for k, v in EX.items():
        for n, w in ((k, v), (k + '~', 4 * v * (1 - v))):
            if n in c['debut']: P += w * np.frombuffer(XB, np.float32, len(P) * 3, c['debut'][n]).reshape(-1, 3)
    return P
COL = R / 'corps' / 'tete_col.npz'; V = np.load(COL)['V'].astype(np.float64) @ M.T + Tt if COL.exists() and RG.get('corps', True) else vers(X)      # avec un corps : le col evase de la tete passe sous la peau
V = V + Dx; t = V[f]; fn = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
if (unit(fn) * unit(t.mean(1) - V.mean(0))).sum(1).mean() < 0: f = f[:, ::-1]; uvf = uvf[:, ::-1]; t = V[f]; fn = -fn
VN = np.zeros_like(V)
for k in range(3): np.add.at(VN, f[:, k], fn)
VN = unit(VN)
if COL.exists() and RG.get('corps', True):                             # normales de la tete d'origine : le col range sous la peau ne doit pas marquer la jointure
    V1 = vers(X) + Dx; t1 = V1[f]; fn1 = np.cross(t1[:, 1] - t1[:, 0], t1[:, 2] - t1[:, 0]); VN = np.zeros_like(V1)
    for k in range(3): np.add.at(VN, f[:, k], fn1)
    VN = unit(VN)
paires = np.stack([f.ravel(), uvf.ravel()], 1); uniq, inv = np.unique(paires, axis=0, return_inverse=True)
P, N, UV, I = V[uniq[:, 0]], VN[uniq[:, 0]], uvs[uniq[:, 1]], inv.reshape(-1, 3)        # sommets dedoubles par couple (sommet, uv)
tex = {k: TX / f'{k}.png' for k in ('albedo', 'normal', 'roughness', 'specular', 'sss') if (TX / f'{k}.png').exists()}
if COL.exists() and RG.get('corps', True) and (R / 'corps' / 'tete_albedo.png').exists(): tex['albedo'] = R / 'corps' / 'tete_albedo.png'
if RG.get('peau') == 'photo' and (R / 'studio' / f'{who}_photo.png').exists(): tex['albedo'] = R / 'studio' / f'{who}_photo.png'      # photo directe, sa lumiere comprise
if (TX / 'choix' / f"{RG.get('peau')}.png").exists(): tex['albedo'] = TX / 'choix' / f"{RG['peau']}.png"      # autre texture choisie dans l'atelier
if 'maps' in RG:                                                        # maps decochees : ni dans les fichiers ni dans le materiau
    for k in [k for k in tex if k != 'albedo' and k not in RG['maps']]: del tex[k]; (O / f'{who}_{k}.png').unlink(missing_ok=True)
import matieres; MAT = RG.get('matieres') or {}; matieres.cartes_peau(tex, MAT, R, R / 'travail')      # cartes de la peau : generee, par defaut ou fournie, melangees comme a l'ecran
fmt = set(RG['formats']); ecrit = []
(O / f'{who}_camera.json').write_text(json.dumps(dict(K=np.load(cam)['K'].tolist(), R0=R0.tolist(), o0=o0.tolist(), M=M.tolist(), Tt=Tt.tolist())))      # camera de la photo dans le repere de l'export : guide d'orbite (generation/sharp2/orbit_mesh.py)

if 'albedo' in tex:                                                    # zones non vues : couleur vue la plus proche, floutee (comme la visionneuse)
    from scipy import ndimage as ndi
    al = np.asarray(Image.open(tex['albedo']).convert('RGB'), np.float32); cv_ = al.sum(2) > 8; bm_ = max(1, cv_.shape[0] // 512); cv_ &= ndi.binary_erosion(cv_, iterations=bm_, border_value=1) | ~ndi.binary_dilation(ndi.binary_opening(cv_, iterations=2 * bm_), iterations=bm_)      # le bord vu est noirci par le lissage : il ne sert pas a remplir le reste
    if (~cv_).any() and cv_.any():
        _, (iy, ix) = ndi.distance_transform_edt(~cv_, return_indices=True); h_, w_ = cv_.shape
        fl_ = ndi.gaussian_filter(al[iy, ix], (h_ / 128, w_ / 128, 0)); al = np.where(cv_[..., None], al, fl_)
    if RG.get('peau') == 'unie': al[:] = np.median(al[cv_], 0) if cv_.any() else (217, 184, 164)      # teint moyen, sans texture
    al = np.clip(al + .5, 0, 255).astype(np.uint8); TN = RG.get('teint') or {}      # rougeur et bronzage choisis dans l'atelier
    al = matieres.dose_couleur(al, MAT.get('peau.couleur'))
    if any(TN.values()): import teint; al = teint.applique(al, **TN, tete=True)
    Image.fromarray(al).save(O / f'{who}_albedo.png'); tex['albedo'] = O / f'{who}_albedo.png'
if fmt & {'obj', 'ply', 'usda'}:
    for k, p in tex.items():
        if Path(p) != O / f'{who}_{k}.png': shutil.copy(p, O / f'{who}_{k}.png')
if 'obj' in fmt:
    with open(O / f'{who}.mtl', 'w') as m:
        m.write(f'newmtl tete\nKd 1 1 1\nKs 0 0 0\nmap_Kd {who}_albedo.png\n' + (f'norm {who}_normal.png\nbump {who}_normal.png\n' if 'normal' in tex else '') + (f'map_Pr {who}_roughness.png\n' if 'roughness' in tex else ''))
    with open(O / f'{who}.obj', 'w') as o:
        o.write(f'# tete {who} - repere tete, unite {"cm" if u_ == 100 else "m"}\nmtllib {who}.mtl\no tete\n')
        o.write(''.join(f'v {a:.6f} {b:.6f} {c_:.6f}\n' for a, b, c_ in P)); o.write(''.join(f'vt {a:.6f} {b:.6f}\n' for a, b in UV))
        o.write(''.join(f'vn {a:.5f} {b:.5f} {c_:.5f}\n' for a, b, c_ in N)); o.write('usemtl tete\ns 1\n')
        o.write(''.join(f'f {a}/{a}/{a} {b}/{b}/{b} {c_}/{c_}/{c_}\n' for a, b, c_ in I + 1))
    ecrit.append(f'{who}.obj')
if 'ply' in fmt:
    from plyfile import PlyData, PlyElement
    v = np.empty(len(P), [(n, 'f4') for n in ('x', 'y', 'z', 'nx', 'ny', 'nz', 's', 't')])
    for i, n in enumerate(('x', 'y', 'z')): v[n] = P[:, i]; v['n' + n] = N[:, i]
    v['s'], v['t'] = UV[:, 0], UV[:, 1]
    fa = np.empty(len(I), [('vertex_indices', 'i4', (3,))]); fa['vertex_indices'] = I
    PlyData([PlyElement.describe(v, 'vertex'), PlyElement.describe(fa, 'face')], comments=[f'TextureFile {who}_albedo.png']).write(str(O / f'{who}_maillage.ply')); ecrit.append(f'{who}_maillage.ply')
import corps_accord
KC = RG.get('corps_peau') or {}; GC = corps_accord.gains(KC); BASE = R / 'corps' / 'corps_couleur_base.png'; UNIE = KC.get('peau') == 'unie' and BASE.exists()
def peau_corps(im, lis):
    """couleur du corps comme a l'ecran : peau unie ou detaillee, teint, puis raccord au cou"""
    import teint; Image.MAX_IMAGE_PIXELS = None
    if UNIE: im = np.array(Image.open(BASE).convert('RGB').resize(im.shape[1::-1], Image.LANCZOS))
    im = matieres.dose_couleur(im, MAT.get('peau.couleur'), True); im = teint.applique(im, **(RG.get('teint') or {}))
    return im if GC is None else corps_accord.applique(im, lis(0).astype(float), lis(3).reshape(-1, 3).astype(int), lis(2), np.load(COL)['V'].astype(float), GC)
if 'glb' in fmt:
    bufs, views, acc = [], [], []
    def add(data, target=None):
        b = data.tobytes(); off = sum(len(x) for x in bufs); pad = (-len(b)) % 4; bufs.append(b + b'\0' * pad)
        views.append({'buffer': 0, 'byteOffset': off, 'byteLength': len(b), **({'target': target} if target else {})}); return len(views) - 1
    def accessor(data, typ, comp, target):
        v_ = add(data, target); a = {'bufferView': v_, 'componentType': comp, 'count': len(data), 'type': typ}
        if typ == 'VEC3' and comp == 5126: a.update(min=data.min(0).tolist(), max=data.max(0).tolist())
        acc.append(a); return len(acc) - 1
    ap = accessor(P.astype(np.float32), 'VEC3', 5126, 34962); an = accessor(N.astype(np.float32), 'VEC3', 5126, 34962)
    at = accessor(np.stack([UV[:, 0], 1 - UV[:, 1]], 1).astype(np.float32), 'VEC2', 5126, 34962)
    ai = accessor(I.astype(np.uint32).ravel(), 'SCALAR', 5125, 34963)
    images, textures = [], []
    def image(pil):
        bio = io.BytesIO(); pil.save(bio, 'PNG'); images.append({'bufferView': add(np.frombuffer(bio.getvalue(), np.uint8)), 'mimeType': 'image/png'})
        textures.append({'source': len(images) - 1}); return len(textures) - 1
    mat = {'name': 'tete', 'pbrMetallicRoughness': {'metallicFactor': 0.0, 'roughnessFactor': 1.0}, 'doubleSided': False}
    if 'albedo' in tex: mat['pbrMetallicRoughness']['baseColorTexture'] = {'index': image(Image.open(tex['albedo']).convert('RGB'))}
    if 'normal' in tex: mat['normalTexture'] = {'index': image(Image.open(tex['normal']).convert('RGB'))}
    if 'roughness' in tex:                                              # glTF : rugosite dans le vert, metal (0) dans le bleu
        r_ = np.asarray(Image.open(tex['roughness']).convert('L')); mr = np.zeros(r_.shape + (3,), np.uint8); mr[..., 1] = r_
        mat['pbrMetallicRoughness']['metallicRoughnessTexture'] = {'index': image(Image.fromarray(mr))}
    gl = {'asset': {'version': '2.0', 'generator': 'Face3D tete'}, 'scene': 0, 'scenes': [{'nodes': [0]}], 'nodes': [{'mesh': 0, 'name': who}],
          'meshes': [{'name': who, 'primitives': [{'attributes': {'POSITION': ap, 'NORMAL': an, 'TEXCOORD_0': at}, 'indices': ai, 'material': 0}]}],
          'materials': [mat], 'accessors': acc, 'bufferViews': views, 'buffers': [{'byteLength': sum(len(x) for x in bufs)}],
          **({'images': images, 'textures': textures, 'samplers': [{}]} if images else {})}
    BOU = [R / 'studio' / 'bouche.glb'] if EX and any(k in XJ['couches'].get('bouche', {'debut': {}})['debut'] for k in EX) else []      # dents et langue : seulement si la bouche bouge
    for src in (sorted((R / 'cils').glob('*.glb')) + BOU + (sorted((R / 'corps').glob('*.glb')) if RG.get('corps', True) else []) if RG.get('dossier', 'export') == 'export' else []):      # cils, sourcils, filet humide, cornee : memes fichiers, places par la meme transformation
        b = src.read_bytes(); lj = struct.unpack('<I', b[12:16])[0]; g2 = json.loads(b[20:20 + lj]); bn = b[28 + lj:]; vw = [bn[v['byteOffset']:v['byteOffset'] + v['byteLength']] for v in g2['bufferViews']]; a2 = g2['accessors']
        lis = lambda k: np.frombuffer(vw[a2[k]['bufferView']], np.uint32 if a2[k]['type'] == 'SCALAR' else np.float32).reshape(a2[k]['count'], -1); Mi = np.linalg.inv(M); tri = lis(3).reshape(-1, 3); tri = tri[:, ::-1] if np.linalg.det(M) < 0 else tri
        pr = {'attributes': {'POSITION': accessor((bouge(src.stem, lis(0)) @ M.T + Tt).astype(np.float32), 'VEC3', 5126, 34962), 'NORMAL': accessor(unit(lis(1) @ Mi).astype(np.float32), 'VEC3', 5126, 34962), 'TEXCOORD_0': accessor(np.array(lis(2)), 'VEC2', 5126, 34962)}, 'indices': accessor(np.ascontiguousarray(tri).ravel(), 'SCALAR', 5125, 34963)}
        t0 = len(textures); TN = RG.get('teint') or {}; dc = R / 'corps' / 'corps_normal_detail.png'
        if src.stem == 'corps' and dc.exists():                        # grain de peau : 4096 dans le glb, cartes entieres en 8192 a cote
            Image.MAX_IMAGE_PIXELS = None; sv = lambda k: g2['images'][g2['textures'][k['index']]['source']]['bufferView']; m0 = g2['materials'][0]
            for k, f in (('normal', dc), ('roughness', R / 'corps' / 'corps_roughness.png'), ('specular', R / 'corps' / 'corps_specular.png')): shutil.copy(f, O / f'{who}_corps_{k}.png')
            c8 = R / 'corps' / 'corps_couleur_8k.png'
            if c8.exists(): Image.fromarray(peau_corps(np.array(Image.open(c8).convert('RGB')), lis)).save(O / f'{who}_corps_couleur.png')
            bo = io.BytesIO(); Image.open(dc).resize((4096, 4096), Image.BOX).save(bo, 'PNG'); vw[sv(m0['normalTexture'])] = bo.getvalue(); r8 = np.asarray(Image.open(R / 'corps' / 'corps_roughness.png').convert('L').resize((4096, 4096), Image.BOX)); mr8 = np.zeros((4096, 4096, 3), np.uint8); mr8[..., 1] = r8; bo = io.BytesIO(); Image.fromarray(mr8).save(bo, 'PNG'); vw[sv(m0['pbrMetallicRoughness']['metallicRoughnessTexture'])] = bo.getvalue()
        if src.stem == 'corps' and (any(TN.values()) or GC is not None or UNIE or 'peau.couleur' in MAT):                   # le corps prend le meme teint que la tete ; la sous-couche grise ne change pas
            import teint; ic = g2['images'][g2['textures'][g2['materials'][0]['pbrMetallicRoughness']['baseColorTexture']['index']]['source']]['bufferView']; bo = io.BytesIO(); Image.fromarray(peau_corps(np.array(Image.open(io.BytesIO(vw[ic])).convert('RGB')), lis)).save(bo, 'PNG'); vw[ic] = bo.getvalue()
        matieres.images_glb(src.stem, g2, vw, MAT, R)
        for im_ in g2['images']: images.append({'bufferView': add(np.frombuffer(vw[im_['bufferView']], np.uint8)), 'mimeType': 'image/png'}); textures.append({'source': len(images) - 1})
        m2 = g2['materials'][0]; p2 = m2['pbrMetallicRoughness']; p2['baseColorTexture']['index'] += t0; p2['metallicRoughnessTexture']['index'] += t0; m2['normalTexture']['index'] += t0
        if src.stem == 'corps' and dc.exists():                        # reflets : extension standard, intensite dans l'alpha
            a8 = Image.open(R / 'corps' / 'corps_specular.png').convert('L').resize((4096, 4096), Image.BOX); m2['extensions'] = {'KHR_materials_specular': {'specularFactor': 1.0, 'specularTexture': {'index': image(Image.merge('RGBA', (a8, a8, a8, a8)))}}}; gl['extensionsUsed'] = ['KHR_materials_specular']
        if src.stem == 'bouche': m2 = {k: v for k, v in m2.items() if k not in ('normalTexture', 'alphaMode')}      # texture en aplats : pas de relief ni de transparence
        gl['materials'].append(m2); pr['material'] = len(gl['materials']) - 1; gl['meshes'].append({'name': src.stem, 'primitives': [pr]}); gl['nodes'].append({'mesh': len(gl['meshes']) - 1, 'name': src.stem}); gl['scenes'][0]['nodes'].append(len(gl['nodes']) - 1)
    gl['buffers'][0]['byteLength'] = sum(len(x) for x in bufs); gl.update({'images': images, 'textures': textures, 'samplers': [{}]} if images else {})
    js = json.dumps(gl, separators=(',', ':')).encode(); js += b' ' * ((-len(js)) % 4); bin_ = b''.join(bufs)
    with open(O / f'{who}.glb', 'wb') as g:
        g.write(struct.pack('<III', 0x46546C67, 2, 12 + 8 + len(js) + 8 + len(bin_))); g.write(struct.pack('<II', len(js), 0x4E4F534A)); g.write(js)
        g.write(struct.pack('<II', len(bin_), 0x004E4942)); g.write(bin_)
    ecrit.append(f'{who}.glb')
PB = R / 'studio' / 'poils.bin'; QP = RG.get('poils') or {}
if RG.get('unite') == 'cm' and PB.exists() and QP:       # vrais poils pour Unreal : Groom Alembic, memes courbes que poils.js, meme place que le glb
    from poils_reglages import selection; a = np.frombuffer(PB.read_bytes(), np.float32).reshape(-1, 16); a = a[selection(a,QP)].astype(np.float64)
    if len(a):
        import ogawa
        t = np.linspace(0, 1, 6)[None, :, None]; r_, n_, s_ = a[:, None, :3], a[:, None, 3:6], a[:, None, 6:9]; Lg = a[:, 9, None, None] * .001; lat = np.cross(a[:, 3:6], a[:, 6:9])[:, None] * (a[:, 11, None, None] - .5) * .7; P_ = (r_ + Lg * (n_ * .42 * (t - .62 * t * t) + s_ * (.45 * t + .5 * t * t) + lat * t * t)) @ M.T + Tt
        cb = np.array(json.loads((R / 'studio' / 'poils.json').read_text())['couleur']); fin = 1 - np.clip((a[:, 10] - 14) / 45, 0, 1); k_ = (fin * (.6 + .4 * ((a[:, 11] * 13.3) % 1)))[:, None]; cl = cb * .45 + np.array([.62, .42, .25]) * .55; C_ = np.repeat((cb * 1.2 * (1 - k_) + cl * k_)[:, None], 6, 1); lg = (a[:, 10] * 1e-4)[:, None] * (1 - .75 * t[..., 0] ** 2)
        ogawa.ecrire(O / f'{who}_poils.abc', P_[..., [0, 2, 1]], np.arange(0, len(a), 20), np.zeros((len(a), 2)), lg, np.clip(C_, 0, 1)); ecrit.append(f'{who}_poils.abc')
        import subprocess; rp = subprocess.run([sys.executable, '-I', '-X', 'utf8', str(Path(__file__).parent / 'poils_cartes.py'), str(R), str(cam), '2048', json.dumps(QP)], capture_output=True)      # mêmes poils : sens, densite et longueur
        if not rp.returncode:
            for f in O.glob(f'{who}_poils_*.png'): f.unlink()
            [shutil.copy(f, O / f'{who}_poils_{f.name}') for f in sorted((R / 'poils').glob('*.png')) if f.stem in {f'{z}_{c}' for z in ('tete','corps') for c in ('sens','densite','longueur')}]
    else:
        (O / f'{who}_poils.abc').unlink(missing_ok=True)
        for f in O.glob(f'{who}_poils_*.png'): f.unlink()
if 'usda' in fmt:
    fl = lambda a: ', '.join(f'({", ".join(f"{x:.6f}" for x in r)})' for r in a)
    with open(O / f'{who}.usda', 'w') as u:
        u.write(f'#usda 1.0\n(\n    defaultPrim = "tete"\n    metersPerUnit = {0.01 if u_ == 100 else 1.0}\n    upAxis = "Y"\n)\n\ndef Xform "tete"\n{{\n')
        u.write('    def Mesh "maillage" (\n        prepend apiSchemas = ["MaterialBindingAPI"]\n    )\n    {\n')
        u.write(f'        int[] faceVertexCounts = [{", ".join(["3"] * len(I))}]\n        int[] faceVertexIndices = [{", ".join(map(str, I.ravel()))}]\n')
        u.write(f'        point3f[] points = [{fl(P)}]\n        normal3f[] normals = [{fl(N)}] (\n            interpolation = "vertex"\n        )\n')
        u.write(f'        texCoord2f[] primvars:st = [{fl(UV)}] (\n            interpolation = "vertex"\n        )\n        uniform token subdivisionScheme = "none"\n')
        u.write('        rel material:binding = </tete/Materiau>\n    }\n')
        u.write('    def Material "Materiau"\n    {\n        token outputs:surface.connect = </tete/Materiau/PBR.outputs:surface>\n')
        u.write('        def Shader "PBR"\n        {\n            uniform token info:id = "UsdPreviewSurface"\n            float inputs:metallic = 0\n')
        u.write('            color3f inputs:diffuseColor.connect = </tete/Materiau/Albedo.outputs:rgb>\n' if 'albedo' in tex else '')
        u.write('            normal3f inputs:normal.connect = </tete/Materiau/Normale.outputs:rgb>\n' if 'normal' in tex else '')
        u.write('            float inputs:roughness.connect = </tete/Materiau/Rugosite.outputs:r>\n' if 'roughness' in tex else '            float inputs:roughness = 0.6\n')
        u.write('            token outputs:surface\n        }\n        def Shader "St"\n        {\n            uniform token info:id = "UsdPrimvarReader_float2"\n            string inputs:varname = "st"\n            float2 outputs:result\n        }\n')
        for nom, k, extra in (('Albedo', 'albedo', '            token inputs:sourceColorSpace = "sRGB"\n'), ('Normale', 'normal', '            token inputs:sourceColorSpace = "raw"\n            float4 inputs:scale = (2, 2, 2, 1)\n            float4 inputs:bias = (-1, -1, -1, 0)\n'), ('Rugosite', 'roughness', '            token inputs:sourceColorSpace = "raw"\n')):
            if k in tex:
                u.write(f'        def Shader "{nom}"\n        {{\n            uniform token info:id = "UsdUVTexture"\n            asset inputs:file = @./{who}_{k}.png@\n{extra}')
                u.write('            float2 inputs:st.connect = </tete/Materiau/St.outputs:result>\n            float3 outputs:rgb\n            float outputs:r\n        }\n')
        u.write('    }\n}\n')
    ecrit.append(f'{who}.usda')

# splats : repere camera -> export, covariances transformees exactement
SP = R / 'splats'
if fmt & {'splats_ply', 'splat'} and SP.exists():
    from plyfile import PlyData
    L = (R0 @ M.T).T                                                     # x_export = L @ (x - o0) + Tt
    for src in sorted(SP.glob('*.ply')):
        if src.name.endswith('_brut.ply') or 'splats' in RG and src.stem not in RG['splats']: continue
        v = PlyData.read(str(src))['vertex']; n = len(v)
        Pc = np.stack([v['x'], v['y'], v['z']], 1).astype(np.float64); Pe = vers(Pc)
        s = np.exp(np.stack([v[f'scale_{i}'] for i in range(3)], 1).astype(np.float64)); q = unit(np.stack([v[f'rot_{i}'] for i in range(4)], 1).astype(np.float64))
        w_, x_, y_, z_ = q.T
        Rq = np.stack([1 - 2 * (y_ * y_ + z_ * z_), 2 * (x_ * y_ - w_ * z_), 2 * (x_ * z_ + w_ * y_), 2 * (x_ * y_ + w_ * z_), 1 - 2 * (x_ * x_ + z_ * z_), 2 * (y_ * z_ - w_ * x_),
                       2 * (x_ * z_ - w_ * y_), 2 * (y_ * z_ + w_ * x_), 1 - 2 * (x_ * x_ + y_ * y_)], 1).reshape(n, 3, 3)
        A_ = L[None] @ Rq * s[:, None, :]                                    # L R S
        Sg = A_ @ A_.transpose(0, 2, 1); ev, evec = np.linalg.eigh(Sg)
        evec[np.linalg.det(evec) < 0, :, 0] *= -1                            # rotation propre
        ns = np.sqrt(np.maximum(ev, 1e-14)); m_ = evec
        tr_ = m_[:, 0, 0] + m_[:, 1, 1] + m_[:, 2, 2]                       # matrice -> quaternion (wxyz)
        qw = np.sqrt(np.maximum(1 + tr_, 1e-12)) / 2; qx = (m_[:, 2, 1] - m_[:, 1, 2]) / (4 * qw); qy = (m_[:, 0, 2] - m_[:, 2, 0]) / (4 * qw); qz = (m_[:, 1, 0] - m_[:, 0, 1]) / (4 * qw)
        bad = qw < 1e-3
        if bad.any():                                                        # cas trace ~ -1 : passage par l'axe dominant
            from scipy.spatial.transform import Rotation
            xyzw = Rotation.from_matrix(m_[bad]).as_quat(); qw[bad], qx[bad], qy[bad], qz[bad] = xyzw[:, 3], xyzw[:, 0], xyzw[:, 1], xyzw[:, 2]
        Q = unit(np.stack([qw, qx, qy, qz], 1))
        col = np.stack([v[f'f_dc_{i}'] for i in range(3)], 1); op = np.asarray(v['opacity'], np.float64)
        if 'splats_ply' in fmt:
            from calage_rayons import ecrire_ply
            ecrire_ply(O / src.name, Pe, col * 0.28209479177387814 + .5, 1 / (1 + np.exp(-op)), ns, Q); ecrit.append(src.name)
        if 'splat' in fmt:                                                   # format .splat (32 octets : xyz f32, echelles f32, rgba u8, quat u8)
            o_ = np.argsort(-(ns.prod(1) * (1 / (1 + np.exp(-op)))))
            rgba = np.clip(np.concatenate([col * 0.28209479177387814 + .5, (1 / (1 + np.exp(-op)))[:, None]], 1) * 255, 0, 255).astype(np.uint8)
            qb = np.clip(Q * 128 + 128, 0, 255).astype(np.uint8)
            rec = np.empty(n, [('p', '<f4', 3), ('s', '<f4', 3), ('c', 'u1', 4), ('q', 'u1', 4)])
            rec['p'], rec['s'], rec['c'], rec['q'] = Pe[o_], ns[o_], rgba[o_], qb[o_]
            rec.tofile(O / src.with_suffix('.splat').name); ecrit.append(src.with_suffix('.splat').name)
GNM_PY = Path(moteur('GNM') + '/venv/Scripts/python.exe')                   # meme venv que l'ajustement GNM (tete.py)
if RG.get('dossier', 'export') == 'export' and (R / 'studio/expressions_gnm.npz').is_file() and GNM_PY.is_file():      # expressions en parametres OpenXR ; jamais bloquant
    import subprocess
    r = subprocess.run([str(GNM_PY), '-I', '-X', 'utf8', str(Path(__file__).parent / 'openxr.py'), str(R), str(O / f'{who}_openxr.json'), json.dumps(EX)], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=300)
    if r.returncode: print('expressions OpenXR non exportees :', (r.stderr.strip().splitlines() or ['erreur inconnue'])[-1])
    else: ecrit.append(f'{who}_openxr.json')
json.dump(dict(reglages=RG, fichiers=ecrit, repere='tete : origine entre les yeux et la bouche, x droite, y haut, z avant', unite='cm' if u_ == 100 else 'm'),
          open(O / 'export.json', 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
print('OK export :', ', '.join(ecrit))
