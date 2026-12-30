"""FaceLift sur une tete de l'atelier : photo detouree avant, resultat pose sur la tete apres. worker, -I.
usage : facelift_tete.py detoure <dossier tete> <dossier entrees>
        facelift_tete.py pose <dossier tete> <dossier sortie> <dossier FaceLift>      -> <sortie>/tete_facelift.ply
        facelift_tete.py redresse <dossier sortie> <dossier FaceLift>      meme fichier, sans tete : pose droit, yeux ecartes de 63 mm
detoure : fond blanc par le masque Sapiens2, seule la personne au visage repere est gardee (le detourage de FaceLift garde aussi les gens derriere).
pose : une rotation, une echelle et une position pour tout le nuage, par les reperes du visage ; aucun point n'est deplace seul."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import json, subprocess, sys
from pathlib import Path
import numpy as np
T = Path(__file__).parent


def reperes(f): return np.array(next(iter(json.loads(Path(f).read_text(encoding='utf-8')).values()))['L'], float)[:, :2]


def sur_blanc(im, m): return (im * m[..., None] + 255 * (1 - m[..., None])).round().clip(0, 255).astype(np.uint8)


def fond_blanc(im, masque, nez):
    """im (h, l, 3) sur fond blanc ; masque 0 a 1 ; nez (x, y) : seul le morceau du masque qui porte le visage reste"""
    return sur_blanc(im, morceau(masque, nez))


def morceau(masque, nez):
    import cv2
    m = np.asarray(masque, np.float32); n, l, s, _ = cv2.connectedComponentsWithStats((m > .5).astype(np.uint8)); y, x = (int(np.clip(round(float(c)), 0, d - 1)) for c, d in zip(nez[::-1], m.shape)); k = l[y, x]
    if not k: raise ValueError('le visage est hors du masque')
    return m * cv2.dilate((l == k).astype(np.uint8), np.ones((9, 9), np.uint8))


def semblable(a, b):
    """rotation, echelle, deplacement par moindres carres : b = s a Q' + t"""
    ma, mb = a.mean(0), b.mean(0); U, S, Vt = np.linalg.svd((b - mb).T @ (a - ma)); D = np.diag([1, 1, np.sign(np.linalg.det(U @ Vt))]); Q = U @ D @ Vt; s = (S * np.diag(D)).sum() / ((a - ma) ** 2).sum(); return s, Q, mb - s * Q @ ma


def semblable_robuste(a, b, tours=6):
    """les reperes tombes sur les cheveux ou le fond sont ecartes ; b en metres. Depart : le plus grand groupe de reperes d'accord a 1 cm (tirages de 4, toujours les memes), car une moyenne sur tous peut rester prise entre le visage et l'arriere de la tete"""
    if len(a) < 40: raise ValueError(f'trop peu de reperes ({len(a)})')
    g = np.random.default_rng(0); k = np.ones(len(a), bool); n = 0
    for _ in range(400):
        i = g.choice(len(a), 4, replace=False); s, Q, t = semblable(a[i], b[i]); m = np.linalg.norm(s * a @ Q.T + t - b, axis=1) < .01
        if m.sum() > n: n, k = m.sum(), m
    for _ in range(tours):
        s, Q, t = semblable(a[k], b[k]); e = np.linalg.norm(s * a @ Q.T + t - b, axis=1); k = e < max(2.5 * np.median(e), .002)
        if k.sum() < 40: raise ValueError(f'trop peu de reperes concordants ({int(k.sum())})')
    if np.median(e[k]) > .01: raise ValueError(f'visage mal superpose ({np.median(e[k]) * 1000:.0f} mm)')
    return s, Q, t, e, k


def travail(R): raw = next(R.glob('travail/9F-bake-uv-*')); return raw, json.loads((raw / 'forme.json').read_text(encoding='utf-8'))


