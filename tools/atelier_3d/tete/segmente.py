"""Elements caches ou isoles par segmentation : SAM 3.1 cherche des mots (« hair », « glasses »...) sur plusieurs vues du resultat, chaque point ou triangle vote. worker, -I.
usage : segmente.py <entree.splat|entree.glb> <sortie> <travail.json>      travail.json : {"mode": "hide" | "keep", "mots": ["hair", ...], "seuil": .4, "marge": 0}
Rien n'est refait : les points gardes sont recopies tels quels, dans le meme ordre. Marche sur le resultat de n'importe quel moteur.
Mot special : background (tout ce qui n'est pas la personne). Idee du vote 2D vers 3D : semantic-gaussians, SAGA ; aucun code repris."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__)))
import json, math, os, re, sys
from pathlib import Path
import numpy as np
N, ANGLES = 768, (0, 28, -28, 60, -60, 95, -95, 140, -140, 180)           # px par vue ; face d'abord
SPLAT = [('p', '<f4', 3), ('s', '<f4', 3), ('c', 'u1', 4), ('q', 'u1', 4)]


def valide(j):
    """demande -> travail ; mots en minuscules, sans signe"""
    if j.get('mode') not in ('hide', 'keep'): raise ValueError('mode inconnu')
    M = list(dict.fromkeys(m for m in (re.sub(r'[^a-z0-9 ]', '', str(x).lower()).strip()[:30] for x in j.get('mots') or []) if m))[:8]
    if not M: raise ValueError('choisis au moins un élément')
    return {'mode': j['mode'], 'mots': M, 'seuil': min(max(float(j.get('seuil', .4)), .1), .9)}


def lit_splat(f):
    A = np.fromfile(f, SPLAT); q = (A['q'].astype(np.float32) - 128) / 128; n = np.linalg.norm(q, axis=1, keepdims=True); q = np.where(n > 0, q / np.maximum(n, 1e-6), [1, 0, 0, 0])
    return A, {'P': A['p'].astype(np.float32), 's': A['s'].astype(np.float32), 'c': A['c'][:, :3] / 255., 'o': A['c'][:, 3] / 255., 'q': q}


def image_de(j, L, i):
    """image d'une texture du GLB, ou rien"""
    import io; from PIL import Image
    if i is None: return None
    im = j['images'][j['textures'][i]['source']]; return np.asarray(Image.open(io.BytesIO(L[im['bufferView']])).convert('RGB')) / 255. if 'bufferView' in im else None


def noeuds(j):
    """[(maille, matrice)] de la scene"""
    from scipy.spatial.transform import Rotation
    S = []
    def suit(i, M):
        n = j['nodes'][i]; A = np.eye(4)
        if 'matrix' in n: A = np.array(n['matrix'], float).reshape(4, 4).T
        else: A[:3, :3] = Rotation.from_quat(n.get('rotation', [0, 0, 0, 1])).as_matrix() * np.array(n.get('scale', [1, 1, 1])); A[:3, 3] = n.get('translation', [0, 0, 0])
        M = M @ A
        if 'mesh' in n: S.append((n['mesh'], M))
        for k in n.get('children', []): suit(k, M)
    for i in j['scenes'][j.get('scene', 0)]['nodes']: suit(i, np.eye(4))
    return S


