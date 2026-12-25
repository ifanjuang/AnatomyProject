"""Un nuage de splats devient un mesh avec UV et texture. worker (gsplat) pour voir et cuire, venv de Pixel3DMM (Open3D) pour la surface et les UV. -I.
usage : splats_mesh.py <dossier tete> <nuage.ply> <sortie.glb> [options json]
options : {"triangles": 60000, "finesse_mm": 2, "texture": 4096, "morceau": true, "vues": 48, "uv": "continue"|"morceaux"}
1. le nuage est rendu de tous les cotes, couleur et profondeur ; 2. les profondeurs sont fondues en une surface continue (distance signee sur une grille, pas = finesse_mm, 480 cases au plus) ; les petits morceaux isoles sont retires ;
3. la surface est ramenee au nombre de triangles choisi, puis depliee ; 4. chaque point de la texture prend la couleur des vues qui le regardent de face et le voient vraiment.
La lumiere des photos reste dans la texture. La ou le nuage est vide, le mesh est ouvert. Repere : celui de la tete, en metres.
uv continue : une grille reguliere enveloppe la surface depuis l'exterieur, une seule couture, derriere ; le visage occupe la moitie de la texture. Les creux caches (dessous des cheveux) sont tendus.
uv morceaux : la surface telle quelle, decoupee en ilots, plus fidele dans les creux."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import CH
import json, math, struct, subprocess, sys, tempfile
from pathlib import Path
import numpy as np
OPT = {'triangles': 60000, 'finesse_mm': 2., 'texture': 4096, 'morceau': True, 'vues': 48, 'uv': 'continue'}


def cameras(c, r, n, cote):
    """n vues reparties autour du centre c ; matrices monde -> camera, et K. Repere de la photo : y vers le bas"""
    f = cote * 1.25; d = r * 2 * 1.25 * 1.08; E = []
    for i in range(n):
        y = -.92 + 1.5 * (i + .5) / n; a = i * math.pi * (3 - math.sqrt(5)); h = math.sqrt(1 - y * y); o = np.array([h * math.sin(a), y, -h * math.cos(a)]); z = -o; x = np.cross([0, 1., 0], z); x /= np.linalg.norm(x); R = np.stack([x, np.cross(z, x), z]); M = np.eye(4); M[:3, :3] = R; M[:3, 3] = -R @ (c + o * d); E.append(M)      # peu de vues par dessous : le buste y est coupe
    return np.stack(E), np.array([[f, 0, cote / 2], [0, f, cote / 2], [0, 0, 1.]])


def volume(Z, E, K, c, r, pas):
    """distance signee a la surface (-1 dedans, 1 dehors) sur une grille, moyenne de toutes les vues ; vu : voxels qu'au moins deux vues renseignent"""
    import torch, torch.nn.functional as tf
    n = min(480, int(2.2 * r / pas) + 1); pas = max(pas, 2.2 * r / 479); o = c - pas * (n - 1) / 2; tr = 4 * pas; S = np.zeros((n, n, n), np.float16); W = np.zeros((n, n, n), np.uint8); ax = torch.arange(n).cuda().float() * pas; Y, X = torch.meshgrid(ax + float(o[1]), ax + float(o[2]), indexing='ij'); z = [torch.from_numpy(a.astype(np.float32)).cuda()[None, None] for a in Z]; e = torch.from_numpy(E.astype(np.float32)).cuda(); t = Z.shape[1]
    for i in range(n):
        p = torch.stack([torch.full_like(Y, float(o[0]) + i * pas), Y, X], -1).reshape(-1, 3); s = torch.zeros(len(p)).cuda(); w = torch.zeros(len(p)).cuda()
        for a, m in zip(z, e):
            q = p @ m[:3, :3].T + m[:3, 3]; g = torch.stack([(q[:, 0] / q[:, 2] * K[0, 0] + K[0, 2]) / t * 2 - 1, (q[:, 1] / q[:, 2] * K[1, 1] + K[1, 2]) / t * 2 - 1], 1)[None, None]; d = tf.grid_sample(a, g, mode='nearest', align_corners=False)[0, 0, 0]; x = (d - q[:, 2]) / tr; k = (d > 0) & (x > -1); s += x.clamp(max=1) * k; w += k
        S[i] = (s / w.clamp_min(1)).reshape(n, n).cpu().numpy(); W[i] = w.clamp(max=255).byte().reshape(n, n).cpu().numpy()
    return S, W >= 2, o, pas


