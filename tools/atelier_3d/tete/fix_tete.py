"""Fix de topologie : ils agissent sur le resultat (tete FLAME en maillage, ou splats), quel que soit le moteur qui l'a fait. worker, -I.
usage : fix_tete.py <dossier tete> <cle> [photos.json]
photos.json : [{chemin, focale}] photos ajoutees, pour nez_profil, contour_profil, peau_photos et profondeur_photos
Tete  : crane, sapiens_forme, balance, levres_teinte, peau_photo, peau_avatar, kandinsky         -> fix/<cle>/tete.glb, albedo.png
Splats : visage_sapiens, visage_sharp, completer_facelift, completer_avatar, completer_orbite360, net, fond, profondeur_photos                  -> fix/<cle>/resultat.splat, resultat.ply
La tete de base n'est jamais modifiee. L'autre moteur est cree d'abord s'il manque. Un fix sans effet s'arrete en le disant."""
import json, os, shutil, subprocess, sys
from pathlib import Path
import numpy as np
T = Path(__file__).parent; sys.path.insert(0, str(T))
TETE = ('crane', 'sapiens_forme', 'balance', 'levres_teinte', 'peau_photo', 'peau_avatar', 'kandinsky', 'nez_profil', 'contour_profil', 'peau_photos')
PLUS = {'nez_profil': ('nez_dos', 'dos', 1), 'contour_profil': ('visage_contour', 'contour', 1), 'peau_photos': ('peau_commune', None, 3)}      # (reglage de tete.py, copie gardee avant lui, photos ajoutees au moins)
FUSION = {'visage_sapiens': (None, 'sapiens1'), 'visage_sharp': (None, 'sharp'), **{f'completer_{m}': (m, None) for m in ('facelift', 'avatar', 'orbite360')}}      # (tete complete, visage) ; None : la base
SPLATS = (*FUSION, 'net', 'fond', 'profondeur_photos'); PHOTOS = (*PLUS, 'profondeur_photos')
FICHIERS = {'sapiens': 'tete_sapiens.ply', 'sapiens1': 'tete_sapiens.ply', 'sharp': 'tete_sharp.ply', 'avatar': 'avatar_photo.ply', 'facelift': 'tete_facelift.ply', 'orbite360': 'tete_orbite360.ply', 'match': 'tete_match.ply'}


def lance(*a, py=sys.executable, **env):
    r = subprocess.run([str(py), '-I', '-W', 'ignore', '-X', 'utf8', *map(str, a)], capture_output=True, text=True, encoding='utf-8', errors='replace', env={**os.environ, 'PYTHONIOENCODING': 'utf-8', **env})
    if r.returncode: sys.exit(f'{Path(str(a[0])).stem} : ' + ((r.stdout + r.stderr).strip()[-400:] or 'calcul en échec'))
    return r.stdout.strip()


def brut(R): return next(iter(Path(R).glob('travail/9F-bake-uv-*/forme.json'))).parent
def principale(raw): return json.loads((raw / 'forme.json').read_text(encoding='utf-8'))['principale']
def reglages(R): return json.loads((Path(R) / 'reglages.json').read_text(encoding='utf-8'))


# ---- tete en maillage : la forme bouge, ou la couleur change ; memes points, memes UV

