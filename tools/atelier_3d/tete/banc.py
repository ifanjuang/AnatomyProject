"""Banc de comparaison des tetes : chaque sortie 3D (splats ou maillage, de n'importe quel moteur) est rendue sous la camera
d'une photo temoin qui n'a pas servi a la construire, puis comparee a cette photo. worker (SHARP_PY), -I -X utf8.
usage : banc.py <dossier tete> <photo temoin> [--actif nom=fichier.ply|obj ...] [--lancer moteur,moteur] [--seulement] -> <tete>/banc/
  --lancer    : lance d'abord ces moteurs externes l'un apres l'autre, avec les reglages gardes de la personne
  --seulement : ne juge que les fichiers donnes par --actif
Aucun moteur n'est privilegie : la camera du temoin est retrouvee pour chaque sortie par ses propres reperes (3D releves sur
ses rendus, poses sur les reperes de la photo), puis les reperes sont DETECTES A NOUVEAU sur le rendu : c'est ce second
releve qui est note. Limites : juge geometrique et de texture, pas une preuve d'identite ; l'expression differente du temoin
penalise tous les moteurs de la meme facon ; les sorties en images ou video seules ne sont pas comparables.
Sensibilite mesuree sur un visage synthetique (decembre 2026) : nez elargi de 60 % et bouche de 25 % -> ecart global inchange
(3,0 a 3,8 % dans les deux cas, c'est le bruit du banc), largeurs relevees +4 % (nez) et +6 % (bouche) seulement : MediaPipe tire
les visages vers sa moyenne. L'ecart global ecarte les echecs francs, il ne departage pas deux bonnes tetes."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); import chemins as _ch; _sys.path.pop()
import argparse, hashlib, itertools, json, os, random, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path
import numpy as np
from PIL import Image, ImageOps
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation

T = Path(__file__).resolve().parent; sys.path.insert(0, str(T)); import banc_relief as BR
# memes regions que le comparateur MetaHuman (tools/head_eyes/metahuman_likeness.py)
REGIONS = {'oeil droit': (246, 161, 160, 159, 158, 157, 173, 33, 7, 163, 144, 145, 153, 154, 155, 133),
           'oeil gauche': (466, 388, 387, 386, 385, 384, 398, 263, 249, 390, 373, 374, 380, 381, 382, 362),
           'arete du nez': (168, 6, 197, 195), 'pointe et ailes du nez': (1, 2, 98, 327),
           'bouche': (61, 40, 37, 0, 267, 270, 291, 321, 314, 17, 84, 91),
           'machoire et menton': (172, 136, 150, 149, 176, 148, 152, 377, 400, 378, 379, 365, 397),
           'contour du visage': (10, 109, 67, 103, 54, 127, 234, 93, 132, 172, 152, 397, 361, 323, 454, 356, 284, 332, 297, 338)}
CONTOUR = REGIONS['contour du visage']
# points peu sensibles a l'expression, loin du bord de la silhouette : eux seuls placent la camera
MAL_POSE = 15.                                                         # % entre les yeux : au-dela, c'est la camera qui est fausse, pas la tete
RIGIDES = (33, 133, 362, 263, 168, 6, 197, 1, 98, 327, 10, 67, 297, 152, 234, 454)
SPLATS_INTERNES = {'FlexAvatar (atelier)': 'avatar_photo.ply', 'Sapiens2': 'tete_sapiens.ply', 'SHARP': 'tete_sharp.ply', 'Hybride': 'tete_hybride.ply', 'MATCH': 'tete_match.ply'}


# --- sorties a juger ------------------------------------------------------------------------------------------------

def actifs(R, nom):
    """[(etiquette, chemin)] de ce qui existe pour cette tete : splats de l'atelier, export, sorties 3D des moteurs de tete"""
    import moteurs
    R = Path(R); L = [(n, R / 'splats' / f) for n, f in SPLATS_INTERNES.items() if (R / 'splats' / f).is_file()]
    for f in (R / 'export' / f'{nom}.obj', R / 'export' / f'{nom}_maillage.ply'):
        if f.is_file(): L.append(('Maillage de l’atelier', f)); break
    for m, M in moteurs.MOTEURS.items():
        if not M['externe'] or M['categorie'] not in ('splats', 'visage'): continue
        S = R / 'splats/externe' / m / 'sortie'
        F = [p for p in S.rglob('*') if p.suffix.lower() in ('.ply', '.obj') and p.is_file()] if S.is_dir() else []
        if F:                                                          # nom attendu d'abord, sinon le plus gros fichier
            F.sort(key=lambda p: (p.name.lower() not in ('gaussians.ply', 'result.ply'), -p.stat().st_size))
            L.append((M['nom'], F[0]))
    return L


def muets(R):
    """moteurs de tete qui ont tourne sans laisser de 3D (images ou video seules) : a signaler, pas a oublier"""
    import moteurs
    deja = {n for n, _ in actifs(R, Path(R).name)}
    return [dict(nom=M['nom'], echec='pas de sortie 3D (images ou video) : non comparable') for m, M in moteurs.MOTEURS.items()
            if M['externe'] and M['categorie'] in ('splats', 'visage') and M['nom'] not in deja and (moteurs.dernier(Path(R), m) or {}).get('etat') == 'fini']