def enveloppe(m, o, o0, R0):
    """grille (H, L+1) posee sur la surface m : rayons de l'exterieur vers l'axe de la tete, puis lissage et rappel vers la surface"""
    import open3d as o3d; from scipy.ndimage import distance_transform_edt, median_filter
    X = (np.asarray(m.vertices) - o0) @ R0; sc = o3d.t.geometry.RaycastingScene(); sc.add_triangles(o3d.core.Tensor(X.astype(np.float32)), o3d.core.Tensor(np.asarray(m.triangles).astype(np.uint32))); n = max(24, int(math.sqrt(int(o['triangles']) / 2))); haut, bas = np.percentile(X[:, 1], [99.9, .5]); tete = X[X[:, 1] > haut - .2]; c = np.array([np.median(tete[:, 0]), haut - .11, (np.percentile(tete[:, 2], 2) + np.percentile(tete[:, 2], 98)) / 2])
    u = np.linspace(0, 1, n, endpoint=False); a = 2 * np.pi * (u - .5) + .5 * np.sin(2 * np.pi * u) * 1.; v = np.linspace(0, 1, n); L = .11 * np.pi / 2; T = L + c[1] - bas; s = v * T; e = np.where(s < L, np.pi / 2 - s / .11, 0.); e[0] = np.pi / 2 - .02; y = np.where(s < L, c[1], c[1] - (s - L))
    d = np.stack([np.cos(e)[:, None] * np.sin(a), np.repeat(np.sin(e)[:, None], n, 1), np.cos(e)[:, None] * np.cos(a)], -1); C = np.stack([np.full_like(d[..., 0], c[0]), np.repeat(y[:, None], n, 1), np.full_like(d[..., 0], c[2])], -1)
    t = sc.cast_rays(o3d.core.Tensor(np.concatenate([C + d, -d], -1).astype(np.float32)))['t_hit'].numpy(); r = 1 - t; k = np.isfinite(t) & (r > .02); q = np.tile(k, (1, 3)); i = distance_transform_edt(~q, return_distances=False, return_indices=True); r = np.tile(np.where(k, r, 0), (1, 3))[i[0], i[1]][:, n:2 * n]; r = median_filter(np.pad(np.pad(r, ((0, 0), (4, 4)), 'wrap'), ((4, 4), (0, 0)), 'edge'), 5)[4:-4, 4:-4]; P = C + d * r[..., None]
    for j in range(60):
        Q = np.concatenate([P[:1], P, P[-1:]]); lap = (Q[:-2] + Q[2:] + np.roll(P, 1, 1) + np.roll(P, -1, 1)) / 4; lap[-1] = (np.roll(P, 1, 1) + np.roll(P, -1, 1))[-1] / 2; lap[0] = lap[0].mean(0); P = P + (.6 if j < 45 else .25) * (lap - P); g = sc.compute_closest_points(o3d.core.Tensor(P.astype(np.float32)))['points'].numpy(); P = P + (.9 if j < 59 else 1.) * (g - P)
    P = np.concatenate([P, P[:, :1]], 1); N = np.cross(np.gradient(P, axis=1), np.gradient(P, axis=0)); w = N[:, [0, -1]] * 0 + np.cross((np.roll(P[:, :-1], -1, 1) - np.roll(P[:, :-1], 1, 1)), np.gradient(P[:, :-1], axis=0))[:, :1]; N[:, [0, -1]] = w; N /= np.linalg.norm(N, axis=-1, keepdims=True) + 1e-12
    if (N * np.concatenate([d, d[:, :1]], 1)).sum(-1).mean() < 0: N = -N
    return P @ R0.T + o0, N @ R0.T


def etale(G, s):
    """champ de la grille -> chaque texel, bilineaire"""
    import cv2; h, l = G.shape[:2]; x, y = np.meshgrid((np.arange(s) + .5) / s * (l - 1), (np.arange(s) + .5) / s * (h - 1)); return cv2.remap(G.astype(np.float32), x.astype(np.float32), y.astype(np.float32), cv2.INTER_LINEAR)


