"""Poils fins du visage et expressions d'une tete deja faite, en fichiers a part. worker, -I ; lance par details_tete.py.
usage : duvet.py poils <dossier tete> <sortie> [carte.png]     -> poils.glb (une courbe par poil), longueur.png, densite.png, sens.png, poils.json
        duvet.py expressions <dossier tete> <sortie>           -> bouche.glb (dents, gencives, langue), expressions.bin, expressions.json
carte.png : longueur des poils dans les UV de la tete, noir = aucun, blanc = 10 mm. Couleur : celle des cheveux deja poses, sinon celle des sourcils.
Densites, longueurs et sens sont plausibles, pas mesures. Dents et langue : modele GNM, teintes generiques."""
import json, os, shutil, subprocess, sys
from pathlib import Path
import numpy as np
T = Path(__file__).parent; sys.path.insert(0, str(T)); POINTS, BLANC_MM = 40, 10.
NOMS = {'cligner gauche': ('Blink left', 'Eyes'), 'cligner droit': ('Blink right', 'Eyes'), 'plisser les yeux': ('Squint', 'Eyes'), 'ecarquiller': ('Eyes wide', 'Eyes'), 'lever les sourcils': ('Raise brows', 'Brows'), 'froncer': ('Frown', 'Brows'),
        'ouvrir la bouche': ('Open mouth', 'Mouth'), 'sourire': ('Smile', 'Mouth'), 'coins vers le bas': ('Corners down', 'Mouth'), 'moue': ('Pout', 'Mouth')}


def lance(*a):
    r = subprocess.run([sys.executable, '-I', '-W', 'ignore', '-X', 'utf8', *map(str, a)], capture_output=True, text=True, encoding='utf-8', errors='replace', env=os.environ)
    if r.returncode: sys.exit(f'{Path(str(a[0])).stem} : ' + (r.stdout + r.stderr).strip()[-300:])


def repos(R): raw = next(iter(R.glob('travail/9F-bake-uv-*/forme.json'))).parent; return raw / json.loads((raw / 'forme.json').read_text(encoding='utf-8'))['principale'] / 'cam_tete_repos.npz'


def teinte(R):
    """couleur de la coiffure posee sur la tete, la plus recente"""
    L = sorted([*R.glob('details/cheveux_*/meches.json'), *R.glob('cheveux/meches.json')], key=lambda f: f.stat().st_mtime); return json.loads(L[-1].read_text(encoding='utf-8'))['couleur'] if L else None


def redessine(A, R, carte):
    """poils ressemes d'apres une carte de longueur : sens et epaisseur du poil d'origine le plus proche"""
    import chemins, flame_outils as fo; from PIL import Image; from scipy.spatial import cKDTree; from studio_serveur import repere
    X = np.load(repos(R))['Xc'].astype(float); o, R0 = repere(X); H = (X - o) @ R0; D = np.load(chemins.CH['FLAME_ASSETS']); uv = D['uvs'][D['uv_faces']].astype(float); im = np.asarray(Image.open(carte).convert('L'), float) / 255; h, l = im.shape; g = np.random.default_rng(7)
    t = H[fo.F]; cr = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]); cm2 = np.linalg.norm(cr, axis=1) / 2 * 1e4; i = np.repeat(np.arange(len(t)), g.poisson(cm2 * 14)); w = g.random((len(i), 2)); s = w.sum(1) > 1; w[s] = 1 - w[s]; w = np.c_[1 - w.sum(1), w]
    q = (uv[i] * w[..., None]).sum(1); v = im[np.clip(((1 - q[:, 1]) * h).astype(int), 0, h - 1), np.clip((q[:, 0] * l).astype(int), 0, l - 1)]; k = v > .02
    if not k.any(): sys.exit('Carte de longueur vide : peindre en gris ou en blanc là où il faut des poils.')
    i, w, v = i[k], w[k], v[k]; P = (t[i] * w[..., None]).sum(1); B = A[A[:, 13] >= 0]; A2 = B[cKDTree(B[:, :3]).query(P)[1]].copy(); n = cr[i] / np.maximum(np.linalg.norm(cr[i], axis=1, keepdims=True), 1e-12); n *= np.sign((n * A2[:, 3:6]).sum(1, keepdims=True) + 1e-9)
    S = A2[:, 6:9] - n * (A2[:, 6:9] * n).sum(1, keepdims=True); A2[:, :3], A2[:, 3:6], A2[:, 6:9] = P, n, S / np.maximum(np.linalg.norm(S, axis=1, keepdims=True), 1e-9); A2[:, 9] = v * BLANC_MM * g.uniform(.8, 1.1, len(v)); A2[:, 11] = g.random(len(v)); A2[:, 13], A2[:, 14:16] = i, w[:, 1:]; return A2.astype(np.float32)