def deplace(b, V, D, F):
    """GLB dont chaque point suit le sommet FLAME le plus proche. V : tete au repos ; D : deplacement par sommet"""
    from remplir_texture import lit_glb, ecrit_glb
    from sapiens_forme import normales
    from scipy.spatial import cKDTree
    j, B = lit_glb(b); L = [B[v.get('byteOffset', 0):v.get('byteOffset', 0) + v['byteLength']] for v in j['bufferViews']]; n0, n1 = normales(V, F), normales(V + D, F); arbre = cKDTree(V)
    def lit(i):
        a = j['accessors'][i]
        if a['componentType'] != 5126 or a['type'] != 'VEC3' or j['bufferViews'][a['bufferView']].get('byteStride', 12) != 12: raise ValueError('GLB inattendu')
        o = a.get('byteOffset', 0); return np.frombuffer(L[a['bufferView']], np.float32, a['count'] * 3, o).reshape(-1, 3).copy()
    def ecrit(i, X):
        a = j['accessors'][i]; o = a.get('byteOffset', 0); d = X.astype('<f4').tobytes(); x = L[a['bufferView']]; L[a['bufferView']] = x[:o] + d + x[o + len(d):]
    for m in j['meshes']:
        for p in m['primitives']:
            i = p['attributes']['POSITION']; P = lit(i); e, k = arbre.query(P)
            if np.median(e) > .002: raise ValueError('ce maillage ne suit pas la tête')
            P = P + D[k]; ecrit(i, P); j['accessors'][i].update(min=P.min(0).tolist(), max=P.max(0).tolist())
            if 'NORMAL' in p['attributes']:
                q = p['attributes']['NORMAL']; N = lit(q); s = np.sign((N * n0[k]).sum() or 1); N = N + s * (n1 - n0)[k]; ecrit(q, N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-9))
    return ecrit_glb(j, L)


def avec(R, O, cle):
    """la meme tete refaite a cote avec les photos ajoutees, ce seul reglage actif ; gardee tant que les photos ne changent pas"""
    import hashlib
    k, _, mini = PLUS[cle]; f = O / 'photos.json'; L = json.loads(f.read_text(encoding='utf-8')) if f.is_file() else []
    if len(L) < mini: sys.exit(f'Ce fix demande {mini} photo(s) en plus.')
    rg = reglages(R); ph = rg['vues'][principale(brut(R))]; fo = {Path(ph).name.lower(): (rg.get('focales') or {}).get(Path(ph).name.lower(), 'auto'), **{Path(x['chemin']).name.lower(): x.get('focale') or 'auto' for x in L}}
    P = [ph, *(x['chemin'] for x in L)]; e = hashlib.sha1(json.dumps([k, fo, [[p, Path(p).stat().st_size, Path(p).stat().st_mtime_ns] for p in P]]).encode()).hexdigest()[:10]; D = R / 'fix/photos' / e; H = D / R.name
    if not (H / 'textures/albedo.png').is_file():
        coupe = dict.fromkeys(('peau', 'mediane', 'paupieres', 'nez_forme', 'nez_dos', 'visage_contour', 'menton', 'levres_forme', 'peau_commune', 'corps', 'groom', 'cils', 'sourcils', 'humide', 'grain', 'pores', 'sr_photos', 'freeuv', 'visionneuse'), False)
        D.mkdir(parents=True, exist_ok=True); c = D / 'reglages.json'; c.write_text(json.dumps({**coupe, 'forme': rg.get('forme') or 'gnm', 'gnm': rg.get('forme') != 'p3d', 'relief': 0, 'texture': 2048, 'splats_moteur': 'non', k: True, 'focales': fo, 'sortie': D.as_posix()}), encoding='utf-8')
        print('tete refaite avec les photos ajoutees', flush=True); lance(T / 'tete.py', R.name, *P, '--config', c, '--principale', Path(ph).name)
    return H


def par_photos(R, O, cle):
    """deplacement lu sur les photos ajoutees : la difference avant / apres ce seul reglage, reportee sur la tete de base"""
    from studio_serveur import repere
    H = avec(R, O, cle); raw = brut(H); d = raw / principale(raw); a = d / f'cam_tete_repos_avant_{PLUS[cle][1]}.npz'
    if not a.is_file(): sys.exit('Ces photos ne permettent pas ce fix : essayer un profil net, sans cheveux devant.')
    A, B = (np.load(f)['Xc'].astype(np.float64) for f in (a, d / 'cam_tete_repos.npz')); return (B - A) @ repere(A)[1]


