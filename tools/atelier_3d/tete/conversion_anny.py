"""Convertit la personne (tete issue des photos) vers la topologie Anny, avec squelette et texture. worker.

usage : conversion_anny.py <dossier tete> <reglages.json>      (curseurs Anny et « expression » du studio)

1. corps Anny regle par les curseurs, avec yeux, retouches du visage et squelette (anny_corps.py, venv Anny) ;
2. la tete Anny de reference (sans retouche) est recalee sur la tete de la personne (head_body/daz_morph.py) ;
3. le deplacement obtenu est ajoute au corps retouche : les curseurs n'effacent pas la ressemblance ;
4. les articulations suivent ; la texture de la tete passe sur les UV d'Anny (head_body/texture_transfer.py).
Ecrit <tete>/conversion/ : personne_anny.glb (avec squelette), .obj, albedo.png, conversion.json.
Avec un gabarit MetaHuman (conversion_mhc.py), ajoute mhc_corps, mhc_tete et la texture du visage sur ses UV.
La forme du corps vient des curseurs, pas des photos ; l'IK se regle dans Unreal ou Blender.
"""
import json, struct, subprocess, sys, zipfile
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import sparse
from scipy.sparse.csgraph import connected_components
from scipy.sparse.linalg import splu
from scipy.spatial.transform import Rotation

T = Path(__file__).parent; sys.path.insert(0, str(T)); sys.path.insert(0, str(T.parents[1] / 'head_body'))
import texture_transfer
from daz_morph import closest_on_triangles, place
from neck_join import laplacian, vertex_normals
from scipy.spatial import cKDTree


def reperes(V, yeux):
    """dix points communs a deux tetes debout (y haut, z avant), trouves par la geometrie ; yeux : (gauche, droit)"""
    og, od = yeux; o = (og + od) / 2; k = np.linalg.norm(og - od) / .063; x, y, z = V.T
    def choisit(zone, cle):
        if not zone.any(): raise ValueError('repère du visage introuvable : tête incomplète ?')
        i = np.flatnonzero(zone); return V[i[np.argmax(cle[i])]]
    milieu = np.abs(x) < .012 * k
    nez = choisit(milieu & (y > o[1] - .06 * k) & (y < o[1] - .015 * k), z)
    bouche = choisit(milieu & (np.abs(y - (o[1] - .07 * k)) < .015 * k), z)
    bas = milieu & (y < o[1] - .085 * k) & (y > o[1] - .15 * k)       # menton : bas de l'avant, mesure depuis le menton lui-meme (il peut etre loin derriere le nez)
    if not bas.any(): raise ValueError('repère du visage introuvable : tête incomplète ?')
    menton = choisit(bas & (z > min(nez[2] - .035 * k, z[bas].max() - .022 * k)), -y)
    oreilles = (y > o[1] - .04 * k) & (y < o[1] + .02 * k) & (z < o[2] - .05 * k)
    return np.array([og, od, nez, bouche, menton, choisit(milieu, y), choisit(milieu & (y > o[1] - .02 * k), -z), choisit(oreilles, x), choisit(oreilles, -x)])


def distances(points, V, F, voisins=24):
    """distance de chaque point a la surface (V, F)"""
    c = V[F]; near = cKDTree(c.mean(1)).query(points, k=min(voisins, len(F)))[1].reshape(len(points), -1)
    return closest_on_triangles(points[:, None], c[near])[1].min(1)


def descendants(noms, parents, racine):
    ids = {noms.index(racine)}
    for i, p in enumerate(parents):                       # les parents precedent leurs enfants
        if p in ids: ids.add(i)
    return ids


def composantes(F, n):
    e = F[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)
    return connected_components(sparse.coo_matrix((np.ones(len(e)), (e[:, 0], e[:, 1])), shape=(n, n)), directed=False)[1]


def suivre_os(parents, W, I, dV, impose=None):
    """deplacement de chaque articulation : moyenne de ceux des sommets, ponderee par les poids ; un os sans sommet
    suit son parent ; impose : {os : deplacement} connu (les yeux)."""
    d = np.zeros((len(parents), 3))
    for i, p in enumerate(parents):
        w = np.where(I == i, W, 0).sum(1)
        if impose and i in impose: d[i] = impose[i]
        elif w.sum() > 1e-6: d[i] = w @ dV / w.sum()
        elif p >= 0: d[i] = d[p]
    return d


