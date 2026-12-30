"""Labo : diagnostic chiffre d'un nuage de splats, et essai isole d'un fix ecrit a la demande (labo_isole.py). worker, -I.
usage : labo.py <travail.json>      travail.json : {"tete": dossier, "entree": .splat affiche, "sortie": dossier, "fix": null | {"code" ou "recette", "reglages", "zones", "titre"}}
ecrit rapport.json, planche.jpg (face, 3/4, profil, arriere) et, avec un fix, resultat.splat. L'entree n'est jamais modifiee.
Les ecarts de relief sont lus contre la tete ajustee sur la photo : une estimation, pas une mesure de la personne."""
import json, os, re, subprocess, sys
from pathlib import Path
import numpy as np
T = Path(__file__).parent; sys.path.insert(0, str(T))
import equerre as Q, splats_fusion as F, splats_pile as P
from labo_isole import relit
DUREE = 120; VUES = ((0, 'front'), (40, '3/4 (40 deg)'), (90, 'profile (90 deg)'), (150, 'back (150 deg)')); NEZ_MM = 6      # d'un moteur complet a l'autre, 1 a 4 mm : au-dela de 6, le relief est suspect
VISAGE = ('forehead', 'brow', 'eye', 'nose', 'cheekbone', 'cheek', 'lips', 'chin')
APPUI = ('cheek', 'cheekbone', 'forehead', 'jaw')
RECETTES = sorted(p.stem for p in (T / 'recettes').glob('*.py'))


def valide(f):
    """demande de fix ramenee a ce qui existe"""
    if not isinstance(f, dict): raise ValueError('fix illisible')
    if f.get('recette') is not None:
        if f['recette'] not in RECETTES: raise ValueError('recette inconnue')
        code = (T / 'recettes' / (f['recette'] + '.py')).read_text(encoding='utf-8')
    else: code = f.get('code')
    relit(code); r = f.get('reglages') or {}; Z = [z for z in f.get('zones') or [] if z in P.AVANT]
    if not isinstance(r, dict) or len(r) > 20 or not all(re.fullmatch(r'\w{1,40}', k) and isinstance(v, (int, float, bool)) for k, v in r.items()): raise ValueError('réglages : des nombres seulement')
    return {'recette': f.get('recette'), 'code': code, 'reglages': r, 'zones': Z, 'titre': re.sub(r'[^\w ,.+-]', '', str(f.get('titre') or 'fix'))[:60]}


# ---- ce que la photo et la tete ajustee disent

def contexte(H):
    """photo, zones, camera, et profondeur de la tete ajustee vue de la photo"""
    import cv2, fix_tete as X
    from flame_outils import F as FACES; from PIL import Image, ImageOps; from studio_serveur import chemin_photo
    S = P.photo(H); raw = X.brut(H); v = X.principale(raw); V = np.load(raw / v / 'cam_tete.npz')['Xc'].astype(np.float64); K = S['K']; h, l = S['lab'].shape; w = P.sommets((V - S['o']) @ S['R']); uv = V[:, :2] / V[:, 2:] * K[0, 0] + K[:2, 2]
    z0 = V[:, 2].min(); g = F.poids_image(uv, FACES, {'nez': w['nez'], 'z': (V[:, 2] - z0) / 2 + .05}, h, l)['z']; S['guide'] = np.where(g > .045, (g - .05) * 2 + z0, np.nan)
    p = chemin_photo(X.reglages(H), v, Path(H).name); s = np.load(raw / v / 'sapiens_raw_0.npz'); a, b = (int(x) for x in s['crop_xy']); y, x = s['seg'].shape; S['photo'] = None; m = raw / v / 'mp.json'; S['reperes'] = (np.array(next(iter(json.loads(m.read_text(encoding='utf-8')).values()))['L'], np.float64)[:, :2] - [a, b]) / max(1, round(max(y, x) / 1600)) if m.is_file() else None
    if p: im = np.asarray(ImageOps.exif_transpose(Image.open(p)).convert('RGB').crop((a, b, a + x, b + y))); S['photo'] = cv2.resize(im, (l, h), interpolation=cv2.INTER_AREA) / 255.
    n = S['lab'] % 100; S['zone'] = np.where(S['lab'] < 0, -1, n); return S