def lire_obj(p):
    """OBJ : sommets (couleur facultative), coordonnees de texture, triangles, image de la premiere matiere"""
    V, C, U, F, FU, mtl = [], [], [], [], [], None
    for l in Path(p).read_text(encoding='utf-8', errors='replace').splitlines():
        q = l.split()
        if not q: continue
        if q[0] == 'v': V.append(q[1:4]); C.append(q[4:7] if len(q) >= 7 else None)
        elif q[0] == 'vt': U.append(q[1:3])
        elif q[0] == 'mtllib': mtl = l.split(None, 1)[1].strip()
        elif q[0] == 'f':
            s = [(a.split('/') + [''])[:2] for a in q[1:]]
            idx = lambda x, n: int(x) - 1 if int(x) > 0 else n + int(x)
            for k in range(1, len(s) - 1):
                t = (s[0], s[k], s[k + 1]); F.append([idx(a[0], len(V)) for a in t])
                FU.append([idx(a[1], len(U)) if a[1] else -1 for a in t])
    tex = None
    if mtl and (Path(p).parent / mtl).is_file():
        m = re.search(r'^\s*map_Kd\s+(.+?)\s*$', (Path(p).parent / mtl).read_text(encoding='utf-8', errors='replace'), re.M)
        if m and (Path(p).parent / Path(m.group(1)).name).is_file(): tex = Path(p).parent / Path(m.group(1)).name
    col = np.array(C, float) if C and all(c is not None for c in C) else None
    return np.array(V, float), np.array(F, int), col, np.array(U, float) if U else None, np.array(FU, int) if U else None, tex


def surface(V, F, col=None, U=None, FU=None, tex=None, n=400_000, graine=0):
    """points colores tires sur la surface ; sans couleur ni texture : gris eclaire par la normale (forme seule)"""
    rng = np.random.default_rng(graine); t = V[F]; nrm = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]); aire = np.linalg.norm(nrm, axis=1)
    i = rng.choice(len(F), n, p=aire / aire.sum()); a, b = np.sqrt(rng.random(n)), rng.random(n)
    w = np.stack([1 - a, a * (1 - b), a * b], 1); P = (t[i] * w[..., None]).sum(1); N = nrm[i] / np.maximum(aire[i], 1e-20)[:, None]
    couleur = True
    if tex is not None and U is not None and (FU >= 0).all():
        im = np.asarray(Image.open(tex).convert('RGB'), float) / 255; uv = (U[FU[i]] * w[..., None]).sum(1) % 1.0
        c = im[((1 - uv[:, 1]) * (im.shape[0] - 1)).astype(int), (uv[:, 0] * (im.shape[1] - 1)).astype(int)]
    elif col is not None: c = (col[F[i]] * w[..., None]).sum(1)
    else: c, couleur = None, False
    ech = np.sqrt(aire.sum() / 2 / n) * .9
    return dict(P=P, c=c, N=N, s=np.full((len(P), 3), ech), q=np.tile([1., 0, 0, 0], (len(P), 1)), o=np.ones(len(P)), couleur=couleur, T=t)


def charge(p):
    """PLY 3DGS, PLY maillage ou nuage, OBJ -> points a rendre"""
    p = Path(p)
    if p.suffix.lower() == '.obj': return surface(*lire_obj(p))
    from plyfile import PlyData
    d = PlyData.read(str(p)); v = d['vertex']; noms = v.data.dtype.names
    g = lambda *k: np.stack([np.asarray(v[x], float) for x in k], 1)
    P = g('x', 'y', 'z')
    if 'f_dc_0' in noms:
        return dict(P=P, c=np.clip(g('f_dc_0', 'f_dc_1', 'f_dc_2') * .28209479177387814 + .5, 0, 1), s=np.exp(g('scale_0', 'scale_1', 'scale_2')),
                    q=g('rot_0', 'rot_1', 'rot_2', 'rot_3'), o=1 / (1 + np.exp(-g('opacity')[:, 0])), couleur=True)
    col = g('red', 'green', 'blue') / 255 if 'red' in noms else None
    faces = d['face'] if 'face' in [e.name for e in d.elements] else None
    if faces is not None and faces.count:
        nom = faces.data.dtype.names[0]; F = np.array([f[:3] for f in faces.data[nom]], int)
        U = g('s', 't') if 's' in noms else None
        tex = next((p.parent / Path(c.split(None, 1)[1].strip()).name for c in d.comments if c.startswith('TextureFile ')), None)
        return surface(P, F, col, U, F if U is not None else None, tex if tex and tex.is_file() else None)
    if col is None: raise ValueError('nuage sans couleur ni faces : non comparable')
    ech = float(np.percentile(np.ptp(P, axis=0), 50)) / max(len(P), 1) ** .5
    return dict(P=P, c=col, s=np.full((len(P), 3), ech), q=np.tile([1., 0, 0, 0], (len(P), 1)), o=np.ones(len(P)), couleur=True)


# --- rendu ----------------------------------------------------------------------------------------------------------

def teintes(A, R):
    """couleurs vues par la camera R ; sans couleur propre : gris eclaire de face"""
    if A['c'] is not None: return A['c']
    g = .25 + .6 * np.abs(A['N'] @ R[2]); return np.repeat(g[:, None], 3, 1) * np.array([1., .93, .87])


def rendu_points(A, R, t, K, n):
    """rendu CPU (disques, le plus proche gagne) : controle et essais sans GPU ; approximatif pour les splats"""
    X = A['P'] @ R.T + t; ok = (X[:, 2] > 1e-6) & (A['o'] > .3); X, c, s = X[ok], teintes(A, R)[ok], np.median(A['s'], 1)[ok]
    ordre = np.argsort(-X[:, 2]); X, c, s = X[ordre], c[ordre], s[ordre]
    u = np.round(X[:, 0] / X[:, 2] * K[0, 0] + K[0, 2]).astype(int); v = np.round(X[:, 1] / X[:, 2] * K[1, 1] + K[1, 2]).astype(int)
    r = int(np.clip(np.ceil(np.median(s / X[:, 2]) * K[0, 0] * 2.4), 1, 8)) if len(X) else 1
    D = np.array([(i, j) for i in range(-r, r + 1) for j in range(-r, r + 1) if i * i + j * j <= r * r])
    uu = u[:, None] + D[:, 0]; vv = v[:, None] + D[:, 1]                  # une ligne par point, du plus loin au plus pres
    dedans = ((uu >= 0) & (uu < n) & (vv >= 0) & (vv < n)).ravel(); pix = (vv * n + uu).ravel()[dedans]; k = np.repeat(np.arange(len(X)), len(D))[dedans]
    dernier = np.full(n * n, -1); dernier[pix] = k                        # la derniere ecriture gagne : le point le plus proche
    m = dernier >= 0; rgb = np.zeros((n * n, 3)); z = np.zeros(n * n); rgb[m] = c[dernier[m]]; z[m] = X[dernier[m], 2]
    return rgb.reshape(n, n, 3), m.reshape(n, n).astype(float), z.reshape(n, n)