def recale(tete, z, rapproche=.005):
    """tete : dict V (repere tete, metres), F, yeux (indices des sommets du globe gauche, du droit).
    z : corps_anny.npz avec squelette. Rend les sommets convertis, le decalage de chaque os et les mesures."""
    V, Vref, F = z['V'].copy(), z['Vref'], z['T']; noms = [str(x) for x in z['os']]; W, I = z['poids'], z['indices']; n = len(V)
    part = lambda ids: np.where(np.isin(I, list(ids)), W, 0).sum(1) / np.maximum(W.sum(1), 1e-9)
    yeux_os = [noms.index('eye.L'), noms.index('eye.R')]; comp = composantes(F, n); peau_c = np.bincount(comp).argmax()
    peau = comp == peau_c; tete_a = peau & (part(descendants(noms, z['parents'], 'head')) > .5)
    globes = [np.flatnonzero(~peau & (part([i]) > .5)) for i in yeux_os]
    cible = tete['V'] + z['origine']; yc = [cible[i].mean(0) for i in tete['yeux']]
    peau_t = tete['F'][~np.isin(tete['F'], np.concatenate(tete['yeux'])).any(1)]
    idx = np.flatnonzero(tete_a); num = np.full(n, -1); num[idx] = np.arange(len(idx)); Fa = num[F[tete_a[F].all(1)]]
    util = np.unique(peau_t); numt = np.full(len(cible), -1); numt[util] = np.arange(len(util)); Ct, Ft = cible[util], numt[peau_t]
    if (np.cross(Ct[Ft][:, 1] - Ct[Ft][:, 0], Ct[Ft][:, 2] - Ct[Ft][:, 0]) * (Ct[Ft].mean(1) - Ct.mean(0))).sum(1).mean() < 0: Ft = Ft[:, ::-1]
    pts = (reperes(Vref[idx], [Vref[g].mean(0) for g in globes]), reperes(Ct, yc))
    colle = place(Vref[idx], Ct, faces=(Fa, Ft), points=pts)[0]
    # on garde les sommets arrives sur la surface ; cavites, cou et crane sans vis-a-vis suivent leurs voisins
    fiable = distances(colle, Ct, Ft) < rapproche
    D = np.zeros((n, 3)); D[idx[fiable]] = colle[fiable] - Vref[idx[fiable]]
    cou = part([i for i, nom in enumerate(noms) if nom.startswith('neck')]) > .2
    libres = np.zeros(n, bool); libres[idx[~fiable]] = True; libres |= peau & cou & ~tete_a
    tenus = sparse.diags((~libres) * 1e4 + 1e-9)
    D = np.where(libres[:, None], splu((tenus + laplacian(F, n)).tocsc()).solve(tenus @ D), D)
    res = V + D
    for g, o, ct in zip(globes, yc, tete['yeux']):          # yeux : deplaces en bloc, a la taille de ceux de la personne
        c = Vref[g].mean(0); k = np.median(np.linalg.norm(cible[ct] - o, axis=1)) / np.median(np.linalg.norm(Vref[g] - c, axis=1))
        res[g] = o + k * (V[g] - c)
    autres = ~peau; autres[np.concatenate(globes)] = False                        # langue
    for c_ in np.unique(comp[autres]):
        v = comp == c_; proches = cKDTree(Vref[v]).query(Vref[idx])[0] < .03
        if proches.any(): res[v] = V[v] + D[idx[proches]].mean(0)
    yeux_d = {i: yc[k] - Vref[globes[k]].mean(0) for k, i in enumerate(yeux_os)}
    os_d = suivre_os(z['parents'], W, I, res - V, yeux_d)
    visage = (pts[1][4][1] - .01 < Ct[:, 1]) & (Ct[:, 1] < pts[1][5][1] - .03) & (Ct[:, 2] > (yc[0][2] + yc[1][2]) / 2 - .04)
    ecart = distances(Ct[visage], res[idx], Fa)                  # visage seul : le col et le buste n'ont pas de vis-a-vis
    mesures = {'ecart_median_mm': round(float(np.median(ecart)) * 1000, 2), 'ecart_95_mm': round(float(np.quantile(ecart, .95)) * 1000, 2),
               'sommets_tete_poses': round(float(fiable.mean()), 3), 'sommets': n, 'os': len(noms)}
    return res, os_d, mesures, tete_a