def forme(R, O, cle):
    """V, deplacement (m) et bilan"""
    from flame_outils import F
    from studio_serveur import repere
    raw = brut(R); X = np.load(raw / principale(raw) / 'cam_tete_repos.npz')['Xc'].astype(np.float64); o, R0 = repere(X); V = (X - o) @ R0
    if cle in PLUS: return V, F.astype(int), par_photos(R, O, cle), {}
    if cle == 'sapiens_forme':
        from sapiens_forme import correction
        c = correction(R, V)
        if c is None: sys.exit('Le relief Sapiens2 de la photo ne permet pas de corriger cette tête.')
        return V, F.astype(int), c[0], {'photos': c[1]}
    import crane_forme                                                    # calcul sur une copie des cameras : le script d'origine les reecrit
    C = O / 'cameras'; shutil.rmtree(C, ignore_errors=True)
    for f in [raw / 'forme.json', *(p for v in raw.iterdir() if v.is_dir() for n in ('cam_tete.npz', 'cam_tete_repos.npz') if (p := v / n).exists())]: d = C / f.relative_to(raw); d.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(f, d)
    try: lance(T / 'crane_forme.py', C, R); j = json.loads((C / 'crane.json').read_text(encoding='utf-8'))
    finally: shutil.rmtree(C, ignore_errors=True)
    if not j['epaisseur_cheveux_mm']: sys.exit('Le haut des cheveux ne se voit pas sur la photo : crâne non vérifiable.')
    if j['abaisse_mm'] <= 0: sys.exit('Rien à corriger : le crâne laisse déjà la place aux cheveux de la photo.')
    return V, F.astype(int), -np.array([0, 1, 0]) * (j['abaisse_mm'] / 1000 * crane_forme.poids(V))[:, None], j


def applique_blancs(im, M):
    """im : texture 0-255 ; M : matrice de la photo (RVB lineaire). Les zones vides restent vides"""
    a = im / 255.; lin = np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4); lin = np.clip(lin @ np.asarray(M).T, 0, 1)
    return np.where(im.sum(2, keepdims=True) < 12, im, 255 * np.where(lin <= .0031308, lin * 12.92, 1.055 * lin ** (1 / 2.4) - .055))