def surface(j):
    """dans le venv Open3D : profondeurs -> mesh deplie, position et normale de chaque texel"""
    import open3d as o3d; from skimage.measure import marching_cubes; D = np.load(j['vues']); o = j['o']; v = float(D['pas']); P, F, _, _ = marching_cubes(D['t'].astype(np.float32), 0., mask=D['vu'], allow_degenerate=False)
    m = o3d.geometry.TriangleMesh(o3d.utility.Vector3dVector((P * v + D['o']).astype(np.float64)), o3d.utility.Vector3iVector(F.astype(np.int32))); m.merge_close_vertices(v / 100); m.remove_degenerate_triangles()
    if not len(m.triangles): sys.exit('aucune surface trouvee')
    g, nb, _ = m.cluster_connected_triangles(); g, nb = np.asarray(g), np.asarray(nb); garde = nb == nb.max() if o['morceau'] else nb > .002 * nb.sum(); m.remove_triangles_by_mask(~garde[g]); m.remove_unreferenced_vertices(); plein = len(m.triangles)
    if o['uv'] == 'continue': P, N = enveloppe(m.filter_smooth_taubin(6), o, D['o0'], D['R0']); np.savez(j['sortie'], P=P, N=N, infos=[plein, int(garde.sum()), len(nb)]); return
    m = m.filter_smooth_taubin(6); m = m.simplify_quadric_decimation(int(o['triangles'])) if plein > o['triangles'] else m
    m.remove_degenerate_triangles(); m.remove_duplicated_triangles(); m.remove_non_manifold_edges()
    for _ in range(20):      # le depliage refuse un sommet partage par deux nappes
        x = np.asarray(m.get_non_manifold_vertices())
        if not len(x): break
        m.remove_vertices_by_index(x); m.remove_non_manifold_edges()
    m.remove_unreferenced_vertices(); m.compute_vertex_normals(); V, N, F = np.asarray(m.vertices), np.asarray(m.vertex_normals), np.asarray(m.triangles)
    t = o3d.t.geometry.TriangleMesh.from_legacy(m); s = int(o['texture']); t.compute_uvatlas(size=s, gutter=4., max_stretch=.25); b = t.bake_vertex_attr_textures(s, {'positions', 'normals'}, margin=0, fill=float('nan'), update_material=False)
    np.savez(j['sortie'], V=V, N=N, F=F, uv=t.triangle['texture_uvs'].numpy(), pos=b['positions'].numpy(), nor=b['normals'].numpy(), infos=[plein, int(garde.sum()), len(nb)])


def ecrit_glb(f, V, N, UV, F, jpg, nom):
    """GLB minimal : un mesh, une texture ; matiere mate"""
    P = [np.asarray(V, '<f4').tobytes(), np.asarray(N, '<f4').tobytes(), np.asarray(UV, '<f4').tobytes(), np.asarray(F, '<u4').tobytes(), jpg]; P = [p + b'\0' * (-len(p) % 4) for p in P]; L, d = [], 0
    for p in P: L.append({'buffer': 0, 'byteOffset': d, 'byteLength': len(p)}); d += len(p)
    acc = lambda b, n, t, c=5126, **k: {'bufferView': b, 'componentType': c, 'count': n, 'type': t, **k}
    J = {'asset': {'version': '2.0'}, 'scene': 0, 'scenes': [{'nodes': [0]}], 'nodes': [{'mesh': 0, 'name': nom}], 'buffers': [{'byteLength': d}], 'bufferViews': L, 'accessors': [acc(0, len(V), 'VEC3', min=np.min(V, 0).tolist(), max=np.max(V, 0).tolist()), acc(1, len(V), 'VEC3'), acc(2, len(V), 'VEC2'), acc(3, 3 * len(F), 'SCALAR', 5125)],
         'meshes': [{'primitives': [{'attributes': {'POSITION': 0, 'NORMAL': 1, 'TEXCOORD_0': 2}, 'indices': 3, 'material': 0}]}], 'materials': [{'pbrMetallicRoughness': {'baseColorTexture': {'index': 0}, 'metallicFactor': 0, 'roughnessFactor': .8}, 'doubleSided': True}], 'textures': [{'source': 0, 'sampler': 0}], 'samplers': [{'magFilter': 9729, 'minFilter': 9987}], 'images': [{'bufferView': 4, 'mimeType': 'image/jpeg'}]}
    j = json.dumps(J, separators=(',', ':')).encode(); j += b' ' * (-len(j) % 4); Path(f).write_bytes(struct.pack('<4sII', b'glTF', 2, 28 + len(j) + d) + struct.pack('<I4s', len(j), b'JSON') + j + struct.pack('<I4s', d, b'BIN\0') + b''.join(P))