def lit_mesh(f, total=400_000):
    """GLB -> (j, vues, primitives) et des points poses sur la surface, chacun avec son triangle"""
    from remplir_texture import lit_glb
    j, B = lit_glb(Path(f).read_bytes()); L = [B[v.get('byteOffset', 0):v.get('byteOffset', 0) + v['byteLength']] for v in j['bufferViews']]; T = {5121: 'u1', 5123: '<u2', 5125: '<u4', 5126: '<f4'}; C = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3}
    def acc(i):
        a = j['accessors'][i]; c = C[a['type']]; t = np.dtype(T[a['componentType']]); v = j['bufferViews'][a['bufferView']]; o = a.get('byteOffset', 0); pas = v.get('byteStride') or t.itemsize * c
        return np.ndarray((a['count'], c), t, L[a['bufferView']], o, (pas, t.itemsize)).copy()
    G, vus = [], set()
    for m, M in noeuds(j):
        for k, p in enumerate(j['meshes'][m]['primitives']):
            if (m, k) in vus or p.get('mode', 4) != 4 or 'indices' not in p: continue
            vus.add((m, k)); X = acc(p['attributes']['POSITION']).astype(float); X = X @ M[:3, :3].T + M[:3, 3]; F = acc(p['indices']).reshape(-1, 3).astype(np.int64); mt = j['materials'][p['material']].get('pbrMetallicRoughness', {}) if 'material' in p else {}
            im = image_de(j, L, (mt.get('baseColorTexture') or {}).get('index')); G.append({'p': p, 'F': F, 'X': X, 'uv': acc(p['attributes']['TEXCOORD_0']).astype(float) if im is not None and 'TEXCOORD_0' in p['attributes'] else None, 'im': im, 'c': np.array(mt.get('baseColorFactor', [.7, .7, .7, 1]))[:3], 'l': C and T[j['accessors'][p['indices']]['componentType']]})
    if not G: raise ValueError('maillage illisible')
    t = [g['X'][g['F']] for g in G]; A = [np.linalg.norm(np.cross(x[:, 1] - x[:, 0], x[:, 2] - x[:, 0]), axis=1) / 2 for x in t]; S = sum(a.sum() for a in A); rng = np.random.default_rng(3); P, c, tri = [], [], []; base = 0
    for g, x, a in zip(G, t, A):
        n = np.maximum(1, rng.poisson(a / S * total)); i = np.repeat(np.arange(len(a)), n); u = rng.random((len(i), 2)); s = u.sum(1) > 1; u[s] = 1 - u[s]; w = np.c_[1 - u.sum(1), u]; P.append((x[i] * w[..., None]).sum(1)); tri.append(i + base); base += len(a)
        if g['uv'] is not None: q = (g['uv'][g['F'][i]] * w[..., None]).sum(1) % 1; h, l = g['im'].shape[:2]; c.append(g['im'][np.minimum((q[:, 1] * h).astype(int), h - 1), np.minimum((q[:, 0] * l).astype(int), l - 1)])
        else: c.append(np.tile(g['c'] ** (1 / 2.2), (len(i), 1)))
    P, r = np.concatenate(P), math.sqrt(S / total) * .75
    return (j, L, G), {'P': P.astype(np.float32), 's': np.full((len(P), 3), r, np.float32), 'c': np.concatenate(c), 'o': np.full(len(P), .97), 'q': np.tile([1., 0, 0, 0], (len(P), 1))}, np.concatenate(tri), base


def cameras(P, o, scene):
    """vues autour de l'objet : y en haut, visage vers +z. Une scene vue par une seule photo n'est regardee que de devant"""
    k = o > .3; k = k if k.sum() > 100 else o >= 0; a, b = np.quantile(P[k], .02, 0), np.quantile(P[k], .98, 0); C, D = (a + b) / 2, float(max((b - a)[:2])) or 1.; r = 2.6 * D + (0 if scene else (b - a)[2] / 2); E = []
    for g in [x for x in ANGLES if not scene or abs(x) < 35]:
        t = math.radians(g); f = -np.array([math.sin(t), 0, math.cos(t)]); Q = np.stack([[math.cos(t), 0, -math.sin(t)], [0, -1., 0], f]); M = np.eye(4); M[:3, :3] = Q; M[:3, 3] = -Q @ (C - f * r); E.append(M)
    f = N * r / (1.12 * D); return np.stack(E), np.array([[f, 0, N / 2], [0, f, N / 2], [0, 0, 1]]), D


