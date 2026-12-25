"""Autres textures de peau, au choix dans l'atelier. worker, -I.
usage : textures_choix.py <dossier tete> <methode>   ecrit textures/choix/<methode>.png ; la texture normale (textures/albedo.png) n'est jamais modifiee
 brute   photos sans leur lumiere, avant nos retouches (peau commune, taches, nez, contour des yeux)
 photos  toutes les photos melangees, lumiere comprise
 freeuv  peau entierement redessinee par FreeUV d'apres les photos : sans trou ni couture, mais imaginee
 avatar  detail repris de l'avatar photo (il faut l'avoir cree)"""
import sys, json, subprocess
from pathlib import Path
T = Path(__file__).parent
METHODES = {'brute': 'Sans retouches', 'photos': 'Toutes les photos', 'freeuv': 'Redessinée (FreeUV)', 'avatar': 'Depuis l’avatar', 'perso': 'Mon image'}
LUMIERE = {'photos'}                                                     # la lumiere des photos y est encore


def sources(R, m):
    M = next(R.glob('travail/9F-maps-*')) / R.name; a = R / 'textures/albedo.png'
    return {'brute': [M / 'albedo_freeuv_apres.png' if (M / 'albedo_freeuv_apres.png').exists() else M / 'albedo_details.png', a], 'photos': [R / 'studio' / f'{R.name}_albedo.png'], 'freeuv': [M / 'freeuv_apres_brut.png', a], 'avatar': [R / 'splats/avatar_photo.ply', a], 'perso': [R / 'textures/perso/peau_couleur.png']}[m]


def a_jour(R, m):
    f = R / 'textures/choix' / f'{m}.png'; return f.exists() and all(s.exists() and s.stat().st_mtime <= f.stat().st_mtime for s in sources(R, m))


def possibles(R):
    """methodes que cette tete permet, et celles deja faites"""
    L = []
    for m, t in METHODES.items():
        try: ok = all(s.exists() for s in sources(R, m))
        except StopIteration: ok = False
        if ok: L.append({'cle': m, 'nom': t, 'lumiere': m in LUMIERE, 'url': f'/tetes/{R.name}/textures/choix/{m}.png?{int((R / "textures/choix" / f"{m}.png").stat().st_mtime)}' if a_jour(R, m) else None})
    return L


def lire_calques(R):
    """melange fait dans l'atelier (calques.js). Apres un recalcul il ne reste que les masques : a_refaire, la page le recompose sur la nouvelle texture"""
    j = R / 'textures/choix/calques.json'
    if not j.exists() or not json.loads(j.read_text(encoding='utf-8'))['calques']: return None
    return {**json.loads(j.read_text(encoding='utf-8')), 'a_refaire': not (R / 'textures/choix/calques.png').exists()}


def effacer(R):
    """tete refaite : ses autres textures ne vont plus ; la peinture (masques) est gardee"""
    for f in (R / 'textures/choix').glob('*'):
        if f.name != 'calques.json' and not f.name.startswith('masque_'): f.unlink()


def garder_calques(R, j):
    import base64, io, math; from PIL import Image
    def png(d, n):
        if not isinstance(d, str) or not d.startswith('data:image/png;base64,'): raise ValueError('image attendue')
        im = Image.open(io.BytesIO(base64.b64decode(d.split(',', 1)[1])))
        if im.format != 'PNG' or im.size[0] != im.size[1] or im.size[0] > n: raise ValueError('image refusée')
        return im.convert('RGB')
    e = j['etat']; L = e['calques'][:12]; src = {'albedo', 'photo', *METHODES}; modes = {'normal', 'detail', 'couleur', 'teinte', 'eclaircir', 'assombrir', 'multiplier'}
    if any(c['src'] not in src or c['mode'] not in modes for c in L): raise ValueError('calque inconnu')
    im = png(j['image'], 4096); masques = [png(c['masque'], 1024) for c in L]; borne = lambda v, a, b: min(max(float(v) if math.isfinite(float(v)) else a, a), b)
    O = R / 'textures/choix'; O.mkdir(parents=True, exist_ok=True); [x.unlink() for x in O.glob('masque_*.png')]; im.save(O / 'calques.png'); S = []
    for i, (c, m) in enumerate(zip(L, masques)): f = O / f'masque_{i}.png'; m.convert('L').save(f); S.append({'src': c['src'], 'mode': c['mode'], 'op': borne(c['op'], 0, 100), 'vu': bool(c['vu']), 'masque': f'/tetes/{R.name}/textures/choix/{f.name}?{f.stat().st_mtime_ns}'})
    (O / 'calques.json').write_text(json.dumps({'detail': borne(e['detail'], 1, 40), 'calques': S}, indent=1), encoding='utf-8')