def rendu_gsplat(A, R, t, K, n):
    import gsplat_env  # noqa: F401
    import torch
    from gsplat import rasterization
    f = lambda x: torch.tensor(np.ascontiguousarray(x), dtype=torch.float32).cuda()
    V = np.eye(4); V[:3, :3] = R; V[:3, 3] = t
    with torch.no_grad():
        r, a, _ = rasterization(f(A['P']), torch.nn.functional.normalize(f(A['q']), dim=1), f(A['s']), f(A['o']), f(teintes(A, R)), f(V)[None], f(K)[None], n, n, render_mode='RGB+ED')
    r = r[0].cpu().numpy(); return np.clip(r[..., :3], 0, 1), a[0, ..., 0].cpu().numpy(), r[..., 3]


def moteur_de_rendu():
    try:
        import gsplat_env  # noqa: F401
        import torch, gsplat  # noqa: F401
        if torch.cuda.is_available(): return rendu_gsplat, 'gsplat'
    except ImportError: pass
    return rendu_points, 'points (CPU, approximatif)'


# --- reperes et camera ----------------------------------------------------------------------------------------------

def detecteur_mediapipe(images):
    """reperes 478 de chaque image (tableau uint8) par le venv MediaPipe ; None si pas de visage"""
    with tempfile.TemporaryDirectory() as d:
        L = []
        for i, im in enumerate(images): p = Path(d) / f'{i:04d}.png'; Image.fromarray(im).save(p); L.append(p.as_posix())
        j = Path(d) / 'job.json'; j.write_text(json.dumps({'images': L, 'sortie': (Path(d) / 'r.json').as_posix()}), encoding='utf-8')
        r = subprocess.run([_ch.CH['MP_PYTHON'], '-I', str(T / 'banc_reperes.py'), str(j)], capture_output=True, text=True, encoding='utf-8', errors='replace')
        if r.returncode: raise RuntimeError('detection des reperes impossible : ' + r.stderr[-800:])
        Q = json.loads((Path(d) / 'r.json').read_text())
        return [None if Q[p] is None else np.array(Q[p], float) for p in L]


def detecteur_fin(images):
    """le releve affine de l'atelier (mp_vue.py), le meme pour la photo et pour chaque rendu ; None si pas de visage"""
    with tempfile.TemporaryDirectory() as d:
        job = {}
        for i, im in enumerate(images):
            D = Path(d) / f'{i:04d}'; D.mkdir(); Image.fromarray(im).save(D / 'im.png'); job[D.name] = {'photo': (D / 'im.png').as_posix(), 'dossier': D.as_posix()}
        j = Path(d) / 'job.json'; j.write_text(json.dumps(job), encoding='utf-8')
        r = subprocess.run([_ch.CH['MP_PYTHON'], '-I', str(T / 'mp_vue.py'), str(j)], capture_output=True, text=True, encoding='utf-8', errors='replace')
        if r.returncode: raise RuntimeError('detection des reperes impossible : ' + r.stderr[-800:])
        return [np.array(json.loads((Path(d) / k / 'mp.json').read_text())[k]['L'], float) if (Path(d) / k / 'mp.json').exists() else None for k in job]


def camera_autour(centre, rayon, direction, roulis, n, zoom=1.0):
    """camera a 4 rayons du centre, qui regarde vers -direction ; repere OpenCV (x droite, y bas, z avant)"""
    z = -np.asarray(direction, float); z /= np.linalg.norm(z)
    haut = np.array([0., 1, 0]) if abs(z[1]) < .9 else np.array([0., 0, 1])
    x = np.cross(z, haut); x /= np.linalg.norm(x); y = np.cross(z, x)
    c, s = np.cos(roulis), np.sin(roulis); x, y = c * x + s * y, -s * x + c * y
    R = np.stack([x, y, z]); oeil = centre - z * 4 * rayon; f = n * 4 * rayon / (2.4 * rayon) * zoom
    return R, -R @ oeil, np.array([[f, 0, n / 2], [0, f, n / 2], [0, 0, 1.]])


def camera_origine(P, n):
    """une scene faite depuis une photo est posee devant sa camera, a l'origine : la revoir de la evite de chercher le visage autour du decor. [] si l'origine n'est pas devant tout le nuage"""
    if np.percentile(P[:, 2], 1) <= 0 or np.percentile(P[:, 2], 1) < .1 * np.median(P[:, 2]): return []
    u = P[:, :2] / np.maximum(P[:, 2:], 1e-6); a, b = np.percentile(u, 2, 0), np.percentile(u, 98, 0); m = (a + b) / 2; f = n / max(float((b - a).max()), 1e-6); C = []
    for zoom, dy in ((1, 0), (2, -.25), (2, 0), (3.5, -.25), (3.5, -.12)):     # le visage est d'habitude dans la moitie haute
        x, y = m[0], m[1] + dy * (b - a)[1]; C.append((np.eye(3), np.zeros(3), np.array([[f * zoom, 0, n / 2 - f * zoom * x], [0, f * zoom, n / 2 - f * zoom * y], [0, 0, 1.]])))
    return C