def lisse(x, m, s):
    from scipy.ndimage import gaussian_filter
    return gaussian_filter(np.where(m, x, 0.), s) / np.maximum(gaussian_filter(m.astype(float), s), 1e-3)


def redresse(e, appui):
    """ecart sans le decalage ni l'inclinaison d'ensemble, lus sur le front, les joues et la machoire : le calage de la tete ajustee n'est pas un defaut du nuage"""
    y, x = np.mgrid[:e.shape[0], :e.shape[1]] / max(e.shape); A = np.stack([x, y, np.ones_like(x)], -1); k = appui.copy(); p = np.zeros(3)
    for _ in range(4): p = np.linalg.lstsq(A[k], e[k], rcond=None)[0]; d = np.abs(e - A @ p); k = appui & (d < 2.5 * np.median(d[appui]) + 1e-4)
    return e - A @ p


def raide(G, q):
    """pixels au bord du visage, ou un pixel d'ecart vaut des centimetres : illisibles pour le relief"""
    g = np.hypot(*np.gradient(np.where(np.isfinite(G), G, 0.))); return g > np.percentile(g[q], 85)


def etirement(z, a, G, zone):
    """(etirement, plan) du visage contre la tete ajustee. 1 : juste ; None : illisible"""
    t = F.etirement(z, G, (a > .8) & np.isfinite(G) & np.isin(zone, [P.AVANT.index(k) for k in VISAGE]))
    return t[:2] if t and t[2] > .5 and t[3] < .004 and .5 < t[0] < 2.5 else None


# ---- mesures

def saillie(z, ok, zone):
    """longueur du nez vers la camera, depuis les joues et les levres, mm"""
    n = P.AVANT.index; a, b = ok & (zone == n('nose')), ok & np.isin(zone, [n('cheek'), n('cheekbone'), n('lips')])
    return float(np.median(z[b]) - np.percentile(z[a], 2)) * 1000 if min(a.sum(), b.sum()) > 50 else None


def mesures(N, S, tourne=None):
    """par zone : vide (%), avance (mm, + : sort plus que la tete ajustee), ecart de relief (mm), ecart de couleur avec la photo (/255)"""
    c, z, a = S['vue'](N); zone, G = S['zone'], S['guide']; plein = a > .8; ok = plein & np.isfinite(G); n = P.AVANT.index; appui = ok & np.isin(zone, [n(k) for k in APPUI])
    e = np.where(ok, G - z, 0.); e = redresse(e, appui) if appui.sum() > 500 else e - np.median(e[ok]) if ok.any() else e; e2 = lisse(e, ok, 3 / S['px_mm']) * 1000; pli = np.abs(z - lisse(z, plein, 2 / S['px_mm'])) * 1000; Z = {}
    bord = raide(G, ok) if ok.sum() > 500 else np.zeros_like(ok)
    for i, nom in enumerate(P.AVANT):
        m = zone == i
        if m.sum() < 200: continue
        q = m & ok & ~bord; d = {'empty_pct': round(100 * float((~plein[m]).mean()), 1)}
        if q.sum() > 100 and nom not in ('hair', 'neck', 'ear'): d |= {'forward_mm': round(float(np.median(e2[q])), 1), 'depth_error_mm': round(float(np.percentile(np.abs(e2[q]), 90)), 1), 'crease_mm': round(float(np.percentile(pli[q], 97)), 2)}
        if S['photo'] is not None and (m & plein).sum() > 100: d['colour_255'] = round(float(np.abs(c - S['photo'])[m & plein].mean()) * 255, 1)
        Z[nom] = d
    nez, juste = saillie(z, plein, zone), saillie(G, np.isfinite(G), zone); r = {'zones': Z, 'points': len(N['P'])}
    if nez and juste: r['nose_mm'], r['nose_expected_mm'] = round(nez, 1), round(juste, 1)
    if t := etirement(z, a, G, zone): r['depth_stretch'] = round(t[0], 2)
    if q := Q.lit(z, a, S['K'], S['px_mm'], S.get('reperes')): r['face_axis'] = {'leans_sideways': round(q['penche'], 2), 'twisted': round(q['tordu'], 2), 'turn_deg': round(q['tour_deg']), **{k + '_line_mm': round(60 * v, 1) for k, v in q['lignes'].items()}, 'refused': Q.refus(q, t[0] if t else np.nan)}      # ecart de profondeur d'un cote a l'autre, sur 60 mm
    if tourne: r['holes_pct'] = {str(g): trous(tourne(N, g)[1]) for g in (-40, 40)}
    return r