def detoure(R, E):
    from PIL import Image
    raw, fo = travail(R); vues = [fo['principale'], *(v for v in fo['vues'] if v != fo['principale'])]
    for f in sorted(E.glob('photo_*.png')):
        im = np.asarray(Image.open(f).convert('RGB')); ok = False
        for v in vues:                                                      # la vue de cette photo : meme taille, visage dans le masque
            z = raw / v / 'sapiens_raw_0.npz'
            if not z.exists() or not (raw / v / 'mp.json').exists(): continue
            with np.load(z) as d: a, (x0, y0), rgb = d['alpha'].astype(np.float32), d['crop_xy'], d['rgb']
            h, w = a.shape
            if y0 + h > im.shape[0] or x0 + w > im.shape[1] or np.abs(im[y0:y0 + h, x0:x0 + w].astype(int) - rgb).mean() > 6: continue
            m = np.zeros(im.shape[:2], np.float32); m[y0:y0 + h, x0:x0 + w] = a; Image.fromarray(fond_blanc(im, m, reperes(raw / v / 'mp.json')[1])).save(f); ok = True; break
        print(f'OK {f.name} detouree' if ok else f'{f.name} : pas de masque Sapiens2, detourage de FaceLift', flush=True)


def visage(S, depot):
    """nuage de FaceLift dans la camera de la photo d'entree, et profondeur du nuage sous chaque repere du visage"""
    D = S / 'photo_000'; q = json.loads((depot / 'utils_folder/opencv_cameras.json').read_text(encoding='utf-8'))['frames'][2]      # camera de la photo d'entree
    return leve(S, D / 'input.png', D / 'gaussians.ply', np.array(q['w2c']), np.array([q['fx'], q['fy']]), np.array([q['cx'], q['cy']]))


def leve(S, image, ply, M, f, ct):
    """reperes de l'image d'entree portes a la profondeur du nuage ; M : monde -> camera, f et ct en pixels de cette image"""
    from plyfile import PlyData
    j = S / 'reperes.json'
    j.write_text(json.dumps({'entree': {'photo': Path(image).as_posix(), 'dossier': S.as_posix()}}), encoding='utf-8'); r = subprocess.run([RAC + '/Face3D/venv-mp/Scripts/python.exe', '-I', str(T / 'mp_vue.py'), str(j)], capture_output=True, text=True, errors='replace')
    if not (S / 'mp.json').exists(): raise ValueError('visage non repere sur la photo recadree : ' + (r.stdout + r.stderr)[-200:])
    a2 = reperes(S / 'mp.json')
    P = PlyData.read(str(ply)); v = P['vertex'].data.copy(); X = np.c_[v['x'], v['y'], v['z']].astype(float); opaque = v['opacity'] > np.log(.3 / .7)
    C = X @ M[:3, :3].T + M[:3, 3]; u = C[:, :2] / C[:, 2:] * f + ct; z = np.full(len(a2), np.nan)
    for i, p in enumerate(a2):
        m = opaque & (np.linalg.norm(u - p, axis=1) < 2.5)
        if m.sum() > 3: z[i] = np.quantile(C[m, 2], .15)
    return P, v, C, M, np.c_[(a2 - ct) / f * z[:, None], z]


def ecrit(P, v, C, M, s, Q, t, S, nom='tete_facelift.ply'):
    from scipy.spatial.transform import Rotation
    N = s * C @ Q.T + t; r_ = [f'rot_{i}' for i in (1, 2, 3, 0)]
    o = (Rotation.from_matrix(Q @ M[:3, :3]) * Rotation.from_quat(np.stack([v[n] for n in r_], 1))).as_quat()
    for n, x in zip(('x', 'y', 'z', *r_), (*N.T, *o.T)): v[n] = x
    for i in range(3): v[f'scale_{i}'] += np.log(s)
    P['vertex'].data = v; P.write(str(S / nom))


YEUX, BOUCHE, ECART = ([33, 133, 159, 145], [263, 362, 386, 374]), [61, 291, 0, 17], .063      # reperes MediaPipe ; ecart moyen entre les yeux d'un adulte, m


