"""Outils des photos avant de creer une tete : images tirees d'une video, fond cache, agrandissement (ComfyUI local), essai de focale. worker, -I.
usage : photos_outils.py <travail.json>      travail.json : {"quoi": "variantes" | "video" | "focale", ..., "resultat": fichier}
La photo deposee n'est jamais modifiee : chaque version est un autre fichier, dans <photos>/<nom>/versions, et index.json garde son origine."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import CH, RAC, moteur
import json, math, os, subprocess, sys, time
from pathlib import Path
import numpy as np
T = Path(__file__).parent; DIAG = 43.27


# --- versions d'une photo
def index(d):
    try: return json.loads((Path(d) / 'versions/index.json').read_text(encoding='utf-8'))
    except (OSError, ValueError): return {}


def version(p):
    """{origine, sans_fond, agrandie} d'une photo ; une photo deposee est sa propre origine"""
    p = Path(p); v = index(p.parent.parent).get(p.name) if p.parent.name == 'versions' else None
    return {'origine': v['origine'], 'sans_fond': bool(v.get('sans_fond')), 'agrandie': v.get('agrandie') or ''} if v and Path(v['origine']).is_file() else {'origine': p.as_posix(), 'sans_fond': False, 'agrandie': ''}


def nom_version(d, origine, sans_fond, agrandie):
    """fichier de cette version ; deux photos de meme nom ne se melangent pas"""
    import hashlib
    o = Path(origine); return Path(d) / 'versions' / f"{o.stem}{'_sans-fond' if sans_fond else ''}{'_' + agrandie if agrandie else ''}_{hashlib.sha1(o.as_posix().encode()).hexdigest()[:4]}.jpg"


def droite(p):
    from PIL import Image, ImageOps
    with Image.open(p) as im: return ImageOps.exif_transpose(im).convert('RGB')


def enregistre(im, origine, f):
    """jpeg presque sans perte ; l'appareil et la focale suivent, et la focale reste juste a la nouvelle taille si la photo etait entiere"""
    from PIL import Image
    from focale_exif import focale
    with Image.open(origine) as o: ex = o.getexif()
    try: entiere = focale(origine)[0] is not None
    except Exception: entiere = False
    e = ex.get_ifd(0x8769); ex[0x0112] = 1; e.pop(0x927C, None)           # orientation deja appliquee ; notes du fabricant inutiles
    if entiere: e[0xA002], e[0xA003] = im.size
    elif 0xA002 not in e: e[0xA002], e[0xA003] = 1, 1                      # sinon une taille native de l'appareil pourrait correspondre par hasard
    f.parent.mkdir(parents=True, exist_ok=True); tmp = f.with_suffix('.tmp.jpg')
    try: im.save(tmp, quality=97, subsampling=0, exif=ex)
    except Exception: im.save(tmp, quality=97, subsampling=0)            # EXIF illisible : la photo passe quand meme
    os.replace(tmp, f)


def visages(I):
    """478 reperes (x, y, z) par visage et par image PIL"""
    import tempfile
    with tempfile.TemporaryDirectory(prefix='visages-') as t:
        for i, im in enumerate(I): im.save(Path(t) / f'{i:05d}.png', compress_level=1)
        r = subprocess.run([CH['MP_PYTHON'], '-I', '-X', 'utf8', str(T / 'analyse_reperes.py'), t], capture_output=True, text=True, encoding='utf-8', errors='replace'); f = Path(t) / 'reperes.json'
        if r.returncode or not f.is_file(): raise ValueError('repères du visage : ' + (r.stdout + r.stderr)[-200:])
        return [[np.array(w) for w in L] for L in json.loads(f.read_text(encoding='utf-8'))]


def grand(L):
    """le visage principal : le plus grand"""
    return max(L, key=lambda w: np.ptp(w[:, 0]) * np.ptp(w[:, 1])) if L else None


def decor_flou(p):
    """SHARP met un fond uni devant le visage : il recoit la meme image, au decor tres flou garde a cote"""
    f = Path(p).with_suffix('.decor.jpg'); return f if Path(p).parent.name == 'versions' and f.is_file() else Path(p)