def trous(a):
    from scipy.ndimage import binary_closing, binary_fill_holes
    s = binary_fill_holes(binary_closing(a > .5, iterations=5)); return round(100 * float((s & (a < .5)).sum() / max(s.sum(), 1)), 1)


def defauts(M):
    """ce qui sort de l'ordinaire, en clair ; vide ne veut pas dire parfait"""
    L = []
    e = M.get('depth_stretch', 1)
    if not .9 <= e <= 1.1: L.append({'zone': 'face', 'what': f"Whole face {'stretched' if e > 1 else 'flattened'} in depth: {e} times the fitted head", 'try': ['recette_profondeur']})
    if 'face_axis' in M and not (q := M['face_axis'])['refused']: L.append({'zone': 'face', 'what': f"Whole face leaning or twisted in depth: one side {abs(max((q[k + '_line_mm'] for k in Q.LIGNES), key=abs))} mm deeper", 'try': ['recette_equerre']})
    if 'nose_mm' in M and abs(d := M['nose_mm'] - M['nose_expected_mm']) > NEZ_MM: L.append({'zone': 'nose', 'what': f"Nose too {'long' if d > 0 else 'flat'} in profile: {M['nose_mm']} mm, about {M['nose_expected_mm']} expected", 'try': ['recette_relief']})
    for n, d in M['zones'].items():
        if n not in ('hair', 'neck', 'ear') and d['empty_pct'] > 5: L.append({'zone': n, 'what': f"{d['empty_pct']} % of this zone is empty", 'try': ['completer_facelift', 'completer_avatar']})
        if n in ('lips', 'chin', 'brow', 'forehead', 'jaw') and abs(d.get('forward_mm', 0)) > 5: L.append({'zone': n, 'what': f"Sits {abs(d['forward_mm'])} mm too {'far forward' if d['forward_mm'] > 0 else 'deep'}", 'try': ['recette_relief'] if n == 'lips' else []})
        if d.get('colour_255', 0) > 25 and n not in ('hair', 'neck'): L.append({'zone': n, 'what': f"Colour far from the photo ({d['colour_255']}/255)", 'try': ['visage_sapiens', 'visage_sharp']})
    if max(M.get('holes_pct', {'': 0}).values()) > 4: L.append({'zone': 'sides', 'what': f"Holes when the head turns: {M['holes_pct']} %", 'try': ['completer_facelift', 'completer_avatar']})
    return L