def releve(L, a, z, R, t, K):
    """reperes 2D -> 3D dans le repere de l'actif, par la profondeur du rendu (NaN hors du rendu)"""
    n = a.shape[0]; P = np.full((len(L), 3), np.nan)
    for i, (u, v) in enumerate(L):
        if not np.isfinite([u, v]).all(): continue
        iu, iv = int(round(u)), int(round(v))
        if not (2 <= iu < n - 2 and 2 <= iv < n - 2): continue
        m = a[iv - 2:iv + 3, iu - 2:iu + 3] > .5
        if m.sum() < 5: continue
        d = np.median(z[iv - 2:iv + 3, iu - 2:iu + 3][m])
        P[i] = R.T @ (np.array([(u - K[0, 2]) / K[0, 0], (v - K[1, 2]) / K[1, 1], 1.]) * d - t)
    return P


def repere_visage(P):
    """(rotation monde -> camera de face, milieu des yeux, ecart des yeux) d'apres les points 3D"""
    u = lambda x: x / np.linalg.norm(x)
    a, b = np.nanmean(P[[33, 133]], 0), np.nanmean(P[[362, 263]], 0); m = (a + b) / 2
    ex = u(b - a); bas = P[152] - m if np.isfinite(P[152]).all() else np.nanmean(P[[61, 291]], 0) - m
    ey = u(bas - ex * (bas @ ex)); return np.stack([ex, ey, np.cross(ex, ey)]), m, float(np.linalg.norm(b - a))


def en_relief(P, R, t):
    """le bout du nez est plus pres de la camera que les yeux (sinon : masque creux vu de dos, ou releve faux)"""
    yeux, nez = P[[33, 133, 362, 263]] @ R.T + t, P[[1]] @ R.T + t
    return bool(np.isfinite(nez).all() and np.isfinite(yeux).all(1).any() and nez[0, 2] < np.nanmedian(yeux[:, 2]))


def reperes_3d(A, detecte, rendre, n=640, tous=False):
    """cherche le visage tout autour de l'actif, puis le releve de face. tous=True : [releve, releve tete en bas] ; un detecteur peut lire un visage a l'envers, la photo departage (juge)"""
    c = np.median(A['P'], 0); e = np.linalg.norm(A['P'] - c, axis=1); r98, r50 = float(np.percentile(e, 98)), 1.6 * float(np.median(e))
    D = [d for d in itertools.product((-1, 0, 1), repeat=3) if any(d)]
    D.sort(key=lambda d: np.count_nonzero(d))                            # les six faces d'abord
    lots = [[camera_autour(c, r, d, k * np.pi / 2, n, zoom) for d in lot for k in range(4)] for (r, zoom), lot in itertools.product(((r98, 1.0), (r98, 2.2), *(((r50, 1.0),) if r50 < .5 * r98 else ())), (D[:6], D[6:]))]     # r50 : sujet devant un decor lointain
    for cams in [*(x for x in (camera_origine(A['P'], n),) if x), *lots]:     # on s'arrete au premier lot qui montre un visage de face
        ims = [rendre(A, *cam, n) for cam in cams]
        Ls = detecte([(x[0] * 255).astype(np.uint8) for x in ims])
        cand = []
        for cam, (rgb, a, z), L in zip(cams, ims, Ls):
            if L is None: continue
            P = releve(L, a, z, *cam)
            if not all(np.isfinite(P[[i, j]]).all(1).any() for i, j in ((33, 133), (362, 263))): continue
            if not (np.isfinite(P[152]).all() or np.isfinite(P[[61, 291]]).all(1).any()): continue
            if not en_relief(P, *cam[:2]): continue                      # coque vue de dos : faux visage en creux
            iod = np.linalg.norm(np.nanmean(L[[362, 263]], 0) - np.nanmean(L[[33, 133]], 0))
            milieu = np.nanmean(L[[33, 133, 362, 263]], 0); face = 1 - min(abs(L[1][0] - milieu[0]) / max(iod, 1), 1) if np.isfinite(L[1][0]) else 0
            cand.append((iod * face ** 2, P))
        if cand: break
    else: return [] if tous else None
    cand = [P for _, P in sorted(cand, key=lambda x: -x[0])]; premier = None
    for P in cand[:8]:                                                   # un faux visage, dans une meche ou un pli, se perd des qu'on le regarde de face : on passe au suivant
        S, sur = de_face(A, P, detecte, rendre, n, tous); premier = premier or S
        if sur: break
    else: S = premier
    return S if tous else S[0]


def de_face(A, P, detecte, rendre, n, tous):
    """([releve de face, releve tete en bas si tous], confirme) : confirme quand le visage est encore lu une fois regarde de face"""
    R, m, iod = repere_visage(P); K = np.array([[n * 1.6, 0, n / 2], [0, n * 1.6, n / 2], [0, 0, 1.]])
    S, sur = [], False                                                               # ecart des yeux = 22 % de l'image
    for R in (R, np.diag([-1., -1, 1]) @ R)[:2 if tous else 1]:
        m2, iod2, Q = m, iod, None
        for _ in range(3 if tous else 1):                                # premier releve de travers : on se remet en face et on relit
            t = np.array([0, 0, iod2 * K[0, 0] / (n * .22)]) - R @ m2; rgb, a, z = rendre(A, R, t, K, n); L = detecte([(rgb * 255).astype(np.uint8)])[0]
            if L is None: break
            Q = releve(L, a, z, R, t, K); Rn, m2, iod2 = repere_visage(Q)
            if not np.isfinite(Rn).all() or np.degrees(np.arccos(np.clip((np.trace(Rn @ R.T) - 1) / 2, -1, 1))) < 4: break
            R = Rn
        sur |= Q is not None
        if Q is not None: S.append(np.where(np.isfinite(Q), Q, P) if not S else Q)
        elif not S: S.append(P)
    return S, sur


