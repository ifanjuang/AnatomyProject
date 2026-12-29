"""Maillages et points des moteurs externes lances seuls (UVFaceFusion, VGGTFace, Face Anything) : fichiers que l'atelier sait montrer.
Mis a une taille plausible d'apres leur encombrement seulement : ce n'est PAS un calage. Le fichier du moteur n'est jamais modifie."""
import json, os, struct
from pathlib import Path
import numpy as np

# moteur : (sortie, fichiers possibles, quarts de tour vers y en haut, visage vers +z)
SORTIES = {'uvfacefusion': ('mesh', ('pretraite/result.ply',), np.eye(3)), 'vggtface': ('mesh', ('pretraite/result.ply',), np.eye(3)),
           'faceanything': ('points', ('ply/geometry/frame_0000.ply', 'ply/*geometry*.ply', 'ply/*pointcloud*.ply', 'ply/*.ply', '**/*.ply'), np.diag([1., -1., -1.])),
           'worldmirror3': ('points', ('points/pointcloud.ply',), np.diag([1., -1., -1.]))}
SCENES = {'worldmirror3': .6}                                           # m, hauteur montree d'une scene entiere
HAUTEUR = .24                                                           # m, visage et haut du crane
LIMITE = 1_500_000                                                      # points gardes a l'ecran


def trouve(R, m):
    """le fichier du dernier calcul reussi"""
    if m not in SORTIES: return None
    S = Path(R) / 'splats/externe' / m / 'sortie'
    for motif in SORTIES[m][1]:
        if L := sorted(p for p in S.glob(motif) if p.is_file()): return max(L, key=lambda p: p.stat().st_size)
    return None


def lit(p):
    """points, couleurs (0-255) ou rien, triangles ou rien"""
    from plyfile import PlyData
    d = PlyData.read(str(p), mmap=False); v = d['vertex'].data; P = np.c_[v['x'], v['y'], v['z']].astype(float); n = v.dtype.names
    c = np.c_[v['red'], v['green'], v['blue']].astype(np.uint8) if {'red', 'green', 'blue'} <= set(n) else None
    f = d['face'].data if 'face' in d else (); return P, c, np.stack([np.asarray(x) for x in f[f.dtype.names[0]]]).astype(np.uint32) if len(f) else None


def pose(P, M, H=HAUTEUR):
    """droit, a l'echelle d'une tete, centre ; les points egares ne comptent pas"""
    P = P @ M.T; b, h = np.percentile(P, [.5, 99.5], axis=0); return (P - (b + h) / 2) * (H / max(h[1] - b[1], 1e-9))


def glb(P, F, c=None):
    """GLB autonome d'un maillage sans texture"""
    n = np.zeros_like(P); T = P[F]; f = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); [np.add.at(n, F[:, i], f) for i in range(3)]; n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-20)
    V = [P.astype('<f4'), n.astype('<f4'), F.astype('<u4').reshape(-1, 1)]; A = [{'bufferView': 0, 'componentType': 5126, 'count': len(P), 'type': 'VEC3', 'min': V[0].min(0).tolist(), 'max': V[0].max(0).tolist()}, {'bufferView': 1, 'componentType': 5126, 'count': len(P), 'type': 'VEC3'}, {'bufferView': 2, 'componentType': 5125, 'count': F.size, 'type': 'SCALAR'}]
    at = {'POSITION': 0, 'NORMAL': 1}; blanc = [1, 1, 1, 1] if c is not None else [.72, .72, .72, 1]
    if c is not None: V.append(np.c_[(c / 255.) ** 2.2, np.ones(len(c))].astype('<f4')); A.append({'bufferView': 3, 'componentType': 5126, 'count': len(P), 'type': 'VEC4'}); at['COLOR_0'] = 3
    from remplir_texture import ecrit_glb
    return ecrit_glb({'asset': {'version': '2.0'}, 'scene': 0, 'scenes': [{'nodes': [0]}], 'nodes': [{'mesh': 0}], 'materials': [{'pbrMetallicRoughness': {'baseColorFactor': blanc, 'metallicFactor': 0, 'roughnessFactor': .8}, 'doubleSided': True}],
                      'meshes': [{'primitives': [{'attributes': at, 'indices': 2, 'material': 0}]}], 'accessors': A, 'bufferViews': [{'buffer': 0} for _ in V]}, [x.tobytes() for x in V])


def nuage(P, c):
    v = np.empty(len(P), [('x', '<f4'), ('y', '<f4'), ('z', '<f4'), ('red', 'u1'), ('green', 'u1'), ('blue', 'u1')])
    for i, k in enumerate('xyz'): v[k] = P[:, i]
    for i, k in enumerate(('red', 'green', 'blue')): v[k] = c[:, i] if c is not None else 184
    e = ['ply', 'format binary_little_endian 1.0', f'element vertex {len(v)}', *(f'property float {k}' for k in 'xyz'), *(f'property uchar {k}' for k in ('red', 'green', 'blue')), 'end_header\n']; return '\n'.join(e).encode() + v.tobytes()


def affichage(R, m):
    """studio/<moteur>.glb ou .ply, refait seulement si la sortie a change ; None sans sortie"""
    p = trouve(R, m)
    if not p: return None
    genre, _, M = SORTIES[m]; f = Path(R) / 'studio' / (m + ('.glb' if genre == 'mesh' else '.ply')); t = f.with_suffix('.json'); cle = [p.name, p.stat().st_size, p.stat().st_mtime]
    try:
        if f.is_file() and json.loads(t.read_text(encoding='utf-8')) == cle: return f
    except (OSError, ValueError): pass
    P, c, F = lit(p); bon = np.isfinite(P).all(1)
    if not bon.any(): return None
    if genre == 'mesh':
        if F is None or not bon.all(): return None
        b = glb(pose(P, M), F, c)
    else:
        i = np.flatnonzero(bon); i = i if len(i) <= LIMITE else np.random.default_rng(0).choice(i, LIMITE, replace=False); b = nuage(pose(P[i], M, SCENES.get(m, HAUTEUR)), None if c is None else c[i])
    f.parent.mkdir(exist_ok=True); tmp = f.with_suffix('.partiel'); tmp.write_bytes(b); os.replace(tmp, f); t.write_text(json.dumps(cle), encoding='utf-8'); return f


def couches(R, nom):
    import moteurs
    L = []
    for m, (genre, _, _) in SORTIES.items():
        try: f = affichage(R, m)
        except Exception as e: print(f'sortie {m} illisible : {e}', flush=True); continue
        if f: L.append({'nom': moteurs.MOTEURS[m]['nom'], 'type': 'glb_brut' if genre == 'mesh' else 'points', 'url': f'/tetes/{nom}/studio/{f.name}?{int(f.stat().st_mtime)}'})
    return L