def avis(A, B, zones):
    """avant A, apres B. « better » : la zone visee gagne et rien d'autre ne se degrade. Le regard de l'utilisateur tranche."""
    gains, pertes = [], []
    def compare(nom, a, b, pas, vise):
        if a is None or b is None: return
        if b < a - pas and vise: gains.append(f'{nom}: {a} -> {b}')
        elif b > a + pas: pertes.append(f'{nom}: {a} -> {b}')
    if 'nose_mm' in A and 'nose_mm' in B: compare('nose length error, mm', *(round(abs(x['nose_mm'] - x['nose_expected_mm']), 1) for x in (A, B)), 1.5, not zones or 'nose' in zones)
    if 'depth_stretch' in A and 'depth_stretch' in B: compare('depth stretch error, %', *(round(abs(x['depth_stretch'] - 1) * 100) for x in (A, B)), 5, True)
    if 'face_axis' in A and 'face_axis' in B and abs(A['face_axis']['turn_deg']) <= Q.TOUR:
        for k in ('leans_sideways', 'twisted'): compare(f'face {k}, beyond natural', *(round(max(abs(x['face_axis'][k]) - Q.NATUREL, 0.), 2) for x in (A, B)), .03, True)
    for n in A['zones']:                                        # relief de la machoire non juge : sous les cheveux, la tete ajustee s'ecarte de 9 a 15 mm de tous les moteurs
        a, b = A['zones'][n], B['zones'].get(n, {}); v = not zones or n in zones
        for k, p in (('depth_error_mm', 1.5), ('empty_pct', 2.), ('colour_255', 2.), ('crease_mm', .4)): (n, k) != ('jaw', 'depth_error_mm') and compare(f'{n} {k}', a.get(k), b.get(k), p, v and k != 'crease_mm')
    for k in A.get('holes_pct', {}): compare(f'holes at {k} deg, %', A['holes_pct'][k], B['holes_pct'][k], 1., not zones)
    return {'verdict': 'worse' if pertes and not gains else 'mixed' if pertes else 'better' if gains else 'no clear change', 'gains': gains, 'losses': pertes}


# ---- images

def camera_libre(S, l=600, h=680):
    """(nuage, angle) -> image et opacite, en tournant autour de la tete"""
    import gsplat_env, torch; from gsplat import rasterization
    t = lambda x: torch.from_numpy(np.asarray(x, np.float32)).cuda()
    def pose(g):
        a = np.radians(g); c, s = np.cos(a), np.sin(a); o = np.array([s * 1.1, .02, c * 1.1]); z = -o / np.linalg.norm(o); x = np.cross(z, [0, 1, 0]); x /= np.linalg.norm(x); M = np.stack([x, np.cross(z, x), z]); E = np.eye(4); E[:3, :3] = M @ S['R'].T; E[:3, 3] = -M @ (o + S['R'].T @ S['o']); return E
    def vue(N, g):
        E = pose(g)
        with torch.no_grad(): r, al, _ = rasterization(t(N['P']), t(N['q']), t(N['s']), t(N['o']), t(N['c']), t(E)[None], t([[1500, 0, l / 2], [0, 1500, h / 2], [0, 0, 1]])[None], l, h, near_plane=.01, packed=False, backgrounds=t([[.09, .1, .13]]))
        return (r[0].clamp(0, 1).cpu().numpy() * 255).astype(np.uint8), al[0, ..., 0].cpu().numpy()
    vue.place = lambda X, g: (lambda Y: Y[:, :2] / Y[:, 2:] * 1500 + [l / 2, h / 2])(X @ pose(g)[:3, :3].T + pose(g)[:3, 3]); return vue


def planche(L, vue, f, titre, axes=None):
    from PIL import Image, ImageDraw, ImageFont
    q = lambda s: ImageFont.load_default(s); g = Image.new('RGB', (2400, 56 + 724 * len(L)), (11, 14, 18)); d = ImageDraw.Draw(g); d.text((12, 12), titre, font=q(28), fill='white')
    for i, (t, N) in enumerate(L):
        d.text((12, 60 + i * 724), t, font=q(26), fill=(120, 225, 196))
        for j, (a, n) in enumerate(VUES): g.paste(Image.fromarray(vue(N, a)[0]), (600 * j, 100 + i * 724)); d.text((600 * j + 12, 104 + i * 724), n, font=q(20), fill=(160, 170, 185))
        for j, (a, _) in enumerate(VUES[:2]):                         # axe du visage et lignes des yeux, du nez, de la bouche
            if not (axes and axes[i]): continue
            X = axes[i]['points']; p = vue.place(np.nan_to_num(X), a) + [600 * j, 100 + i * 724]; c = lambda I: [tuple(p[k]) for k in I if np.isfinite(X[k]).all()]
            d.line(c((10, 8, 6, 4, 2, 0, 17, 175)), fill=(255, 210, 90), width=3)
            for k, I in (('eyes', (33, 133, 168, 362, 263)), ('nose', (129, 2, 358)), ('mouth', (61, 0, 291))): q_ = c(I); d.line(q_, fill=(110, 220, 255), width=3); d.text((q_[-1][0] + 8, q_[-1][1] - 12), f"{60 * axes[i]['lignes'][k]:+.0f} mm", font=q(20), fill=(110, 220, 255))
    g.save(f, quality=88)