def floute(a, m):
    """decor remplace par ses propres couleurs, tres floues, sans la personne ; calcule en petit"""
    import cv2
    h, l = m.shape; k = max(1, max(h, l) // 256); t = (max(l // k, 1), max(h // k, 1)); w = (1 - cv2.dilate(m, np.ones((2 * (max(h, l) // 200) + 1,) * 2, np.uint8))).clip(0, 1)
    c, w_ = cv2.resize(a * w[..., None], t, interpolation=cv2.INTER_AREA), cv2.resize(w, t, interpolation=cv2.INTER_AREA); n = np.zeros((*w_.shape, 3), np.float32); p = np.zeros_like(w_)
    for s in (4, 12, 40, 120):                                           # du plus proche au plus lointain, pour les trous laisses par la personne
        b, q = cv2.GaussianBlur(c, (0, 0), s), cv2.GaussianBlur(w_, (0, 0), s); r = (1 - p) * np.clip(q * 4, 0, 1); n += r[..., None] * b / np.maximum(q, 1e-3)[..., None]; p += r
    n = n / np.maximum(p, 1e-3)[..., None] if p.max() > .01 else np.full_like(n, 128); f = cv2.resize(cv2.GaussianBlur(n, (0, 0), 4), (l, h), interpolation=cv2.INTER_CUBIC); return (a * m[..., None] + f * (1 - m[..., None])).round().clip(0, 255).astype(np.uint8)


def variantes(j):
    from analyse import Analyse, reduit; from facelift_tete import morceau, sur_blanc
    import cv2
    from PIL import Image
    L = j['photos']; A = {}
    if S := [x for x in L if x['sans_fond']]:
        print('fond : masque de la personne, cheveux compris', flush=True); I = [reduit(droite(x['origine']), 2048) for x in S]; M = Analyse({}, None).alphas('x', I); V = visages(I)
        for x, im, m, v in zip(S, I, M, V):
            w = grand(v)
            if w is None: n, l, s, c = cv2.connectedComponentsWithStats((m > .5).astype(np.uint8)); p = np.argwhere(l == 1 + s[1:, 4].argmax()) if n > 1 else None; nez = p[len(p) // 2][::-1] if p is not None else None
            else: nez = w[1, :2]
            if nez is None: raise ValueError(f"{Path(x['origine']).name} : personne non trouvée")
            g = droite(x['origine'])
            try: m = cv2.resize(morceau(m, nez), g.size, interpolation=cv2.INTER_LINEAR).clip(0, 1); A[x['fichier']] = m, Image.fromarray(floute(np.asarray(g, np.float32), m))
            except ValueError as e: raise ValueError(f"{Path(x['origine']).name} : {e}")
    ims = {x['fichier']: A[x['fichier']][1] if x['fichier'] in A else droite(x['origine']) for x in L}
    G = {}
    for x in L: G.setdefault(x['agrandie'], []).append(x)
    for m, X in G.items():
        if not m: continue
        import comfy_local
        print(f'agrandissement : ComfyUI, {comfy_local.MODELES[m][0]}', flush=True)
        with comfy_local.Comfy(m) as c:
            for x in X: ims[x['fichier']] = c.agrandit(ims[x['fichier']], m, 2, j.get('cote_max', 4096)); print(f"  {Path(x['origine']).name} : {ims[x['fichier']].width} x {ims[x['fichier']].height}", flush=True)
    for x in L:
        f = Path(x['fichier']); im = ims[x['fichier']]
        if x['fichier'] in A: enregistre(im, x['origine'], f.with_suffix('.decor.jpg')); im = Image.fromarray(sur_blanc(np.asarray(im), cv2.resize(A[x['fichier']][0], im.size, interpolation=cv2.INTER_CUBIC).clip(0, 1)))
        enregistre(im, x['origine'], f); d = f.parent.parent
        I_ = index(d); I_[f.name] = {k: x[k] for k in ('origine', 'sans_fond', 'agrandie')}; (f.parent / 'index.json').write_text(json.dumps(I_, ensure_ascii=False, indent=1), encoding='utf-8')
    return [x['fichier'] for x in L]


# --- images d'une video
def normale(a, trc):
    """image HDR de telephone (HLG ou PQ, BT.2020) ramenee en sRGB ; sans cela elle sort grise et delavee"""
    x = a.astype(np.float32) / 255
    if trc == 18: x = np.where(x <= .5, x * x / 3, (np.exp((x - .55991073) / .17883277) + .28466892) / 12); x *= (x @ np.array([.2627, .678, .0593], np.float32))[..., None].clip(1e-6) ** .2; x *= 1000 / 203
    else: p = x.clip(0, 1) ** (1 / 78.84375); x = ((p - .8359375).clip(0) / (18.8515625 - 18.6875 * p)) ** (1 / .1593017578125) * 10000 / 203
    x = (x @ np.array([[1.6605, -.5876, -.0728], [-.1246, 1.1329, -.0083], [-.0182, -.1006, 1.1187]], np.float32).T).clip(0); m = x.max(-1, keepdims=True); k = .75
    x *= np.where(m > k, (k + (1 - k) * (1 - np.exp(-(m - k) / (1 - k)))) / m.clip(1e-6), 1)      # hautes lumieres adoucies, teinte gardee
    return (np.where(x <= .0031308, 12.92 * x, 1.055 * x.clip(1e-6) ** (1 / 2.4) - .055) * 255).round().clip(0, 255).astype(np.uint8)


def decode(f, instants, taille=0):
    """images PIL aux instants demandes (croissants), la plus proche de chacun, tournees comme a la lecture"""
    import av
    from analyse import reduit
    from PIL import Image
    S = []
    with av.open(str(f)) as c:
        v = c.streams.video[0]; v.thread_type = 'AUTO'; avant = None; it = None; pos = -1e9
        def suite():
            for x in c.decode(v): yield float(x.time or 0), x
        for t in instants:
            if it is None or t - pos > 3: c.seek(max(int((t - .5) * av.time_base), 0), backward=True); it = suite(); avant = None
            while avant is None or avant[0] < t - 1e-4:
                n = next(it, None)
                if n is None: break
                if avant and abs(avant[0] - t) < abs(n[0] - t): pos = n[0]; suivant = n; break
                avant = n; pos = n[0]
            if avant is None: raise ValueError('aucune image lue dans la vidéo')
            x = avant[1]; im = x.to_image(); trc = int(getattr(x, 'color_trc', 0) or getattr(v.codec_context, 'color_trc', 0) or 0); r = int(getattr(x, 'rotation', 0) or 0)
            if taille: im = reduit(im, taille)
            if trc in (16, 18): im = Image.fromarray(normale(np.asarray(im), trc))
            S.append((avant[0], im.rotate(r, expand=True) if r % 360 else im))
    return S


def duree(f):
    import av
    with av.open(str(f)) as c:
        v = c.streams.video[0]; return float(c.duration / av.time_base) if c.duration else float((v.duration or 0) * v.time_base)


def angles(w):
    """tour et bascule du visage, en degres, d'apres les reperes 3D"""
    a, b = w[454] - w[234], w[152] - w[10]; return math.degrees(math.atan2(a[2], a[0])), math.degrees(math.atan2(b[2], b[1]))


def choisit(N, nombre):
    """N : [(tour, bascule, nettete, yeux)] ou None. La plus nette de face d'abord, puis des angles differents, toujours nettes et les yeux ouverts."""
    k = [i for i, n in enumerate(N) if n]
    if not k: raise ValueError('aucun visage trouvé dans cette vidéo')
    y = np.median([N[i][3] for i in k]); k = [i for i in k if N[i][3] > .7 * y] or k
    r = {i: q for q, i in zip(np.linspace(0, 1, len(k)) if len(k) > 1 else [1.], sorted(k, key=lambda i: N[i][2]))}      # rang de nettete
    C = [max(k, key=lambda i: r[i] - (abs(N[i][0]) + abs(N[i][1])) / 25)]
    while len(C) < min(nombre, len(k)):
        e = {i: min(math.hypot(N[i][0] - N[c][0], N[i][1] - N[c][1]) for c in C) for i in k if i not in C}; b = max(e, key=lambda i: min(e[i], 30) / 30 + .6 * r[i])
        if e[b] < 4 and len(C) >= 3: break                               # memes angles : une de plus n'apprend rien
        C.append(b)
    return C


def video(j):
    import cv2
    f = Path(j['video']); d = duree(f); n = min(90, max(12, int(d * 6))); I = decode(f, [d * (i + .5) / n for i in range(n)], 960); print(f'vidéo de {d:.1f} s : {len(I)} images regardées', flush=True)
    N = []
    for (t, im), L in zip(I, visages([im for _, im in I])):
        w = grand(L)
        if w is None or np.ptp(w[:, 0]) < 60: N.append(None); continue
        (x0, y0), (x1, y1) = w[:, :2].min(0).clip(0), w[:, :2].max(0); g = cv2.cvtColor(np.asarray(im)[int(y0):int(y1), int(x0):int(x1)], cv2.COLOR_RGB2GRAY); g = cv2.resize(g, (256, 256), interpolation=cv2.INTER_AREA)
        o = lambda h, b, p, q: np.linalg.norm(w[h, :2] - w[b, :2]) / max(np.linalg.norm(w[p, :2] - w[q, :2]), 1e-6); N.append((*angles(w), float(cv2.Laplacian(g, cv2.CV_64F).var()), (o(159, 145, 33, 133) + o(386, 374, 362, 263)) / 2))
    C = choisit(N, j['nombre']); O = {}
    for t, im in decode(f, sorted(I[i][0] for i in C)): p = nom_image(j['sortie'], f, t); p.parent.mkdir(parents=True, exist_ok=True); im.save(p, quality=97, subsampling=0); O[round(t, 2)] = p.as_posix()
    print('  '.join(f'{I[i][0]:.1f} s : {N[i][0]:+.0f}°' for i in C), flush=True); return [O[min(O, key=lambda t: abs(t - I[i][0]))] for i in C]


def nom_image(d, f, t): return Path(d) / 'images' / f'{Path(f).stem}_{t:07.2f}s.jpg'.replace(' ', '_')


# --- essai de focale : SHARP a une seule focale, tourne sur le cote
def en_px(mm, l, h): return mm / DIAG * math.hypot(l, h)


def signature_focale(photo, mm):
    # Le résultat reste local. Invalider si l'image, le décor, le worker ou les poids changent.
    import hashlib
    k = Path(RAC + '/models/torch/hub/checkpoints/sharp_2572gikvuh.pt')
    if not k.exists(): k = Path.home() / '.cache/torch/hub/checkpoints/sharp_2572gikvuh.pt'
    def sig(p):
        p = Path(p)
        if not p.is_file(): return None
        st = p.stat()
        return [p.as_posix(), st.st_size, st.st_mtime_ns]
    return hashlib.sha256(json.dumps([float(mm), sig(photo), sig(decor_flou(photo)), sig(k), sig(__file__), sig(T / 'focale_exif.py')]).encode()).hexdigest()


def ecrit_apercu_splat(fichier, P, q, s, o, col):
    """Format SPLAT 32 octets, comme export_tete.py. Coordonnées caméra natives, sans crop ni recalage."""
    o = o.reshape(-1)
    bon = (np.isfinite(P).all(1) & np.isfinite(q).all(1) & np.isfinite(s).all(1)
           & np.isfinite(o) & np.isfinite(col).all(1) & (s > 0).all(1) & (P[:, 2] > 0)
           & (np.linalg.norm(q, axis=1) > 1e-8) & (o > 0))
    P, q, s, o, col = (x[bon] for x in (P, q, s, o, col))
    if not len(P): raise ValueError('SHARP : aucun splat valide')
    q = q / np.linalg.norm(q, axis=1, keepdims=True)
    order = np.argsort(-(s.prod(1) * o))
    rgba = np.clip(np.c_[col, o] * 255, 0, 255).astype(np.uint8)
    qb = np.clip(q * 128 + 128, 0, 255).astype(np.uint8)
    rec = np.empty(len(P), [('p', '<f4', 3), ('s', '<f4', 3), ('c', 'u1', 4), ('q', 'u1', 4)])
    rec['p'], rec['s'], rec['c'], rec['q'] = P[order], s[order], rgba[order], qb[order]
    rec.tofile(fichier)
    # Pivot indicatif pour l'orbite, pas une mesure ni une modification de la géométrie.
    return len(P), float(np.median(P[:, 2]))


def essai_focale(j):
    import torch, gc
    from PIL import Image
    O = Path(j['sortie']); O.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    def phase(s): print(f'Focale · {s} ({time.perf_counter() - t0:.1f} s)', flush=True)
    phase('Lecture de la photo entière')
    im = droite(decor_flou(j['photo'])); l, h = im.size
    a = np.array(im, copy=True); estime = None  # tampon writable/contigu pour torch.from_numpy
    F = [float(x) for x in j.get('focales') or []]
    if len(F) > 1 or any(not 8 <= x <= 2000 for x in F): raise ValueError('une seule focale valide par essai (8 à 2000 mm)')
    if not F and (Path(moteur('DepthPro2')) / 'poids/DepthPro2-L').is_dir():
        import depthpro2; from depth_pro_2.model import to_normalized_tensor
        phase('Estimation Depth Pro 2 — mode automatique')
        M = depthpro2.charger()
        with torch.no_grad():
            e_ = droite(version(j['photo'])['origine'])
            r = min(1., depthpro2.GRAND / max(e_.size))
            e_ = e_.resize(tuple(round(x*r) for x in e_.size), Image.LANCZOS)
            estime = float(M.infer(to_normalized_tensor(np.asarray(e_), device=torch.device('cuda')))['focallength_px']) / math.hypot(*e_.size) * DIAG
        del M; gc.collect(); torch.cuda.empty_cache()
    if not (estime and 12 < estime < 400): estime = None
    if not F:
        if estime is None: raise ValueError('focale automatique indisponible : renseignez une focale ou utilisez EXIF')
        F = [estime]
    from sharp.models import PredictorParams, create_predictor
    from sharp.cli.predict import predict_image
    from sharp.utils import color_space as cs
    k = Path(RAC + '/models/torch/hub/checkpoints/sharp_2572gikvuh.pt'); k = k if k.exists() else Path.home() / '.cache/torch/hub/checkpoints/sharp_2572gikvuh.pt'
    phase('Chargement du modèle SHARP')
    m = create_predictor(PredictorParams()); m.load_state_dict(torch.load(k, weights_only=True)); m.eval().cuda()
    mm = F[0]; f = en_px(mm, l, h)
    phase(f'Inférence SHARP unique : {mm:.2f} mm eq. / {f:.1f} px')
    with torch.inference_mode():
        g = predict_image(m, a, f, torch.device('cuda'))
        torch.cuda.synchronize()
        if j.get('ply_natif'):
            from sharp.utils.gaussians import save_ply
            phase('Export du PLY SHARP natif')
            save_ply(g, f, (h, l), O / 'sharp_natif.ply')
            return {'photo': j['photo'], 'f35': mm, 'f_px': f, 'taille': [l, h], 'source': j.get('source_focale'), 'secondes': time.perf_counter() - t0}

        phase('Inférence terminée — export du nuage')
        P, q, s, o, col = [x.float().cpu().numpy() for x in (g.mean_vectors[0], g.quaternions[0], g.singular_values[0], g.opacities[0], cs.linearRGB2sRGB(g.colors[0]).clamp(0, 1))]
    fichier = 'apercu.splat'
    n, z = ecrit_apercu_splat(O / fichier, P, q, s, o, col)
    phase(f'Nuage interactif prêt : {n:,} splats')
    return {'photo': j['photo'], 'nom': Path(j['photo']).name, 'estimee': estime, 'mode': j.get('mode', 'auto'),
            'signature': j.get('signature'), 'essais': [{'mm': mm, 'f_px': f, 'taille': [l, h], 'fichier': fichier, 'estimee': estime is not None, 'nombre': n, 'pivot_z': z}],
            'date': time.time(), 'secondes': time.perf_counter() - t0}


if __name__ == '__main__':
    J = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
    try: r = {'variantes': variantes, 'video': video, 'focale': essai_focale}[J['quoi']](J)
    except ValueError as e: sys.exit(str(e))
    Path(J['resultat']).write_text(json.dumps(r, ensure_ascii=False), encoding='utf-8'); print('fini', flush=True)