def poils(R, O, carte=None):
    from meches3d import glb
    lance(T / 'poils.py', R, repos(R)); f = R / 'studio/poils.bin'; J = json.loads((R / 'studio/poils.json').read_text(encoding='utf-8')); A = np.frombuffer(f.read_bytes(), np.float32).reshape(-1, 16)
    if c := teinte(R): J.update(couleur=c, source='cheveux')
    if carte: avant = f.read_bytes(); A = redessine(A, R, carte); f.write_bytes(A.tobytes())
    try: lance(T / 'poils_cartes.py', R, repos(R))
    finally:
        if carte: f.write_bytes(avant)
    A = A[A[:, 13] >= 0]; A = A[np.random.default_rng(1).permutation(len(A))]                    # ordre au hasard : la densite se regle en n'affichant que les premiers
    r, n, s, L, e, h = A[:, None, :3], A[:, None, 3:6], A[:, None, 6:9], A[:, 9, None, None] * 1e-3, A[:, 10], A[:, 11, None, None]; t = np.linspace(0, 1, POINTS)[None, :, None]
    P = r + L * (n * .42 * (t - .62 * t * t) + s * (.45 * t + .5 * t * t) + np.cross(n, s) * (h - .5) * .7 * t * t); c = np.array(J['couleur'], float); fin = (np.clip(1 - (e - 14) / 45, 0, 1) * (.6 + .4 * np.mod(A[:, 11] * 13.3, 1)))[:, None, None]
    C = c * 1.2 * (1 - fin) + (c * .45 + np.array([.62, .42, .25]) * .55) * fin; glb(O / 'poils.glb', P, np.broadcast_to(C, P.shape))
    for k in ('longueur', 'densite', 'sens'): shutil.copy(R / f'poils/tete_{k}.png', O / f'{k}.png')
    if carte: shutil.copy(carte, O / 'longueur.png')
    J.update(n=len(A), metric_validated=False); (O / 'poils.json').write_text(json.dumps(J), encoding='utf-8'); print('OK poils', len(A), J['source'])


def expressions(R, O):
    lance(T / 'expressions.py', R); st = R / 'studio'; E = json.loads((st / 'expressions.json').read_text(encoding='utf-8')); b = (st / 'expressions.bin').read_bytes(); B, L = b'', []; parts = {'maillage': 'head', 'bouche': 'mouth'}; n = {parts[k]: v['n'] for k, v in E['couches'].items() if k in parts}
    for m in E['morphs']:
        photo = m['groupe'] == 'photo'
        if m['nom'] not in NOMS and not photo: continue
        d = {}
        for k, p in parts.items():
            for suf, cle in (('', p), ('~', p + '_bump')):
                x = E['couches'].get(k, {'debut': {}})['debut'].get(m['nom'] + suf)
                if x is not None: q = b[x:x + 12 * E['couches'][k]['n']]; d[cle] = len(B); B += q
        nom, g = NOMS.get(m['nom'], ('Expression of the photo', 'Photo')); L.append({'id': 'photo' if photo else nom.lower().replace(' ', '_'), 'name': nom, 'group': g, 'offsets': d})
    if not L: sys.exit('Aucune expression sur cette tête.')
    (O / 'expressions.bin').write_bytes(B); (O / 'expressions.json').write_text(json.dumps({'count': n, 'morphs': L}), encoding='utf-8'); 
    # texture opaque : declaree transparente, elle se dessinait sans profondeur et les dents devenaient grises
    from remplir_texture import lit_glb, ecrit_glb
    j, B = lit_glb((st / 'bouche.glb').read_bytes()); [m.pop('alphaMode', 0) for m in j['materials']]
    (O / 'bouche.glb').write_bytes(ecrit_glb(j, [B[v.get('byteOffset', 0):v.get('byteOffset', 0) + v['byteLength']] for v in j['bufferViews']])); print('OK expressions', len(L))


if __name__ == '__main__':
    q, R, O = sys.argv[1], Path(sys.argv[2]).resolve(), Path(sys.argv[3]); O.mkdir(parents=True, exist_ok=True)
    (poils if q == 'poils' else expressions)(R, O, *sys.argv[4:])