# ---- essai

def guide_cale(S, z, a):
    """profondeur de la tete ajustee, remise au decalage et a l'inclinaison du nuage : ce qui reste est une difference de forme"""
    G = S['guide']; ok = (a > .8) & np.isfinite(G); appui = ok & np.isin(S['zone'], [P.AVANT.index(k) for k in APPUI])
    if appui.sum() < 500: return np.full(G.shape, np.nan)
    e = np.where(ok, z - G, 0.); return np.where(np.isfinite(G), G + e - redresse(e, appui), np.nan)


def donnees(N, S):
    """ce que recoit corrige(N, S, r), en plus du nuage"""
    from scipy.ndimage import map_coordinates
    K = S['K']; c, z, a = S['vue'](N); t = etirement(z, a, S['guide'], S['zone']) or (np.nan, np.full(3, np.nan)); q = Q.lit(z, a, K, S['px_mm'], S.get('reperes')); eq = {'equerre': np.array([q['penche'], q['tordu'], Q.NATUREL, Q.HAUT]), 'equerre_centre': q['centre'], 'equerre_u': q['u'], 'equerre_v': q['v']} if q else {}; px = N['P'][:, :2] / N['P'][:, 2:] * K[0, 0] + K[:2, 2]; ij = [px[:, 1], px[:, 0]]; h, l = z.shape; prend = lambda x, o=0: map_coordinates(x, ij, order=o, mode='constant', cval=-1); dans = ((px >= 0) & (px <= [l - 1, h - 1])).all(1) & (N['P'][:, 2] > 0)
    return {**eq, 'equerre_refus': np.array(Q.refus(q, t[0]) or ''), 'etirement': t[0], 'plan': t[1], 'px': px, 'px_mm': S['px_mm'], 'K': K, 'tourne_deg': float(np.degrees(np.arccos(np.clip(-S['R'][2, 2], -1, 1)))), 'tete': (N['P'] - S['o']) @ S['R'], 'zone': np.where(dans, prend(S['zone'].astype(float)), -1).astype(int), 'gauche': np.where(dans, prend((S['lab'] >= 100).astype(float)), 0) > .5, 'surface': np.where(dans, prend(z.astype(float)), np.nan), 'noms': np.array(P.AVANT),
            'im_z': z, 'im_a': a, 'im_c': c, 'im_zone': S['zone'], 'im_guide': guide_cale(S, z, a), **({'im_photo': S['photo']} if S['photo'] is not None else {})}


def isole(N, S, f, O):
    """le code tourne dans un autre programme, sur des copies"""
    e, c, r, s = (O / n for n in ('isole_entree.npz', 'code.py', 'reglages.json', 'isole_sortie.npz')); np.savez(e, **{'N_' + k: N[k] for k in 'Pcosq'}, **{'S_' + k: v for k, v in donnees(N, S).items()}); c.write_text(f['code'], encoding='utf-8'); r.write_text(json.dumps(f['reglages']), encoding='utf-8')
    env = {k: os.environ[k] for k in ('SYSTEMROOT', 'TEMP', 'TMP', 'NUMBER_OF_PROCESSORS') if k in os.environ}
    try:
        try: p = subprocess.run([sys.executable, '-I', '-X', 'utf8', str(T / 'labo_isole.py'), str(e), str(c), str(r), str(s)], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=DUREE, env=env, cwd=O)
        except subprocess.TimeoutExpired: raise ValueError(f'Fix arrêté : plus de {DUREE} secondes')
        if p.returncode == 3: raise ValueError('Fix sans objet : ' + (p.stderr.strip().splitlines() or ['sans raison'])[-1])
        if p.returncode: raise ValueError('Fix refusé : ' + (p.stderr.strip().splitlines() or ['arrêt sans message'])[-1][:300])
        with open(s, 'rb') as x: return {k: np.lib.format.read_array(x, allow_pickle=False).astype(np.float64) for k in ('P', 'c', 'o', 's', 'q')}
    finally: e.unlink(missing_ok=True); s.unlink(missing_ok=True)