def pose(P, L, hw, f_exif=None, cout=False):
    """camera du temoin (R, t, f) : reperes rigides 3D de l'actif poses sur ceux de la photo ; point principal au centre"""
    H, W = hw; k = [i for i in RIGIDES if np.isfinite(P[i]).all() and np.isfinite(L[i]).all()]
    if len(k) < 6: raise ValueError(f'trop peu de reperes communs ({len(k)})')
    R0, m, iod = repere_visage(P); iod2 = np.linalg.norm(np.nanmean(L[[362, 263]], 0) - np.nanmean(L[[33, 133]], 0))
    f0 = float(f_exif or 1.6 * max(H, W)); z0 = f0 * iod / iod2; mil = np.nanmean(L[[33, 133, 362, 263]], 0)
    t0 = np.array([(mil[0] - W / 2) * z0 / f0, (mil[1] - H / 2) * z0 / f0, z0])
    X = (P[k] - m) / iod                                                 # normalise : independant de l'unite de l'actif
    def res(q):
        R = Rotation.from_rotvec(q[:3]).as_matrix() @ R0; Y = X @ R.T + q[3:6]; f = f_exif or np.exp(q[6])
        r = (Y[:, :2] / Y[:, 2:3] * f + [W / 2, H / 2] - L[k]) / iod2
        return r.ravel() if f_exif else np.r_[r.ravel(), .15 * (q[6] - np.log(f0))]      # focale inconnue : tenue pres d'une valeur usuelle
    q0 = np.r_[0, 0, 0, t0 / iod] if f_exif else np.r_[0, 0, 0, t0 / iod, np.log(f0)]
    borne = None if f_exif else (np.r_[[-np.inf] * 6, np.log(.6 * max(H, W))], np.r_[[np.inf] * 6, np.log(6 * max(H, W))])
    s = least_squares(res, q0, loss='soft_l1', f_scale=.05, **({} if borne is None else {'bounds': borne}))
    R = Rotation.from_rotvec(s.x[:3]).as_matrix() @ R0; f = float(f_exif or np.exp(s.x[6]))
    return (R, s.x[3:6] * iod - R @ m, f) + ((float(np.median(np.abs(res(s.x)[:2 * len(k)]))),) if cout else ())


# --- mesures --------------------------------------------------------------------------------------------------------

def ecarts(Lr, Lp):
    """ecart median rendu / photo par region, en % de la distance entre les yeux de la photo"""
    iod = np.linalg.norm(np.nanmean(Lp[[362, 263]], 0) - np.nanmean(Lp[[33, 133]], 0))
    d = 100 * np.linalg.norm(Lr - Lp, axis=1) / iod; reg = {}
    for n, k in REGIONS.items():
        v = d[list(k)]; v = v[np.isfinite(v)]
        if len(v) >= 2: reg[n] = round(float(np.median(v)), 2)
    v = d[sorted({i for k in REGIONS.values() for i in k})]; v = v[np.isfinite(v)]
    return dict(global_pct=round(float(np.median(v)), 2), p95_pct=round(float(np.percentile(v, 95)), 2), regions=reg)


def largeurs(Lr, Lp):
    """largeurs rapportees a l'ecart des yeux, rendu / photo (1 = identique) : independantes du placement dans l'image"""
    f = lambda L, i, j: np.linalg.norm(L[i] - L[j]) / np.linalg.norm(L[33] - L[263])
    return {n: round(float(f(Lr, i, j) / f(Lp, i, j)), 3) for n, (i, j) in {'nez': (98, 327), 'bouche': (61, 291), 'visage': (234, 454), 'machoire': (172, 397)}.items()
            if np.isfinite([Lr[i], Lr[j], Lp[i], Lp[j]]).all()}


def second_juge(images, reperes):
    """face-alignment (68 points), le juge independant de l'atelier, s'il est installe : ecart median rendu / photo (% entre les yeux)"""
    if not Path(_ch.CH['FA_PYTHON']).is_file() or len(images) < 2: return None
    with tempfile.TemporaryDirectory() as d:
        E = []
        for i, (im, L) in enumerate(zip(images, reperes)):
            p = Path(d) / f'{i:04d}.png'; Image.fromarray(im).save(p); h = L[list(CONTOUR)]; E.append([str(i), p.as_posix(), *np.nanmin(h, 0).tolist(), *np.nanmax(h, 0).tolist()])
        j, o = Path(d) / 'e.json', Path(d) / 's.json'; j.write_text(json.dumps(E), encoding='utf-8')
        r = subprocess.run([_ch.CH['FA_PYTHON'], '-X', 'utf8', str(T / 'fa_points.py'), str(j), str(o)], capture_output=True, text=True, encoding='utf-8', errors='replace', env={**os.environ, 'PYTHONPATH': _ch.CH['FA_PKGS']})
        if not o.exists(): print('face-alignment : indisponible —', r.stderr.strip()[-200:]); return None
        Q = json.loads(o.read_text())
    if '0' not in Q: return None
    P = np.array(Q['0'], float); iod = np.linalg.norm(P[36:42].mean(0) - P[42:48].mean(0))
    return [round(float(np.median(100 * np.linalg.norm(np.array(Q[str(i)], float) - P, axis=1) / iod)), 2) if str(i) in Q else None for i in range(1, len(images))]