def glb_rig(chemin, V, F, UVt, M, parents, noms, poids, indices, image):
    """GLB avec squelette : quatre influences par sommet (les plus fortes), pose au repos = pose de liaison"""
    paire, inv = np.unique(np.c_[F.reshape(-1), np.round(UVt.reshape(-1, 2) * 1e5)], axis=0, return_inverse=True)
    i, uv, Fi = paire[:, 0].astype(int), paire[:, 1:] / 1e5, inv.reshape(-1, 3)
    ordre = np.argsort(-poids, axis=1)[:, :4]; w4 = np.take_along_axis(poids, ordre, 1); j4 = np.take_along_axis(indices, ordre, 1)
    perdu = 1 - w4.sum(1) / np.maximum(poids.sum(1), 1e-9); w4 = w4 / np.maximum(w4.sum(1, keepdims=True), 1e-9); j4 = np.where(w4 > 0, j4, 0)
    N = vertex_normals(V, F)
    blocs, vues, acc = [], [], []
    def ajoute(donnees, cible=None):
        deb = sum(map(len, blocs)); blocs.append(donnees + b'\0' * (-len(donnees) % 4))
        vues.append({'buffer': 0, 'byteOffset': deb, 'byteLength': len(donnees), **({'target': cible} if cible else {})}); return len(vues) - 1
    def tableau(a, typ, dtype, code, cible=34962, bornes=False):
        a = np.ascontiguousarray(a, dtype)
        acc.append({'bufferView': ajoute(a.tobytes(), cible), 'componentType': code, 'count': len(a), 'type': typ, **({'min': a.min(0).tolist(), 'max': a.max(0).tolist()} if bornes else {})}); return len(acc) - 1
    attributs = {'POSITION': tableau(V[i], 'VEC3', '<f4', 5126, bornes=True), 'NORMAL': tableau(N[i], 'VEC3', '<f4', 5126),
                 'TEXCOORD_0': tableau(np.c_[uv[:, 0], 1 - uv[:, 1]], 'VEC2', '<f4', 5126), 'JOINTS_0': tableau(j4[i], 'VEC4', '<u2', 5123), 'WEIGHTS_0': tableau(w4[i], 'VEC4', '<f4', 5126)}
    ind = tableau(Fi.reshape(-1), 'SCALAR', '<u4', 5125, 34963)
    ibm = tableau(np.linalg.inv(M).transpose(0, 2, 1).reshape(-1, 16), 'MAT4', '<f4', 5126, None)     # par colonnes
    noeuds = []
    for k, (p, nom) in enumerate(zip(parents, noms)):
        L = M[k] if p < 0 else np.linalg.inv(M[p]) @ M[k]
        enfants = [int(c) for c, q in enumerate(parents) if q == k]
        noeuds.append({'name': nom, 'translation': L[:3, 3].tolist(), 'rotation': Rotation.from_matrix(L[:3, :3]).as_quat().tolist(), **({'children': enfants} if enfants else {})})
    racines = [int(k) for k, p in enumerate(parents) if p < 0]; noeuds.append({'name': 'personne', 'mesh': 0, 'skin': 0})
    img = ajoute(Path(image).read_bytes())
    g = {'asset': {'version': '2.0', 'generator': 'conversion_anny.py'}, 'scene': 0, 'scenes': [{'nodes': [len(noeuds) - 1, *racines]}], 'nodes': noeuds,
         'meshes': [{'primitives': [{'attributes': attributs, 'indices': ind, 'material': 0}]}], 'skins': [{'joints': list(range(len(noms))), 'inverseBindMatrices': ibm, 'skeleton': racines[0]}],
         'materials': [{'name': 'peau', 'pbrMetallicRoughness': {'baseColorTexture': {'index': 0}, 'metallicFactor': 0, 'roughnessFactor': .6}}],
         'images': [{'bufferView': img, 'mimeType': 'image/png'}], 'textures': [{'source': 0}], 'accessors': acc, 'bufferViews': vues, 'buffers': [{'byteLength': sum(map(len, blocs))}]}
    j = json.dumps(g).encode(); j += b' ' * (-len(j) % 4); b = b''.join(blocs)
    Path(chemin).write_bytes(struct.pack('<III', 0x46546C67, 2, 28 + len(j) + len(b)) + struct.pack('<II', len(j), 0x4E4F534A) + j + struct.pack('<II', len(b), 0x004E4942) + b)
    return float(perdu.max())