def ecrit_splat(v, f):
    """format .splat de l'atelier (32 octets : position, echelles, couleur et opacite, rotation), les plus gros d'abord"""
    c = lambda *n: np.stack([v[k] for k in n], 1).astype(np.float64); s = np.exp(c('scale_0', 'scale_1', 'scale_2')); a = 1 / (1 + np.exp(-v['opacity'].astype(np.float64))); q = c('rot_0', 'rot_1', 'rot_2', 'rot_3'); q /= np.linalg.norm(q, axis=1, keepdims=True); o = np.argsort(-s.prod(1) * a)
    r = np.empty(len(v), [('p', '<f4', 3), ('s', '<f4', 3), ('c', 'u1', 4), ('q', 'u1', 4)]); r['p'], r['s'] = c('x', 'y', 'z')[o], s[o]
    r['c'] = np.clip(np.c_[c('f_dc_0', 'f_dc_1', 'f_dc_2') * .28209479177387814 + .5, a][o] * 255, 0, 255); r['q'] = np.clip(q[o] * 128 + 128, 0, 255); r.tofile(f)


def droit(L):
    """reperes 3D du visage (camera : x a droite de l'image, y bas, z avant) -> echelle, rotation, deplacement vers x = gauche de la personne, y haut, z avant.
    Origine entre les yeux et la bouche, comme les tetes de l'atelier."""
    d, g = (np.nanmean(L[i], 0) for i in YEUX); b = np.nanmean(L[BOUCHE], 0); m = (d + g) / 2
    if not np.isfinite(np.r_[d, g, b]).all(): raise ValueError('visage incomplet : prendre une photo de face')
    ex = (g - d) / np.linalg.norm(g - d); ey = m - b; ey -= ex * (ey @ ex); ey /= np.linalg.norm(ey); Q = np.stack([ex, ey, np.cross(ex, ey)]); s = ECART / np.linalg.norm(g - d)
    return s, Q, -s * Q @ ((m + b) / 2)


def redresse(S, depot, lit=visage, nom='tete_facelift', moteur='FaceLift'):
    P, v, C, M, L = lit(S, depot); s, Q, t = droit(L)
    if any(n.startswith('f_rest_') for n in v.dtype.names):              # couleurs selon l'angle : fausses une fois le nuage tourne, et grain a l'ecran
        from numpy.lib.recfunctions import drop_fields
        from plyfile import PlyData, PlyElement
        v = drop_fields(v, [n for n in v.dtype.names if n.startswith('f_rest_')], usemask=False); P = PlyData([PlyElement.describe(v, 'vertex')])
    ecrit(P, v, C, M, s, Q, t, S, nom + '.ply'); ecrit_splat(v, S / (nom + '.splat')); print(f'OK {moteur} seul : {len(v)} points')


def pose(R, S, depot, nom='tete_facelift.ply', lit=visage, moteur='FaceLift'):
    from calage_rayons import TeteFlame
    raw, fo = travail(R); vue = raw / fo['principale']; P, v, C, M, A = lit(S, depot); b2 = reperes(vue / 'mp.json'); c = np.load(vue / 'cam_tete_repos.npz'); tete = TeteFlame(c['Xc'], c['uv'])
    z2 = tete.zF(b2); g = np.isfinite(A[:, 2]) & np.isfinite(z2)
    a = A[g]; b = (np.c_[b2, np.ones(len(b2))] @ np.linalg.inv(c['K']).T * z2[:, None])[g]
    if len(a) < 40: raise ValueError(f'trop peu de reperes ({len(a)})')
    s, Q, t, e, k = semblable_robuste(a, b); ecrit(P, v, C, M, s, Q, t, S, nom); print(f'OK {moteur} pose : {len(v)} points, {int(k.sum())}/{len(a)} reperes, ecart median {np.median(e[k]) * 1000:.1f} mm')


if __name__ == '__main__':
    sys.path.insert(0, str(T))
    try: {'detoure': detoure, 'pose': pose, 'redresse': redresse}[sys.argv[1]](*map(Path, sys.argv[2:]))
    except ValueError as x: sys.exit(f'FaceLift : {x}')
