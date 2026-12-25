"""Matieres de la peau, des yeux, des cils, des sourcils et des paupieres : pour chaque carte, la generee, une matiere par defaut ou une image fournie, a melanger.
matieres.js montre la meme chose en direct ; ici : verification des reglages, images fournies, et melange dans les fichiers de l'export."""
import base64, io, math, re
from pathlib import Path
import numpy as np
from PIL import Image
CARTES = {'peau': ('couleur', 'normal', 'roughness', 'specular', 'sss'), 'yeux': ('couleur',), 'cils': ('couleur', 'normal', 'roughness'), 'sourcils': ('couleur', 'normal', 'roughness'), 'paupiere': ('couleur', 'normal', 'roughness')}
DEFAUT = {'peau.roughness': .5, 'peau.specular': .5, 'peau.sss': .5, 'cils.roughness': .45, 'sourcils.roughness': .55, 'paupiere.roughness': .3, 'yeux.couleur': '#e6ded6', 'cils.couleur': '#17100d', 'sourcils.couleur': '#3a2a20', 'paupiere.couleur': '#b8766c'}      # memes valeurs que matieres.js
ELEMENT = {'coin': 'yeux', 'cils': 'cils', 'sourcils': 'sourcils', 'paupiere': 'paupiere'}                                     # fichier glb -> element


def fichier(R, cle): return Path(R) / 'textures' / 'perso' / (cle.replace('.', '_') + '.png')


def valide(j):
    """{'cils.couleur': {src, op, teinte}} : tout le reste est ignore"""
    S = {}
    for e, L in CARTES.items():
        for c in L:
            v = (j or {}).get(f'{e}.{c}')
            if not isinstance(v, dict): continue
            op = float(v.get('op', 1)); s = v.get('src'); t = str(v.get('teinte') or '')
            S[f'{e}.{c}'] = {'src': s if s in ('defaut', 'perso') else 'genere', 'op': min(max(op, 0.), 1.) if math.isfinite(op) else 1., **{q: min(max(float(v[q]), a), b) for q, a, b in (('int', 0., 2.), ('gam', .3, 3.), ('sat', 0., 2.)) if q in v and math.isfinite(float(v[q])) and float(v[q]) != 1}, **({'teinte': t.lower()} if re.fullmatch('#[0-9a-fA-F]{6}', t) else {})}
    return S


def garder_image(R, cle, data):
    e, _, c = cle.partition('.')
    if c not in CARTES.get(e, ()): raise ValueError('carte inconnue')
    if not isinstance(data, str) or not re.match('data:image/(png|jpeg|webp);base64,', data): raise ValueError('image PNG, JPEG ou WebP attendue')
    im = Image.open(io.BytesIO(base64.b64decode(data.split(',', 1)[1])))
    if im.width * im.height > 8192 ** 2: raise ValueError('image trop grande : 8192 pixels de côté au plus')
    im = im.convert('RGB' if c in ('couleur', 'normal') else 'L')
    if e == 'peau' and im.width != im.height: raise ValueError('image carrée attendue, dans le dépliage de la tête')
    if max(im.size) > 4096: im.thumbnail((4096, 4096), Image.LANCZOS)
    f = fichier(R, cle); f.parent.mkdir(parents=True, exist_ok=True); im.save(f); return f


def presentes(R): return {p.stem.replace('_', '.', 1): p for p in (Path(R) / 'textures' / 'perso').glob('*_*.png')}


def dose_couleur(rgb, v, peau_seule=False):
    """intensite, gamma, saturation sur une image sRGB uint8. peau_seule : la sous-couche grise du corps ne change pas"""
    if not v or not any(q in v for q in ('int', 'gam', 'sat')): return rgb
    x = (rgb[..., :3].astype(np.float32) / 255) ** 2.2; y = x ** (1 / v.get('gam', 1.)) * v.get('int', 1.); l = (y @ np.array([.2126, .7152, .0722], np.float32))[..., None]; y = np.clip(l + (y - l) * v.get('sat', 1.), 0, 1)
    if peau_seule: p = np.clip((x[..., 0] / np.maximum(x[..., 2], .001) - 1.12) / .28, 0, 1)[..., None]; y = x + (y - x) * p
    r = rgb.copy(); r[..., :3] = (255 * y ** (1 / 2.2) + .5).astype(np.uint8); return r