def obj(chemin, V, F, UVt):
    lignes = [f'v {x:.6f} {y:.6f} {z:.6f}' for x, y, z in V] + [f'vt {u:.6f} {v:.6f}' for u, v in UVt.reshape(-1, 2)]
    lignes += [f'f {a + 1}/{3 * i + 1} {b + 1}/{3 * i + 2} {c + 1}/{3 * i + 3}' for i, (a, b, c) in enumerate(F)]
    Path(chemin).write_text('\n'.join(lignes) + '\n', encoding='utf-8')


def glb_statique(chemin, V, F, UVt, nom):
    """GLB sans squelette ni texture ; les sommets ne sont doubles qu'aux coutures d'UV"""
    paire, inv = np.unique(np.c_[F.reshape(-1), np.round(UVt.reshape(-1, 2) * 1e5)], axis=0, return_inverse=True)
    i, uv = paire[:, 0].astype(int), paire[:, 1:] / 1e5
    tab = [(np.ascontiguousarray(V[i], '<f4'), 'VEC3', 5126, 34962), (np.ascontiguousarray(vertex_normals(V, F)[i], '<f4'), 'VEC3', 5126, 34962),
           (np.ascontiguousarray(np.c_[uv[:, 0], 1 - uv[:, 1]], '<f4'), 'VEC2', 5126, 34962), (np.ascontiguousarray(inv.reshape(-1), '<u4'), 'SCALAR', 5125, 34963)]
    acc, vues, deb = [], [], 0
    for k, (a, typ, code, cible) in enumerate(tab):
        acc.append({'bufferView': k, 'componentType': code, 'count': len(a), 'type': typ, **({'min': a.min(0).tolist(), 'max': a.max(0).tolist()} if not k else {})})
        vues.append({'buffer': 0, 'byteOffset': deb, 'byteLength': a.nbytes, 'target': cible}); deb += a.nbytes
    g = {'asset': {'version': '2.0', 'generator': 'conversion_mhc.py'}, 'scene': 0, 'scenes': [{'nodes': [0]}], 'nodes': [{'name': nom, 'mesh': 0}],
         'meshes': [{'name': nom, 'primitives': [{'attributes': {'POSITION': 0, 'NORMAL': 1, 'TEXCOORD_0': 2}, 'indices': 3}]}], 'accessors': acc, 'bufferViews': vues, 'buffers': [{'byteLength': deb}]}
    j = json.dumps(g).encode(); j += b' ' * (-len(j) % 4); b = b''.join(a.tobytes() for a, *_ in tab)
    Path(chemin).write_bytes(struct.pack('<III', 0x46546C67, 2, 28 + len(j) + len(b)) + struct.pack('<II', len(j), 0x4E4F534A) + j + struct.pack('<II', len(b), 0x004E4942) + b)


NOTE = """Personnage converti ({os} os)

personne_anny.glb   maillage, squelette, poids, texture de couleur. Metres, y en haut, pose en A.
personne_anny.obj   meme forme sans squelette.
albedo.png          couleur seule. La tete vient des photos ; le corps est un mannequin gris uni.
conversion.json     ecarts mesures entre la tete des photos et la tete convertie.
{mhc}
Unreal : importer le GLB (ou passer par Blender pour un FBX). Non verifie dans Unreal.
Ni cheveux, ni cils, ni cartes de relief ou de rugosite, ni IK.
"""


NOTE_MHC = """
MetaHuman (UE 5.9) : mhc_corps.glb et mhc_tete.glb ont la topologie du gabarit fourni (memes sommets, memes UV).
Dans MetaHuman Creator : importer les GLB en maillages statiques, outil « From Template », les choisir comme Body Mesh
et Head Mesh, cocher « Match Vertices by UVs ». mhc_tete_albedo.png : couleur du visage sur les UV de la tete.
Le gabarit est un fichier Epic : ne pas diffuser ces fichiers hors des conditions MetaHuman.
"""