def couleur(R, O, cle):
    """fonction image -> image, et bilan rempli pendant le calcul"""
    import chemins, cv2
    from PIL import Image
    raw = brut(R); info = {}
    def par_fichier(im, f):
        a, b = O / 'entree.png', O / 'sortie.png'; Image.fromarray(im.round().clip(0, 255).astype(np.uint8)).save(a)
        try: info['texte'] = f(a, b)[-300:]; return np.asarray(Image.open(b).convert('RGB'), np.float32)
        finally: a.unlink(missing_ok=True); b.unlink(missing_ok=True)
    def ajuste(im, f): x = np.asarray(Image.open(f).convert('RGB'), np.float32); h, l = im.shape[:2]; return x if x.shape == im.shape else cv2.resize(x, (l, h), interpolation=cv2.INTER_AREA if l < x.shape[1] else cv2.INTER_CUBIC)
    if cle == 'balance':
        rg = reglages(R); ph = rg['vues'][principale(raw)]; e, s = O / 'e.json', O / 's.json'; e.write_text(json.dumps([ph]), encoding='utf-8')
        try: lance(T / 'hvdualformer_wb.py', e, s, py=chemins.CH['P3D_PYTHON']); M = json.loads(s.read_text(encoding='utf-8'))[ph]['M']
        finally: e.unlink(missing_ok=True); s.unlink(missing_ok=True)
        info['matrice'] = M; return (lambda im: applique_blancs(im, M)), info
    if cle == 'peau_photos': f = avec(R, O, cle) / 'textures/albedo.png'; return (lambda im: ajuste(im, f)), info
    if cle == 'levres_teinte': return (lambda im: par_fichier(im, lambda a, b: lance(T / 'levres_teinte.py', raw, a, b))), info
    if cle in ('peau_photo', 'peau_avatar'):
        m = {'peau_photo': 'photos', 'peau_avatar': 'avatar'}[cle]
        if m == 'avatar': cree(R, 'avatar')
        lance(T / 'textures_choix.py', R, m); return (lambda im: ajuste(im, R / 'textures/choix' / f'{m}.png')), info
    def finition(im):
        K = Path(chemins.moteur('Kandinsky')); petit = O / 'base.png'; h = im.shape[0]; Image.fromarray(cv2.resize(im, (1024, 1024), interpolation=cv2.INTER_AREA).round().clip(0, 255).astype(np.uint8)).save(petit); grand = O / 'x4.png'
        def f(a, b):
            lance(K / 'src/scripts/run_inference.py', '--input', petit, '--output', grand, '--model', K / 'models/Kandinsky-ImageSR-2.0', '--upscale-factor', '4', '--creativity', '0', '--seed', '0', py=K / 'venv/Scripts/python.exe', HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', HF_HOME=str(K / 'hf_home'), PYTHONPATH='')
            return lance(T / 'kandinsky_finition.py', O, grand, a.name, '0.6', b.name)
        try: return par_fichier(im, f)
        finally: petit.unlink(missing_ok=True); grand.unlink(missing_ok=True)
    return finition, info


def tete(R, O, cle):
    from PIL import Image
    from remplir_texture import change_couleur
    g = R / 'studio' / f'{R.name}.glb'
    if not g.is_file(): sys.exit('Il faut une tête en maillage.')
    b = g.read_bytes()                                                    # lu avant : creer des splats peut faire refaire ce fichier
    if cle in ('crane', 'sapiens_forme', 'nez_profil', 'contour_profil'):
        V, F, D, info = forme(R, O, cle); n = np.linalg.norm(D, axis=1) * 1000; info['max_mm'] = float(n.max()); r = deplace(b, V, D, F)
        if n.max() < .1: sys.exit('Rien à corriger sur cette tête.')
        change_couleur(b, lambda im: (Image.fromarray(im.astype(np.uint8)).save(O / 'albedo.png'), im)[1])
    else:
        f, info = couleur(R, O, cle)
        def peint(im):
            x = f(im); e = float(np.abs(x - im).mean()); info['ecart_moyen_255'] = e
            if e < .05: sys.exit('Rien à corriger : la couleur est déjà bonne pour ce fix.')
            Image.fromarray(x.round().clip(0, 255).astype(np.uint8)).save(O / 'albedo.png'); return x
        r = change_couleur(b, peint)
    pose(O / 'tete.glb', r); return info


def pose(f, b): t = f.with_suffix('.partiel'); t.write_bytes(b); os.replace(t, f)


# ---- splats : le resultat remplace la base a l'ecran, dans le meme repere

def cree(R, m):
    """nuage d'un autre moteur, garde s'il existe deja"""
    import moteurs
    f = R / 'splats' / FICHIERS[m]
    if f.is_file(): print(f'{moteurs.MOTEURS[m]["nom"]} deja la, repris', flush=True); return
    (R / 'splats').mkdir(exist_ok=True); print(f'{moteurs.MOTEURS[m]["nom"]} absent, creation', flush=True)
    lance(*([T / 'moteurs.py', R, m, '{}'] if moteurs.MOTEURS[m]['externe'] else [T / 'splats_choix.py', R, m]))
    if not f.is_file(): sys.exit(f'{moteurs.MOTEURS[m]["nom"]} : pas de résultat')


def appui(R):
    """tete qui porte la camera de la photo. FaceLift et SHARP natif n'en ont pas : calculee a cote, une seule fois"""
    if list(R.glob('travail/9F-bake-uv-*/forme.json')): return R
    H = R / 'fix/appui' / R.name
    if (H / 'splats' / FICHIERS['sapiens1']).is_file(): return H
    rg = reglages(R); H.parent.mkdir(parents=True, exist_ok=True); c = H.parent / 'reglages_appui.json'; ph = rg['vues'][rg['principale']]
    c.write_text(json.dumps({'forme': 'aucune', 'splats_moteur': 'sapiens1', 'focales': rg.get('focales') or {}, 'sortie': H.parent.as_posix()}), encoding='utf-8'); print('camera de la photo : calcul', flush=True); lance(T / 'tete.py', R.name, ph, '--config', c); return H


def dans_camera(R, H, m):
    """nuage du moteur m dans la camera de la photo principale"""
    import moteurs, nuage_libre, splats_choix
    if m == 'sharp_natif':
        f = nuage_libre.trouve(R, m)
        if not f: sys.exit('splats SHARP introuvables')
        return f
    if m in moteurs.POSES and H != R and (R / 'splats/externe' / m / 'sortie').is_dir() and not (H / 'splats' / FICHIERS[m]).is_file():
        shutil.copytree(R / 'splats/externe' / m / 'sortie', H / 'splats/externe' / m / 'sortie', dirs_exist_ok=True); shutil.copy2(R / 'splats' / FICHIERS[m], H / 'splats' / FICHIERS[m])
    cree(H, m); return splats_choix.source(H, 'sapiens' if m == 'sapiens1' else m)      # les deux Sapiens2 ecrivent le meme fichier


def points(f):
    from plyfile import PlyData
    v = PlyData.read(str(f))['vertex']; return np.stack([np.asarray(v[k], np.float64) for k in 'xyz'], 1)


def profondeur_juste(H, f, g):
    """visage Sapiens2 remis a la profondeur de la tete ajustee avant d'etre pose sur une autre tete, sinon le raccord force un relief etire ; (fichier, etirement lu)"""
    import labo
    from calage_rayons import ecrire_ply
    from recettes.profondeur import corrige
    from splats_fusion import lit
    N = {k: np.asarray(v, np.float64) for k, v in lit(f).items() if k in 'Pcosq'}; S = labo.donnees(N, labo.contexte(H))
    try: M = corrige(N, S, {})
    except ValueError: return f, None
    ecrire_ply(g, *(M[k] for k in ('P', 'c', 'o', 's', 'q'))); return g, round(S['etirement'], 2)


def contours(O, ph):
    """decoupe du visage sur chaque photo ajoutee, pour y lire le bord du profil. L'outil de decoupe peut manquer : les reperes suffisent alors"""
    import cv2
    from crane_forme import PY
    if not Path(PY).is_file(): print('decoupe du visage absente : contour non lu', flush=True); return
    T_ = []
    for i, p in enumerate(ph):
        q = p['L'][:468, :2]; c, n = q.mean(0), 1.1 * np.ptp(q, 0).max(); l, h = p['taille']; p['boite'] = np.array([max(0, int(c[0] - n)), max(0, int(c[1] - n)), min(l, int(c[0] + n)), min(h, int(c[1] + n))], float); T_.append([str(p['chemin']), *map(int, p['boite']), str(O / f'masque_{i}.png')])
    j = O / 'masques.json'; j.write_text(json.dumps(T_), encoding='utf-8')
    try:
        lance(T / 'masques_visage.py', j, py=PY, HF_HUB_OFFLINE='1')
        for t, p in zip(T_, ph): p['masque'] = cv2.imdecode(np.fromfile(t[-1], np.uint8), 0)
    finally: j.unlink(missing_ok=True); [Path(t[-1]).unlink(missing_ok=True) for t in T_]


def profondeur_photos(R, H, O, m, g):
    """profondeur du visage mesuree sur les photos ajoutees. Part toujours de la sortie brute du moteur, jamais d'une tete deja corrigee"""
    import banc, equerre, focale_exif, labo, relief_photos as RP
    from calage_rayons import ecrire_ply
    from splats_fusion import lit
    (O / 'mesure.npz').unlink(missing_ok=True); f = O / 'photos.json'; L = json.loads(f.read_text(encoding='utf-8')) if f.is_file() else []; ph = []      # un refus ne laisse pas une ancienne mesure servir ailleurs
    for i, x in enumerate(L):
        try: q, (h, l) = banc.temoin_reperes(Path(x['chemin']), O / f'reperes_{i}')
        except ValueError: print('photo', i + 1, 'ignoree : visage non lu', flush=True); continue
        finally: shutil.rmtree(O / f'reperes_{i}', ignore_errors=True)
        v = str(x.get('focale') or 'auto'); ph.append({'L': q, 'taille': (l, h), 'f': None if v == 'auto' else focale_exif.en_pixels(v, (l, h)), 'chemin': x['chemin']})
    if not ph: sys.exit('Fix sans objet : no face can be read on the added photos')
    contours(O, ph); N = {k: np.asarray(v, np.float64) for k, v in lit(dans_camera(R, H, m)).items() if k in 'Pcosq'}; S = labo.contexte(H); _, z, a = S['vue'](N); Q = equerre.points(z, a, S['K'], S['px_mm'], S['reperes'])
    try: M, info = RP.essaie(Q, ph)
    except ValueError as e: sys.exit(f'Fix sans objet : {e}')
    np.savez(O / 'mesure.npz', Q=Q, K=S['K'], **{k: M[k] for k in ('reperes', 'k', 'hauteur')}); N = RP.applique(N, Q, M, S['K']); ecrire_ply(g, *(N[k] for k in ('P', 'c', 'o', 's', 'q'))); return {**info, 'nez_joues': [round(RP.saillie(Q), 1), round(RP.saillie(RP.pose_sur(Q, M)), 1)]}


def visage_juste(R, H, f, g):
    """(fichier, etirement estime, profondeur mesuree ou non) : la mesure sur photos, si elle existe, REMPLACE l'estimation ; jamais les deux l'une sur l'autre"""
    d = R / 'fix/profondeur_photos/mesure.npz'
    if not d.is_file(): return *profondeur_juste(H, f, g), False
    import relief_photos as RP
    from calage_rayons import ecrire_ply
    from splats_fusion import lit
    M = np.load(d); N = RP.applique({k: np.asarray(v, np.float64) for k, v in lit(f).items() if k in 'Pcosq'}, M['Q'], M, M['K']); ecrire_ply(g, *(N[k] for k in ('P', 'c', 'o', 's', 'q'))); return g, None, True


def pose_juste(R, H, m, g):
    """dans_camera, avec la profondeur juste pour Sapiens2 : ce qui va etre raccorde a une autre tete"""
    f = dans_camera(R, H, m); return profondeur_juste(H, f, g)[0] if m in ('sapiens', 'sapiens1') else f


def vers_ecran(R, H, m, echelle=1.):
    """(s, Q, t) : camera de la photo -> repere ou la base est affichee"""
    import moteurs
    if m in moteurs.POSES:                                                # memes points dans les deux fichiers
        from facelift_tete import semblable
        a, b = points(dans_camera(R, H, m)), points(R / 'splats' / FICHIERS[m]); return semblable(a, b)
    if m == 'sharp_natif':
        import nuage_libre as n
        from splats_fusion import lit
        N = lit(n.trouve(R, m)); k = np.isfinite(N['P']).all(1) & (N['o'] > .004); M = n.matrice(n.tours(R, m)).astype(float); s, t = n.place(N['P'][k] @ M.T, N['o'][k], n.SORTIES[m][0]); return s / echelle, M, t
    from studio_serveur import repere
    raw = brut(H); o, R0 = repere(np.load(raw / principale(raw) / 'cam_tete_repos.npz')['Xc'].astype(np.float64)); return 1., R0.T, -R0.T @ o


def ecrit(f, O, s, Q, t):
    """resultat dans le repere de la base : .ply a garder, .splat pour l'ecran"""
    from plyfile import PlyData
    from scipy.spatial.transform import Rotation
    from calage_rayons import ecrire_ply
    from facelift_tete import ecrit_splat
    from splats_fusion import lit
    N = lit(f); q = (Rotation.from_matrix(Q) * Rotation.from_quat(N['q'][:, [1, 2, 3, 0]])).as_quat()[:, [3, 0, 1, 2]]; p = O / 'resultat.partiel'
    ecrire_ply(p, s * N['P'] @ Q.T + t, N['c'], N['o'], N['s'] * s, q); d = O / 'ecran.partiel'; ecrit_splat(PlyData.read(str(p))['vertex'].data, d); os.replace(p, O / 'resultat.ply'); os.replace(d, O / 'resultat.splat'); return len(N['P'])


def agrandisseur():
    """premier modele d'agrandissement local pret, du plus net au plus prudent"""
    import comfy_local; pret = [m['cle'] for m in comfy_local.etat() if not m['manque']]; return next((m for m in ('seedvr2', 'kandinsky', 'seedvr2_7b', 'faceup', 'nomos', 'ultrasharp') if m in pret), None)


def splats(R, O, cle):
    base = reglages(R).get('splats_moteur'); tmp = O / 'calcul.ply'
    try:
        if cle == 'fond':
            if base != 'sharp_natif': sys.exit('Ce moteur ne garde déjà que la personne.')
            x = lance(T / 'fond.py', 'apres', R, tmp); info = json.loads(x[x.rindex('OK fond ') + 8:].splitlines()[0]); S = vers_ecran(R, R, base)
        elif cle == 'profondeur_photos': H = appui(R); info = profondeur_photos(R, H, O, base, tmp); S = vers_ecran(R, H, base)
        elif cle == 'net':
            k = agrandisseur()
            if not k: sys.exit('Aucun modèle d’agrandissement local n’est prêt.')
            if base in ('facelift', 'orbite360'): f, tour = O / 'droit.ply', np.diag([1., -1., -1.]); tourne(R / 'splats' / FICHIERS[base], f, tour); S = (1., tour, np.zeros(3))      # y vers le bas, comme une camera
            else: f = dans_camera(R, R, base); S = vers_ecran(R, R, base)
            info = {'modele': k, 'texte': lance(T / 'splats_net.py', f, tmp, json.dumps({'modele': k}))[-300:]}
        else:
            complet, visage = (x or base for x in FUSION[cle]); H = appui(R); E = [dans_camera(R, H, m) for m in (complet, visage)]; e = None
            vrai = False
            if visage in ('sapiens', 'sapiens1') and visage == base: E[1], e, vrai = visage_juste(R, H, E[1], O / 'visage_juste.ply')
            elif visage in ('sapiens', 'sapiens1'): E[1], e = profondeur_juste(H, E[1], O / 'visage_juste.ply')
            x = lance(T / 'splats_fusion.py', H, *E, tmp, json.dumps({'zone': 'visage' if FUSION[cle][0] is None else 'visage et cheveux'})); info = json.loads(x[x.rindex('OK fusion ') + 10:].splitlines()[0]); superpose(info); S = vers_ecran(R, H, base, info['echelle'] if base == 'sharp_natif' else 1.); info['base'], info['visage'], info['etirement_corrige'], info['profondeur_mesuree'] = complet, visage, e, vrai
        info['points'] = ecrit(tmp, O, *S); return info
    finally: tmp.unlink(missing_ok=True); Path(str(tmp) + '.json').unlink(missing_ok=True); [(O / x).unlink(missing_ok=True) for x in ('droit.ply', 'visage_juste.ply')]


ECART = 30                                                               # sur 255 ; mesure : 5 a 13 quand les deux tetes se superposent, 55 quand l'une est mal calee


def superpose(info):
    if info['ecart_couleur'] > ECART: sys.exit('Les deux têtes ne se superposent pas sur cette photo, sans doute trop de profil : essayer avec une photo de face.')


def tourne(f, g, M):
    from calage_rayons import ecrire_ply
    from scipy.spatial.transform import Rotation
    from splats_fusion import lit
    N = lit(f); ecrire_ply(g, N['P'] @ M.T, N['c'], N['o'], N['s'], (Rotation.from_matrix(M) * Rotation.from_quat(N['q'][:, [1, 2, 3, 0]])).as_quat()[:, [3, 0, 1, 2]])


if __name__ == '__main__':
    if len(sys.argv) != 3 or sys.argv[2] not in (*TETE, *SPLATS): sys.exit(__doc__)
    R = Path(sys.argv[1]).resolve(); cle = sys.argv[2]; O = R / 'fix' / cle; O.mkdir(parents=True, exist_ok=True)
    try: info = (tete if cle in TETE else splats)(R, O, cle)
    except ValueError as e: sys.exit(str(e))
    (O / 'fix.json').write_text(json.dumps({'cle': cle, 'metric_validated': False, **info}, ensure_ascii=False, default=float), encoding='utf-8'); print('OK', cle, json.dumps(info, ensure_ascii=False, default=float)[:300])