def melange(im, cle, v, R):
    """im : carte generee (uint8, h x w ou h x w x 3). Rend la carte melangee, meme taille"""
    f = fichier(R, cle); h, w = im.shape[:2]; c = cle.split('.')[1]; lin = lambda x: (x / 255.) ** 2.2; src = im.astype(np.float32)
    if v['src'] == 'perso' and f.exists(): src = np.asarray(Image.open(f).convert('RGB' if im.ndim == 3 else 'L').resize((w, h), Image.LANCZOS), np.float32)
    op = 0. if v['src'] == 'defaut' else v['op']; k_ = v.get('int', 1.)
    if c == 'couleur': src = dose_couleur((src + .5).astype(np.uint8), v).astype(np.float32)
    elif c != 'normal' and (k_ != 1 or 'gam' in v): src = 255 * np.clip((src / 255) ** (1 / v.get('gam', 1.)) * k_, 0, 1)
    if op == 1 and (c != 'normal' or k_ == 1): r = src
    elif c == 'normal': n = src / 127.5 - 1; n[..., :2] *= op * k_; n /= np.maximum(np.linalg.norm(n, axis=2, keepdims=True), 1e-6); r = (n + 1) * 127.5
    elif c == 'couleur': t = v.get('teinte') or DEFAUT[cle]; d = np.array([int(t[i:i + 2], 16) for i in (1, 3, 5)], np.float32); r = 255 * (lin(d) * (1 - op) + lin(src) * op) ** (1 / 2.2)
    else: r = src * op + 255 * DEFAUT[cle] * (1 - op)
    return (np.clip(r, 0, 255) + .5).astype(np.uint8)


def change(v): return v and (v['src'] != 'genere' or v['op'] < 1 or any(q in v for q in ('int', 'gam', 'sat')))


def cartes_peau(tex, M, R, O):
    """remplace dans tex les cartes de la peau que l'on a changees ; fichiers de travail dans O"""
    for k in CARTES['peau'][1:]:                                         # la couleur : dose_couleur, avec le teint
        v = M.get('peau.' + k)
        if k in tex and change(v): O.mkdir(parents=True, exist_ok=True); im = np.asarray(Image.open(tex[k]).convert('RGB' if k == 'normal' else 'L')); f = O / f'matiere_{k}.png'; Image.fromarray(melange(im, 'peau.' + k, v, R)).save(f); tex[k] = f


def images_glb(stem, g, vw, M, R):
    """cils, sourcils, yeux, paupieres : change les images d'un glb (vw : contenu de ses bufferViews)"""
    e = ELEMENT.get(stem)
    if not e: return
    m = g['materials'][0]; p = m['pbrMetallicRoughness']; lieu = lambda t: g['images'][g['textures'][t['index']]['source']]['bufferView']
    for c, t in (('couleur', p.get('baseColorTexture')), ('normal', m.get('normalTexture')), ('roughness', p.get('metallicRoughnessTexture'))):
        v = M.get(f'{e}.{c}')
        if t is None or not change(v): continue
        b = lieu(t); im = np.array(Image.open(io.BytesIO(vw[b])).convert('RGBA' if c == 'couleur' else 'RGB'))
        if c == 'roughness': im[..., 1] = melange(im[..., 1], f'{e}.{c}', v, R)
        else:
            n = melange(im[..., :3], f'{e}.{c}', v, R)
            if stem == 'coin' and (Path(R) / 'cils/coin_fond.png').exists():                          # l'iris garde sa couleur : il a son propre choix
                from scipy import ndimage as ndi
                fo = np.asarray(Image.open(Path(R) / 'cils/coin_fond.png').convert('RGB').resize(im.shape[1::-1]), np.int16); d = np.abs(fo - im[..., :3]).max(2) > 5; a = ndi.gaussian_filter(ndi.binary_closing(ndi.binary_opening(d, iterations=2), iterations=6).astype(np.float32), 3)[..., None]; n = (n * (1 - a) + im[..., :3] * a + .5).astype(np.uint8)
            im[..., :3] = n
        o = io.BytesIO(); Image.fromarray(im).save(o, 'PNG'); vw[b] = o.getvalue()