def sorties_mhc(tete_res, S, taille):
    """tete_res : la peau et les reperes de la personne convertie. Rend les mesures, ou None sans gabarit."""
    import conversion_mhc
    if not conversion_mhc.fichiers(): return None
    m = conversion_mhc.exporte(tete_res, S)
    if 'tete' in m:
        Image.new('RGB', (64, 64), (168, 160, 152)).save(S / 'fond.png')
        texture_transfer.main([str(S / 'personne_anny.obj'), str(S / 'mhc_tete.obj'), '--carte', str(S / 'albedo.png'), str(S / 'mhc_tete_albedo.png'), str(S / 'fond.png'), '--taille', str(taille)])
        (S / 'fond.png').unlink(); (S / 'mhc_tete_albedo.masque.png').unlink(missing_ok=True)
    return m


def archive(dossier, os_):
    D = Path(dossier)
    with zipfile.ZipFile(D / 'personne_anny.zip', 'w', zipfile.ZIP_DEFLATED) as z:
        mhc = sorted(f.name for f in D.glob('mhc_*'))
        for f in ('personne_anny.glb', 'personne_anny.obj', 'albedo.png', 'conversion.json', *mhc): z.write(D / f, f)
        z.writestr('LISEZMOI.txt', NOTE.format(os=os_, mhc=NOTE_MHC if mhc else ''))


def convertir(tete, npz, sortie, taille=2048, personne=None):
    """tete : V, F, UV (coins des triangles), yeux, albedo (chemin). personne : son dossier, pour la proportion tete-corps"""
    z = dict(np.load(npz)); k = 1.
    if personne is not None:                                     # corps mis a la taille de la tete, puis l'ensemble ramene a la taille demandee
        import anny_corps, raccord_cou
        F, m = anny_corps.tete_du_corps(z); z['V'] = raccord_cou.buste_uni(z['V'], F); k, _ = raccord_cou.facteur(personne, tete, z['V'], m, list(z['yeux']))
        for n in ('V', 'Vref', 'origine', 'yeux', 'cou'): z[n] = z[n] * k
        for n in ('M', 'exp_M'):
            if n in z: z[n] = z[n].copy(); z[n][:, :3, 3] *= k
    res, os_d, mesures, _ = recale(tete, z)
    S = Path(sortie); S.mkdir(parents=True, exist_ok=True)
    for f in ('albedo.png', 'albedo.masque.png', 'source.obj', 'fond.png', *(x.name for x in S.glob('mhc_*'))): (S / f).unlink(missing_ok=True)
    obj(S / 'source.obj', tete['V'] + z['origine'], tete['F'], tete['UV']); obj(S / 'personne_anny.obj', res, z['T'], z['UVt'])
    Image.new('RGB', (64, 64), (168, 160, 152)).save(S / 'fond.png')          # corps : gris opaque, comme les autres corps de l'atelier
    texture_transfer.main([str(S / 'source.obj'), str(S / 'personne_anny.obj'), '--carte', str(tete['albedo']), str(S / 'albedo.png'), str(S / 'fond.png'), '--taille', str(taille)])
    for f in ('source.obj', 'fond.png'): (S / f).unlink()
    sol = np.array([0, res[np.unique(z['T']), 1].min(), 0])
    sq = {k: z[k] for k in ('M', 'parents', 'os', 'poids', 'indices')}
    os_personne = z['M'][:, :3, 3] + os_d                        # squelette d'Anny, quel que soit celui exporte
    if 'exp_M' in z:                                             # autre squelette choisi : ses os suivent la meme forme
        sq = {k: z['exp_' + k] for k in sq}; os_d = suivre_os(sq['parents'], sq['poids'], sq['indices'], res - z['V']); mesures['os'] = len(sq['os'])
    M = sq['M'].copy(); M[:, :3, 3] = (M[:, :3, 3] + os_d - sol) / k; res, sol, os_personne = res / k, sol / k, os_personne / k; mesures['echelle_tete'] = round(1 / k, 3)
    obj(S / 'personne_anny.obj', res - sol, z['T'], z['UVt'])
    mesures['poids_perdu_max'] = round(glb_rig(S / 'personne_anny.glb', res - sol, z['T'], z['UVt'], M, sq['parents'], [str(x) for x in sq['os']], sq['poids'], sq['indices'], S / 'albedo.png'), 3)
    mesures['hauteur_cm'] = round(float((res - sol)[:, 1].max()) * 100, 1)
    try:
        mhc = sorties_mhc(cible_mhc(z, res - sol, os_personne - sol), S, taille)
        if mhc: mesures['metahuman'] = mhc
    except Exception as e:                                       # gabarit illisible ou refuse : le personnage Anny reste livre
        for f in S.glob('mhc_*'): f.unlink()
        mesures['metahuman_erreur'] = str(e) if isinstance(e, ValueError) else f'{type(e).__name__}: {e}'
    (S / 'conversion.json').write_text(json.dumps(mesures, indent=1), encoding='utf-8')
    archive(S, len(sq['os']))
    return mesures