def soude(V, N, F, uv):
    """un sommet par couple (sommet, uv) : les coutures seules sont dedoublees"""
    k = np.concatenate([F.reshape(-1, 1).astype(np.int64), np.rint(uv.reshape(-1, 2) * (1 << 20)).astype(np.int64)], 1); _, i, r = np.unique(k, axis=0, return_index=True, return_inverse=True); s = F.reshape(-1)[i]; return V[s], N[s], uv.reshape(-1, 2)[i], r.reshape(-1, 3)


def cuit(pos, nor, vues, E, K, z, tol):
    """couleur de chaque texel : moyenne des vues, poids fort pour celles qui le regardent de face ; cachees, elles ne comptent pas"""
    import torch, torch.nn.functional as tf
    ok = np.isfinite(pos).all(-1); X = torch.from_numpy(pos[ok].astype(np.float32)).cuda(); Nn = tf.normalize(torch.from_numpy(nor[ok].astype(np.float32)).cuda(), dim=1); C = torch.zeros(len(X), 3).cuda(); P = torch.zeros(len(X)).cuda()
    for v, e, d in zip(vues, E, z):
        e = torch.from_numpy(e.astype(np.float32)).cuda(); Y = X @ e[:3, :3].T + e[:3, 3]; n = Nn @ e[:3, :3].T; q = Y[:, :2] / Y[:, 2:]; g = torch.stack([(q[:, 0] * K[0, 0] + K[0, 2]) / d.shape[0] * 2 - 1, (q[:, 1] * K[1, 1] + K[1, 2]) / d.shape[0] * 2 - 1], 1)[None, None]
        zz = tf.grid_sample(torch.from_numpy(d.astype(np.float32)).cuda()[None, None], g, mode='nearest', align_corners=False)[0, 0, 0]; c = tf.grid_sample(torch.from_numpy(v).cuda().float().permute(2, 0, 1)[None], g, mode='bicubic', align_corners=False)[0, :, 0].T; w = (-(n * tf.normalize(Y, dim=1)).sum(1)).clamp(0, 1) ** 6 * ((zz > 0) & ((zz - Y[:, 2]).abs() < tol)); C += c * w[:, None]; P += w
    vu = (P > 1e-4).cpu().numpy(); I = np.zeros(pos.shape, np.float32); m = np.zeros(ok.shape, bool); y, x = np.nonzero(ok); I[y[vu], x[vu]] = (C / P.clamp_min(1e-6)[:, None]).cpu().numpy()[vu]; m[y[vu], x[vu]] = True
    from scipy.ndimage import distance_transform_edt; i = distance_transform_edt(~m, return_distances=False, return_indices=True); return np.clip(I[i[0], i[1]], 0, 255).astype(np.uint8), float(vu.mean())      # hors ilots et texels jamais vus : couleur du plus proche