def combler(al):
    import numpy as np
    from scipy import ndimage as ndi
    ok = al.sum(2) > 8
    if ok.all() or not ok.any(): return al
    i = ndi.distance_transform_edt(~ok, return_distances=False, return_indices=True); h, w = ok.shape; return np.where(ok[..., None], al, ndi.gaussian_filter(al[tuple(i)], (h / 128, w / 128, 0)))


if __name__ == '__main__':
    import numpy as np, cv2; from PIL import Image
    sys.path.insert(0, str(T)); R = Path(sys.argv[1]).resolve(); m = sys.argv[2]
    if m not in METHODES: sys.exit('methode inconnue')
    S = sources(R, m); manque = [s.name for s in S if not s.exists()]
    if manque: sys.exit('il manque ' + ', '.join(manque) + (" : cree d'abord l'avatar photo" if m == 'avatar' else ''))
    O = R / 'textures/choix'; O.mkdir(exist_ok=True); f = O / f'{m}.png'; raw = next(R.glob('travail/9F-bake-uv-*')); fo = json.loads((raw / 'forme.json').read_text(encoding='utf-8')); lit = lambda p: np.asarray(Image.open(p).convert('RGB'), np.float32); a = R / 'textures/albedo.png'
    if m == 'photos':
        r = subprocess.run([sys.executable, '-I', '-X', 'utf8', str(T / 'texture_photo.py'), str(raw), str(S[0]), str(f), fo['principale'], *[v for v in fo['vues'] if v != fo['principale']], '--toutes'], capture_output=True, text=True, encoding='utf-8', errors='replace')
        if r.returncode: sys.exit(r.stderr[-300:])
        print('OK', r.stdout.strip()); sys.exit()
    if m == 'perso': im = lit(S[0])
    elif m == 'avatar':
        from avatar_texture import cuire, REG
        im, part = cuire(R, lit(a), dict(REG))
    else:
        from scipy import ndimage as ndi
        base = lit(a); n = base.shape[0]; x = lit(S[0])
        if m == 'freeuv': c = np.zeros((1024, 1024, 3), np.float32); c[192:832, 192:832] = cv2.resize(x, (640, 640), interpolation=cv2.INTER_CUBIC); x = c      # FreeUV ne dessine que le carre du visage
        im = cv2.resize(x, (n, n), interpolation=cv2.INTER_CUBIC).clip(0, 255); ok = cv2.resize((x.sum(2) > 60).astype(np.uint8), (n, n), interpolation=cv2.INTER_NEAREST) > 0
        yy, xx = np.mgrid[:n, :n] / n; ilots = (yy < .15) & ((xx < .15) | (xx > .85)); ok &= ~ilots                                  # les yeux sont ceux de la texture normale
        if m == 'freeuv':                                                # meme teinte moyenne que la peau, raccord fondu au bord du masque
            b = np.clip(ndi.distance_transform_edt(ok) / (30 * n / 1024), 0, 1)[..., None]; z = ok & (base.sum(2) > 30); im = im * (np.median(base[z], 0) / np.maximum(np.median(im[z], 0), 1)); im = np.where(ok[..., None], im, combler(base)); im = combler(base) * (1 - b) + im * b
        else: im = np.where(ok[..., None], im, base * (ilots | (base.sum(2) > 8))[..., None])
    Image.fromarray(combler(np.asarray(im, np.float32)).round().clip(0, 255).astype(np.uint8)).save(f)
    from gnm_yeux import masque_uv
    if (R / 'textures/oeil_left.png').exists(): x = lit(f); y = masque_uv(x.shape[0]); x[y] = lit(a)[y]; Image.fromarray(x.astype(np.uint8)).save(f)
    print('OK texture', METHODES[m])