def cible_mhc(z, V, os_):
    """la personne convertie comme cible du gabarit MetaHuman : peau, yeux (centre, rayon), articulations"""
    noms = [str(x) for x in z['os']]; comp = composantes(z['T'], len(V)); peau = comp == np.bincount(comp).argmax(); yeux = []
    for n in ('eye.L', 'eye.R'):
        g = ~peau & (np.where(z['indices'] == noms.index(n), z['poids'], 0).sum(1) / np.maximum(z['poids'].sum(1), 1e-9) > .5)
        o = V[g].mean(0); yeux.append((o, float(np.median(np.linalg.norm(V[g] - o, axis=1)))))
    num = np.cumsum(peau) - 1
    return {'V': V[peau], 'F': num[z['T'][peau[z['T']].all(1)]], 'yeux': yeux, 'articulations': {n: os_[i] for i, n in enumerate(noms)}}


def lire_tete(R, poids=None):
    """la tete de la personne, dans le repere de l'atelier, avec les curseurs de forme du studio"""
    import chemins, zones
    from flame_outils import idx
    from studio_serveur import repere
    raw = next(R.glob('travail/9F-bake-uv-*')); pr = json.loads((raw / 'forme.json').read_text(encoding='utf-8'))['principale']
    c = raw / pr / 'cam_tete_repos.npz'; c = c if c.exists() else raw / pr / 'cam_tete.npz'      # au repos, comme le studio : cils, paupieres et larmes sont poses sur cette forme
    X = np.load(c)['Xc'].astype(np.float64); o0, R0 = repere(X); D = np.load(chemins.CH['FLAME_ASSETS'])
    DZ = zones.decalage(R, poids); V = (X - o0) @ R0 + (0 if DZ is None else DZ)
    albedo = next((p for p in (R / 'corps' / 'tete_albedo.png', R / 'textures' / 'albedo.png') if p.exists()), None)
    if albedo is None: raise ValueError('pas de texture pour cette tête : la générer d’abord')
    return {'V': V, 'F': D['faces'].astype(int), 'UV': np.asarray(D['uvs'], float)[D['uv_faces'].astype(int)], 'albedo': albedo,
            'yeux': tuple(np.asarray(idx(f'{s}_eyeball'), int) for s in ('left', 'right'))}


def principal(argv=None):
    import anny_corps
    R, cfg = (Path(x) for x in (argv or sys.argv[1:])[:2]); config = json.loads(cfg.read_text(encoding='utf-8'))
    if not anny_corps.pret(): sys.exit('Anny n’est pas installé : bouton « Installer Anny »')
    try: tete = lire_tete(R, config.get('expression'))
    except (StopIteration, OSError, KeyError) as e: sys.exit(f'tête incomplète, générer la personne d’abord ({type(e).__name__}: {e})')
    S = R / 'conversion'; W = S / 'travail'; W.mkdir(parents=True, exist_ok=True)
    import mesures
    st = mesures.lire(R).get('stature_cm')
    r = subprocess.run([str(anny_corps.python()), '-I', '-X', 'utf8', str(T / 'anny_corps.py'), str(cfg), str(W), '--rig', *(['--stature-cm', str(st)] if st else [])], capture_output=True, text=True, encoding='utf-8', errors='replace')
    if r.returncode: sys.exit('Anny : ' + ((r.stdout + r.stderr).strip().splitlines() or ['?'])[-1])
    m = convertir(tete, W / 'corps_anny.npz', S, personne=R)
    print(f"écart à la tête : {m['ecart_median_mm']} mm (95 % sous {m['ecart_95_mm']} mm), {m['os']} os, {m['hauteur_cm']} cm")
    for nom, x in m.get('metahuman', {}).items(): print(f"MetaHuman {nom} : {x['sommets']} sommets, écart médian {x['ecart_median_mm']} mm")
    if 'metahuman_erreur' in m: print('MetaHuman non produit :', m['metahuman_erreur'])
    print('OK conversion :', S)


if __name__ == '__main__':
    principal()