def vers_camera(N, s, Q, t):
    from scipy.spatial.transform import Rotation
    return {**N, 'P': (N['P'] - t) @ Q / s, 's': N['s'] / s, 'q': (Rotation.from_matrix(Q.T) * Rotation.from_quat(N['q'][:, [1, 2, 3, 0]])).as_quat()[:, [3, 0, 1, 2]]}


def visage(S, f):
    """visage redresse en 112 x 112, pour verifier qu'une autre photo montre une autre personne"""
    import cv2
    if S['photo'] is None: return False
    z, g = S['zone'], S['lab'] >= 100; n = P.AVANT.index; c = lambda m: np.array(np.nonzero(m)[::-1], float).mean(1); y, x = np.nonzero(z == n('lips')); ny, nx = np.nonzero(z == n('nose'))
    if min(len(x), len(nx)) < 50 or not ((z == n('eye')) & g).any() or not ((z == n('eye')) & ~g).any(): return False
    b = np.percentile(x, 4), np.percentile(x, 96); A = np.array([c((z == n('eye')) & ~g), c((z == n('eye')) & g), [np.median(nx), np.percentile(ny, 80)], [b[0], np.median(y)], [b[1], np.median(y)]], np.float32); B = np.array([[38.3, 51.7], [73.5, 51.5], [56., 71.7], [41.5, 92.4], [70.7, 92.2]], np.float32)
    M = cv2.estimateAffinePartial2D(A, B, method=cv2.LMEDS)[0]
    if M is None: return False
    return bool(cv2.imwrite(str(f), cv2.warpAffine((S['photo'][..., ::-1] * 255).astype(np.uint8), M, (112, 112), flags=cv2.INTER_AREA)))


def principal(j):
    import fix_tete as X; from calage_rayons import ecrire_ply; from segmente import lit_splat
    R, O = Path(j['tete']), Path(j['sortie']); O.mkdir(parents=True, exist_ok=True); f = valide(j['fix']) if j.get('fix') else None; m = X.reglages(R).get('splats_moteur'); H = X.appui(R)
    A = lit_splat(j['entree'])[1]; A = {k: v.astype(np.float64) for k, v in A.items()}; k = (A['o'] > .004) & (A['s'] > 0).all(1) & np.isfinite(A['P']).all(1); A = {n: v[k] for n, v in A.items()}; T_ = X.vers_ecran(R, H, m); N = vers_camera(A, *T_); S = contexte(H); vue = camera_libre(S)
    a = mesures(N, S, vue); r = {'before': a, 'problems': defauts(a), 'face': visage(S, O / 'visage.png'), 'metric_validated': False}; L = [('Before', N)]
    if f:
        M = isole(N, S, f, O); b = mesures(M, S, vue); t = O / 'calcul.ply'; ecrire_ply(t, *(M[k] for k in ('P', 'c', 'o', 's', 'q')))
        try: X.ecrit(t, O, *T_)
        finally: t.unlink(missing_ok=True)
        (O / 'resultat.ply').unlink(missing_ok=True); r |= {'after': b, 'remaining': defauts(b), **avis(a, b, f['zones'])}; L.append((f"After · {f['titre']} · {json.dumps(f['reglages'])}", M))
    axes = [Q.lit(*S['vue'](n)[1:], S['K'], S['px_mm'], S['reperes']) for _, n in L] if f and f['recette'] == 'equerre' else None
    planche(L, vue, O / 'planche.jpg', f'Lab · {j.get("nom") or m} · one photo · direct splat render · estimate, not a measurement', axes); (O / 'rapport.json').write_text(json.dumps(r, indent=1), encoding='utf-8'); print('OK labo', r.get('verdict', len(r['problems'])))


if __name__ == '__main__':
    if len(sys.argv) != 2: sys.exit(__doc__)
    try: principal(json.loads(Path(sys.argv[1]).read_text(encoding='utf-8')))
    except ValueError as e: sys.exit(str(e))