def principal(R, nuage, sortie, o):
    import gsplat_env, torch, cv2; from gsplat import rasterization; from splats_fusion import lit; from studio_serveur import repere
    o = {**OPT, **o}; N = lit(nuage); k = N['o'] > .3; c = np.median(N['P'][k], 0); r = float(np.percentile(np.linalg.norm(N['P'][k] - c, axis=1), 98)); cote = 1536; E, K = cameras(c, r, int(o['vues']), cote); t = lambda x: torch.from_numpy(np.asarray(x, np.float32)).cuda(); G = [t(N[x]) for x in 'Pqsoc']; I, Z = [], []
    with torch.no_grad():
        for e in E:
            x, a, _ = rasterization(*G[:3], 1 - (1 - G[3].clamp(0, .999)) ** 8, *G[4:], t(e)[None], t(K)[None], cote, cote, near_plane=.01, packed=False, render_mode='RGB+ED'); a = a[0, ..., 0]; Z.append((x[0, ..., 3] * (a > .85)).cpu().numpy())      # splats plus opaques pour la profondeur : sinon elle traverse les cheveux et creuse la nuque
            m = min(4096, max(cote, int(o['texture']) // 2)); x, a, _ = rasterization(*G, t(e)[None], t(K * [[m / cote], [m / cote], [1]])[None], m, m, near_plane=.01, packed=False); I.append((x[0] / a[0].clamp_min(.05)).clamp(0, 1).mul(255).byte().cpu().numpy())      # couleur plus fine que la profondeur : la texture ne vaut que ce que valent ces vues
    cam = next(R.glob('travail/9F-bake-uv-*')); pr = json.loads((cam / 'forme.json').read_text(encoding='utf-8'))['principale']; o0, R0 = repere(np.load(cam / pr / 'cam_tete.npz')['Xc'].astype(np.float64))
    del G; torch.cuda.empty_cache(); Z = np.stack(Z); d = np.abs(np.diff(Z, axis=1, prepend=Z[:, :1])) + np.abs(np.diff(Z, axis=2, prepend=Z[:, :, :1])); Z[d > .02] = 0      # bords flottants entre deux plans
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp); S, vus, og, pas = volume(Z, E, K, c, r, o['finesse_mm'] / 1000); np.savez(tmp / 'v.npz', t=S, vu=vus, o=og, pas=pas, o0=o0, R0=R0); (tmp / 'j.json').write_text(json.dumps({'vues': str(tmp / 'v.npz'), 'sortie': str(tmp / 'm.npz'), 'o': o}))
        q = subprocess.run([CH['P3D_PYTHON'], '-I', '-X', 'utf8', __file__, 'surface', str(tmp / 'j.json')], capture_output=True, text=True, encoding='utf-8', errors='replace')
        if q.returncode or not (tmp / 'm.npz').is_file(): raise ValueError('surface impossible : ' + ' | '.join((q.stdout + q.stderr).strip().splitlines()[-3:])[-300:])
        M = dict(np.load(tmp / 'm.npz'))
    if o['uv'] == 'continue':
        h, l = M['P'].shape[:2]; M['pos'], M['nor'] = etale(M['P'], int(o['texture'])), etale(M['N'], int(o['texture'])); a = (np.arange(h - 1)[:, None] * l + np.arange(l - 1)).reshape(-1); F = np.concatenate([np.stack([a, a + l, a + 1], 1), np.stack([a + 1, a + l, a + l + 1], 1)]); x, y = np.meshgrid(np.linspace(0, 1, l), np.linspace(0, 1, h)); V, n, uv = M['P'].reshape(-1, 3), M['N'].reshape(-1, 3), np.stack([x, y], -1).reshape(-1, 2)
        if (np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]) * n[F[:, 0]]).sum() < 0: F = F[:, ::-1]
    T, vu = cuit(M['pos'], M['nor'], I, E, K, Z, 3 * o['finesse_mm'] / 1000 + .002)
    if o['uv'] != 'continue': V, n, uv, F = soude(M['V'], M['N'], M['F'], M['uv']); uv = np.stack([uv[:, 0], 1 - uv[:, 1]], 1)
    V, n = (V - o0) @ R0, n @ R0
    if np.linalg.det(R0) < 0: F = F[:, ::-1]
    jpg = cv2.imencode('.jpg', T[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, 95])[1].tobytes(); ecrit_glb(sortie, V, n, uv, F, jpg, Path(sortie).stem); p, _, nb = M['infos']; st = {'triangles': len(F), 'triangles_avant': int(p), 'morceaux_trouves': int(nb), 'texture': int(o['texture']), 'texture_vue': round(vu, 3)}; Path(sortie).with_suffix('.json').write_text(json.dumps(st)); print('OK mesh', json.dumps(st)); return st


if __name__ == '__main__':
    if sys.argv[1] == 'surface': surface(json.loads(Path(sys.argv[2]).read_text())); sys.exit()
    try: principal(Path(sys.argv[1]), sys.argv[2], sys.argv[3], json.loads(sys.argv[4]) if len(sys.argv) > 4 else {})
    except ValueError as e: sys.exit(f'Mesh : {e}')