def votes(S, mots, scene=False, garde=None):
    """part des vues ou chaque point tombe dans un des mots ; les points jamais vus suivent leurs voisins"""
    import gsplat_env, torch; from gsplat import rasterization; from PIL import Image; import sam3_local
    from scipy.spatial import cKDTree
    t = lambda x: torch.from_numpy(np.asarray(x, np.float32)).cuda(); E, K, D = cameras(S['P'], S['o'], scene); G = {k: t(S[k]) for k in 'Pqsoc'}; I, Z = [], []
    with torch.no_grad():
        for e in E:
            x, al, _ = rasterization(G['P'], G['q'], G['s'], G['o'], G['c'], t(e)[None], t(K)[None], N, N, near_plane=.01 * D, packed=False, render_mode='RGB+ED', rasterize_mode='antialiased'); a = al[0, ..., 0]
            I.append(Image.fromarray(((x[0, ..., :3] + .55 * (1 - a[..., None])).clamp(0, 1) * 255).byte().cpu().numpy())); Z.append(torch.where(a > .5, x[0, ..., 3], torch.inf).cpu().numpy())
    del G; torch.cuda.empty_cache(); M = sam3_local.charge(); vrai = [m for m in mots if m != 'background'] + (['person'] if 'background' in mots else []); vu, dedans, trouve = np.zeros(len(S['P'])), np.zeros((len(S['P']), len(mots))), dict.fromkeys(mots, 0)
    for n, (im, z, e) in enumerate(zip(I, Z, E)):
        L = sam3_local.masques(M, im, vrai, .4); Q = S['P'] @ e[:3, :3].T + e[:3, 3]; u = np.floor(Q[:, :2] * K[0, 0] / np.maximum(Q[:, 2:], 1e-6) + N / 2).astype(int); k = ((u >= 0) & (u < N)).all(1) & (Q[:, 2] > 0); k[k] = Q[k, 2] < z[u[k, 1], u[k, 0]] + .025 * D; vu += k
        for i, m in enumerate(mots):
            q = [x['masque'] for x in L if x['mot'] == ('person' if m == 'background' else m)]; q = np.any(q, 0) if q else None
            if m == 'background': q = ~q if q is not None else None
            if q is not None: trouve[m] += 1; dedans[k, i] += q[u[k, 1], u[k, 0]]
        if garde: im.save(Path(garde) / f'vue_{n}.jpg')
        print(f'vue {n + 1}/{len(I)} : ' + (', '.join(sorted({x["mot"] for x in L})) or 'rien'), flush=True)
    ok = vu > 0; p = np.zeros_like(dedans); p[ok] = dedans[ok] / vu[ok, None]
    if (~ok).any() and ok.any(): _, i = cKDTree(S['P'][ok]).query(S['P'][~ok], k=min(8, int(ok.sum()))); p[~ok] = p[ok][i.reshape(len(i), -1)].mean(1)
    return p, trouve


def principal(entree, sortie, o):
    o = valide(o) | {'scene': bool(o.get('scene'))}; mesh = str(entree).lower().endswith('.glb')
    if mesh: brut_, S, tri, nt = lit_mesh(entree)
    else: brut_, S = lit_splat(entree)
    if len(S['P']) < 50: raise ValueError('résultat trop petit')
    p, trouve = votes(S, o['mots'], o['scene'] and not mesh); absents = [m for m in o['mots'] if not trouve[m]]
    if len(absents) == len(o['mots']): raise ValueError('Rien trouvé pour : ' + ', '.join(absents))
    m = (p >= o['seuil']).any(1)
    if mesh:
        from remplir_texture import ecrit_glb
        d = np.bincount(tri, m, nt) / np.maximum(np.bincount(tri, minlength=nt), 1) >= .5; g = d if o['mode'] == 'keep' else ~d; j, L, G = brut_; a, total = 0, nt
        if not g.any(): raise ValueError('Il ne resterait rien : retire un élément')
        for x in G:
            F = x['F'][g[a:a + len(x['F'])]]; a += len(x['F']); F = F if len(F) else x['F'][:1] * 0; j['bufferViews'].append({'buffer': 0, 'byteLength': 0, 'target': 34963}); L.append(F.astype(x['l']).tobytes()); j['accessors'].append({'bufferView': len(L) - 1, 'componentType': j['accessors'][x['p']['indices']]['componentType'], 'count': int(F.size), 'type': 'SCALAR'}); x['p']['indices'] = len(j['accessors']) - 1
        d_ = ecrit_glb(j, L); n = int(g.sum())
    else:
        g = m if o['mode'] == 'keep' else ~m; n, total = int(g.sum()), len(g)
        if n < 50: raise ValueError('Il ne resterait rien : retire un élément')
        d_ = brut_[g].tobytes()
    if n == total: raise ValueError('Aucun point ne correspond : rien à cacher')
    tmp = Path(str(sortie) + '.partiel'); tmp.write_bytes(d_); os.replace(tmp, sortie); r = {'gardes': n, 'total': total, 'absents': absents, 'vues': trouve}; print('OK', json.dumps(r, ensure_ascii=False), flush=True); return r


if __name__ == '__main__':
    os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', TQDM_DISABLE='1')
    try: principal(sys.argv[1], sys.argv[2], json.loads(Path(sys.argv[3]).read_text(encoding='utf-8')))
    except ValueError as e: sys.exit(str(e))