def apparence(r, a, p, L):
    """correlation des formes (LoG) et PSNR apres ajustement de la couleur, dans le contour du visage"""
    import cv2
    from scipy import ndimage as ndi
    n = p.shape[0]; h = L[list(CONTOUR)]; h = h[np.isfinite(h).all(1)]
    if len(h) < 3: return {}
    m = np.zeros((n, n), np.uint8); cv2.fillConvexPoly(m, cv2.convexHull(h.astype(np.float32)).astype(np.int32), 1)
    couvert = float((a[m > 0] > .9).mean()) if m.any() else 0.
    m = ndi.binary_erosion((m > 0) & (a > .9), iterations=3)
    if m.sum() < 500: return {'couverture_pct': round(100 * couvert, 1)}
    lap = lambda x: ndi.gaussian_laplace(cv2.cvtColor((x * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32), 5 * n / 1024)
    X = np.c_[r[m], np.ones(m.sum())]; rf = X @ np.linalg.lstsq(X, p[m], rcond=None)[0]
    return dict(couverture_pct=round(100 * couvert, 1), structure=round(float(np.corrcoef(lap(r)[m], lap(p)[m])[0, 1]), 3),
                psnr_db=round(float(10 * np.log10(1 / max(np.mean((rf - p[m]) ** 2), 1e-10))), 2))


def temoin_relief(p, D):
    """normales et zones Sapiens2 de la photo temoin recadree ; None si les modeles manquent"""
    a, b = Path(D) / 'temoin.png', Path(D) / 'temoin_relief.npz'; Image.fromarray((p * 255).astype(np.uint8)).save(a)
    r = subprocess.run([sys.executable, '-I', '-X', 'utf8', str(T / 'banc_relief.py'), str(a), str(b)], capture_output=True, text=True, encoding='utf-8', errors='replace')
    if r.returncode or not b.exists(): print('relief : indisponible —', r.stderr.strip()[-200:]); return None
    z = np.load(b); return z['normales'].astype(np.float32), z['seg']


ARC = np.float32([[38.2946, 51.6963], [73.5318, 51.5014], [56.0252, 71.7366], [41.5493, 92.3655], [70.7299, 92.2041]])
def identite_locale(images, reperes):
    """ArcFace de l'atelier : temoin contre chaque rendu, tous deux redresses par leurs propres reperes ; None s'il n'est pas installe"""
    import cv2
    if len(images) < 2 or not Path(_ch.CH['ARCFACE']).is_file() or not Path(_ch.CH['P3D_PYTHON']).is_file(): return None
    with tempfile.TemporaryDirectory() as d:
        for i, (im, L) in enumerate(zip(images, reperes)):
            A = np.array([np.nanmean(L[[33, 133]], 0), np.nanmean(L[[362, 263]], 0), L[1], L[61], L[291]], float); a, b = A.mean(0), ARC.mean(0); u, w, v = np.linalg.svd((ARC - b).T @ (A - a))
            f = np.array([1, np.sign(np.linalg.det(u @ v))]); r = u @ np.diag(f) @ v; k = (w * f).sum() / ((A - a) ** 2).sum(); g = max(1 / k / 2, .1)
            Image.fromarray(cv2.warpAffine(cv2.GaussianBlur(im, (0, 0), g), np.c_[k * r, b - k * r @ a], (112, 112))).save(Path(d) / f'{i}.png')
        j = Path(d) / 'p.json'; j.write_text(json.dumps({str(i): [str(Path(d) / '0.png'), str(Path(d) / f'{i}.png')] for i in range(1, len(images))}), encoding='utf-8')
        r = subprocess.run([_ch.CH['P3D_PYTHON'], '-I', '-X', 'utf8', str(T / 'identite.py'), str(j)], capture_output=True, text=True, encoding='utf-8', errors='replace')
        if r.returncode: print('identite : indisponible —', r.stderr.strip()[-200:]); return None
        q = json.loads(r.stdout.strip().splitlines()[-1]); return [q[str(i)] for i in range(1, len(images))]


def identite(images):
    """cosinus d'identite (InsightFace) du temoin contre chaque rendu, si TETE_ID_PYTHON designe un python qui l'a ; sinon None"""
    py = os.environ.get('TETE_ID_PYTHON')
    if not py or len(images) < 2: return None
    with tempfile.TemporaryDirectory() as d:
        L = []
        for i, im in enumerate(images): p = Path(d) / f'{i:04d}.png'; Image.fromarray(im).save(p); L.append(p.as_posix())
        r = subprocess.run([py, '-I', str(T / 'banc_identite.py'), *L], capture_output=True, text=True, encoding='utf-8', errors='replace')
        if r.returncode: print('identite : indisponible —', r.stderr.strip()[-200:]); return None
        return json.loads(r.stdout.strip().splitlines()[-1])


# --- banc -----------------------------------------------------------------------------------------------------------

def refuse_si_vu(R, temoin):
    """le temoin ne doit pas avoir servi : ni par son nom, ni par son contenu"""
    rg = json.loads((Path(R) / 'reglages.json').read_text(encoding='utf-8')); h = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
    vus = [Path(x) for x in [*(rg.get('vues') or {}).values(), *(rg.get('photos_corps') or [])]]
    ht = h(temoin)
    if Path(temoin).name.lower() in {str(p).lower() for p in rg.get('photos', [])} or any(p.is_file() and h(p) == ht for p in vus):
        raise ValueError(f'{Path(temoin).name} a servi a construire la tete : choisir une autre photo')


def recadre(photo, L, n=1024):
    """(image n x n entre 0 et 1, matrice) : le visage au centre, avec une marge"""
    import cv2
    h = L[list(CONTOUR)]; c = (np.nanmin(h, 0) + np.nanmax(h, 0)) / 2; s = n / (float(np.nanmax(np.nanmax(h, 0) - np.nanmin(h, 0))) * 1.6); M = np.array([[s, 0, n / 2 - s * c[0]], [0, s, n / 2 - s * c[1]]])
    return cv2.warpAffine(photo, M, (n, n), flags=cv2.INTER_AREA).astype(np.float64) / 255, M


def tete_lue(f, detecte, rendre):
    """(tete chargee, ses reperes 3D dans les deux sens de lecture) : ne depend pas de la photo temoin"""
    A = charge(f); return A, reperes_3d(A, detecte, rendre, tous=True)


def bon_sens(E, photo, Lp, couleur, NS):
    """E : [(ecart, rang, (R, t, foc, K, rgb, a, z, im, Lr))], un par sens de lecture. Le detecteur lit aussi un visage a l'envers et ses reperes tombent alors presque juste : l'identite (en couleur) ou le relief (maillage) departage"""
    E = sorted(e for e in E if e[0] <= MAL_POSE)
    if len(E) > 1 and np.degrees(np.arccos(np.clip((np.trace(E[0][2][0] @ E[1][2][0].T) - 1) / 2, -1, 1))) > 60:
        I = identite_locale([photo, *(e[2][7] for e in E)], [Lp, *(e[2][8] for e in E)]) if couleur else None
        if I and max(I) - min(I) > .1: return E[int(np.argmax(I))][2]
        N = [BR.relief(e[2][6], e[2][5], e[2][3], *NS) for e in E] if NS else []
        if N and all(N) and max(x[0] for x in N) - min(x[0] for x in N) > 4: return E[int(np.argmin([x[0] for x in N]))][2]
    return E[0][2]


def juge(L, photo, hw, temoin_L, sortie, detecte, rendre=None, f_exif=None, n=1024, fin=None, hors=(), relief=None, gardes=None, vus=None):
    """L : [(etiquette, fichier)]. Ecrit sortie/resultats.json, planche.jpg et aveugle.jpg ; renvoie le rapport
    detecte : releve rapide des vues de recherche ; fin : releve note, le meme pour la photo et les rendus ; vus : {fichier: tete_lue(...)} deja faits, repris d'une photo a l'autre"""
    import cv2
    fin = fin or detecte
    rendre_, nom_rendu = moteur_de_rendu() if rendre is None else (rendre, 'fourni')
    Lw = temoin_L; p, M = recadre(photo, Lw, n); s = M[0, 0]; Lp = Lw * s + M[:, 2]
    x = fin([(p * 255).astype(np.uint8)])[0]
    if x is not None: Lp = x                                             # meme methode des deux cotes
    sortie = Path(sortie); sortie.mkdir(parents=True, exist_ok=True); res, rendus = [], []; NS = relief(p, sortie) if relief else None; iod = np.linalg.norm(np.nanmean(Lp[[362, 263]], 0) - np.nanmean(Lp[[33, 133]], 0))
    for etiquette, f in L:
        r = dict(nom=etiquette, fichier=Path(f).as_posix())
        try:
            A, lus = (vus or {}).get(str(f)) or tete_lue(f, detecte, rendre_); C = []
            for P in lus:
                try: C.append((pose(P, Lw, hw, f_exif, cout=True)[3], P))
                except (ValueError, np.linalg.LinAlgError): pass
            if not C: raise ValueError('aucun visage trouve sur les rendus')
            E = []
            for _, P in sorted(C, key=lambda x: x[0]):                       # chaque sens de lecture va jusqu'au rendu : celui qui tombe le mieux sur la photo est garde
                bon = None
                for passe in range(5):
                    R, t, foc = pose(P, Lw, hw, f_exif)
                    K = np.array([[foc * s, 0, s * hw[1] / 2 + M[0, 2]], [0, foc * s, s * hw[0] / 2 + M[1, 2]], [0, 0, 1.]])
                    rgb, a, z = rendre_(A, R, t, K, n); im = (rgb * 255).astype(np.uint8); Lr = fin([im])[0]
                    if Lr is None: break                                 # visage perdu en recalant : la derniere pose reussie reste
                    bon = (R, t, foc, K, rgb, a, z, im, Lr)
                    if passe and (passe == 4 or ecarts(Lr, Lp)['global_pct'] < 6): break
                    Q = releve(Lr, a, z, R, t, K); P = np.where(np.isfinite(Q), Q, P)      # reperes 3D releves sous l'angle du temoin ; encore si la pose reste mauvaise
                if bon: E.append((ecarts(bon[-1], Lp)['global_pct'], len(E), bon))
            if not E: raise ValueError('visage non detecte sur le rendu au point de vue du temoin')
            if min(E)[0] > MAL_POSE: raise ValueError(f'tete mal posee sur la photo ({min(E)[0]:.0f} % d ecart) : pas de note')
            R, t, foc, K, rgb, a, z, im, Lr = bon_sens(E, (p * 255).astype(np.uint8), Lp, A['couleur'], NS)
            r.update(ecarts(Lr, Lp), largeurs=largeurs(Lr, Lp), couleur=A['couleur'], focale_px=round(foc), focale_exif=bool(f_exif))
            r.update(apparence(rgb, a, p, Lp) if A['couleur'] else {'couverture_pct': apparence(rgb, a, p, Lp).get('couverture_pct')})
            if 'T' in A: z, a = BR.profondeur(A['T'], R, t, K, n)          # maillage : profondeur exacte, sans le flou des points
            r['abime_pct'] = BR.sante(z, a, K, Lr, CONTOUR) if 'T' in A else None; r['abime'] = bool((r['abime_pct'] or 0) > BR.ABIME)
            if NS:
                q = BR.relief(z, a, K, *NS); r['relief_deg'], r['relief_median_deg'] = q or (None, None)
                r['manque_pct'] = BR.manque(a, NS[1], iod); r['contour_pct'] = BR.contour(a, NS[1], iod, BR.coque(Lp, CONTOUR, n, int(.15 * iod)))
            if gardes is not None: gardes[etiquette] = dict(im=im, z=z, a=a, K=K, L=Lr, Lp=Lp, N=None if not NS else NS[0], seg=None if not NS else NS[1])
            rendus.append((r, im, Lr))
        except Exception as e: r['echec'] = f'{type(e).__name__} : {e}'
        res.append(r); print(etiquette, ':', r.get('echec') or 'rendu et note', flush=True)
    tous = [(p * 255).astype(np.uint8), *(x[1] for x in rendus)]
    for cle, vals in (('identite', identite(tous) or identite_locale(tous, [Lp, *(x[2] for x in rendus)])), ('face_alignment_pct', second_juge(tous, [Lp, *(x[2] for x in rendus)]))):
        for x, v in zip(rendus, vals or []): x[0][cle] = v if cle != 'identite' or x[0]['couleur'] else None      # un maillage gris n'a pas la peau de la personne
    res += list(hors); res.sort(key=lambda r: ('echec' in r, r.get('global_pct', 0)))
    p8 = (p * 255).astype(np.uint8)
    planche([('Temoin', p8)] + [(r['nom'], im) for r, im, _ in sorted(rendus, key=lambda x: x[0]['global_pct'])], sortie / 'planche.jpg')
    melange = random.sample(rendus, len(rendus)); lettres = [chr(65 + i) for i in range(len(melange))]     # ordre sans lien avec les notes
    planche([('Temoin', p8)] + [(l, x[1]) for l, x in zip(lettres, melange)], sortie / 'aveugle.jpg')
    rapport = dict(rendu=nom_rendu, independant=True, preuve_identite=False, resultats=res,
                   aveugle={l: x[0]['nom'] for l, x in zip(lettres, melange)},
                   reserve='Les reperes ramenent les visages vers une moyenne : l’ecart ecarte les echecs francs mais ne departage pas deux bonnes tetes. Ne rien conclure sous un point, comparer les largeurs et regarder la planche.')
    (sortie / 'resultats.json').write_text(json.dumps(rapport, indent=1, ensure_ascii=False), encoding='utf-8')
    return rapport


def classe(R, ordre):
    """classement fait a l'aveugle (lettres, de la plus ressemblante a la moins) : note dans dernier.json et classements.jsonl"""
    d = dernier(R)
    if not d or not d.get('aveugle'): raise ValueError('aucune planche à classer : relancer le banc')
    ordre = [str(x).upper() for x in ordre]
    if sorted(ordre) != sorted(d['aveugle']): raise ValueError('donner chaque lettre une fois : ' + ' '.join(sorted(d['aveugle'])))
    d['classement'] = [d['aveugle'][x] for x in ordre]
    (Path(R) / 'banc/dernier.json').write_text(json.dumps(d, ensure_ascii=False), encoding='utf-8')
    with (Path(R) / 'banc/classements.jsonl').open('a', encoding='utf-8') as f:
        f.write(json.dumps({'date': time.strftime('%Y-%m-%d %H:%M'), 'temoin': d.get('temoin'), 'classement': d['classement']}, ensure_ascii=False) + '\n')
    return d


def planche(cases, chemin):
    """vignettes titrees, quatre par ligne"""
    import cv2
    bandes = []
    for titre, im in cases:
        x = cv2.copyMakeBorder(cv2.resize(im, (384, 384), interpolation=cv2.INTER_AREA), 34, 0, 0, 0, cv2.BORDER_CONSTANT, value=(24, 24, 24))
        cv2.putText(x, titre.encode('ascii', 'ignore').decode()[:36], (8, 23), cv2.FONT_HERSHEY_SIMPLEX, .55, (245, 245, 245), 1, cv2.LINE_AA); bandes.append(x)
    bandes += [np.zeros_like(bandes[0])] * (-len(bandes) % 4)
    Image.fromarray(np.concatenate([np.concatenate(bandes[i:i + 4], 1) for i in range(0, len(bandes), 4)], 0)).save(chemin, quality=90)


def temoin_reperes(temoin, D):
    """reperes affines de la photo temoin par mp_vue.py (le meme releve que le reste de l'atelier)"""
    D.mkdir(parents=True, exist_ok=True); j = D / 'job.json'; (D / 'mp.json').unlink(missing_ok=True)
    j.write_text(json.dumps({'temoin': {'photo': Path(temoin).as_posix(), 'dossier': D.as_posix()}}), encoding='utf-8')
    r = subprocess.run([_ch.CH['MP_PYTHON'], '-I', str(T / 'mp_vue.py'), str(j)], capture_output=True, text=True, encoding='utf-8', errors='replace')
    if not (D / 'mp.json').exists(): raise ValueError('visage non detecte sur la photo temoin ' + (r.stdout + r.stderr)[-300:])
    q = json.loads((D / 'mp.json').read_text())['temoin']; return np.array(q['L'], float), q['hw']


def dernier(R):
    try: return json.loads((Path(R) / 'banc/dernier.json').read_text(encoding='utf-8'))
    except (OSError, ValueError): return None


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument('tete', type=Path); a.add_argument('temoin', type=Path); a.add_argument('--actif', action='append', default=[])
    a.add_argument('--lancer', default=''); a.add_argument('--seulement', action='store_true'); a = a.parse_args(argv)
    R, temoin = a.tete.resolve(), a.temoin.resolve(); refuse_si_vu(R, temoin)
    for m in filter(None, a.lancer.split(',')):
        print(f'lancement : {m}', flush=True)
        r = subprocess.run([sys.executable, '-I', '-u', '-X', 'utf8', str(T / 'moteurs.py'), str(R), m, json.dumps(__import__('moteurs').gardes(R).get(m, {}))])
        if r.returncode: print(f'{m} : echec, on continue', flush=True)
    L = ([] if a.seulement else actifs(R, R.name)) + [tuple(x.split('=', 1)) for x in a.actif]
    hors = [] if a.seulement else muets(R)
    if not L: sys.exit('rien a comparer : creer des splats, un export OBJ ou lancer des moteurs')
    cle = f"{temoin.stem}-{hashlib.sha1(temoin.read_bytes()).hexdigest()[:8]}"; D = R / 'banc' / cle; shutil.rmtree(D, ignore_errors=True)
    Lw, hw = temoin_reperes(temoin, D)
    try:
        from focale_exif import focale; q, _ = focale(temoin); f = q['f_px'] if q else None
    except Exception: f = None
    photo = np.asarray(ImageOps.exif_transpose(Image.open(temoin)).convert('RGB'))
    rapport = juge(L, photo, hw, Lw, D, detecteur_mediapipe, f_exif=f, fin=detecteur_fin, hors=hors, relief=temoin_relief)
    (R / 'banc/dernier.json').write_text(json.dumps(rapport | {'temoin': temoin.name, 'dossier': cle}, ensure_ascii=False), encoding='utf-8')
    print(f'BANC_FINI={D.as_posix()}')


if __name__ == '__main__':
    sys.path.insert(0, str(T))
    try: main()
    except ValueError as e: sys.exit(str(e))
