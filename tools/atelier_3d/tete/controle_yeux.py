"""Controle de l'oeil AFFICHE : la tete est rendue dans le studio (Edge sans fenetre) avec la camera d'une photo, puis photo et rendu passent par les memes mesures.
usage : controle_yeux.py <tete> [vue] [rendu=unlit] [dossier]      -> <dossier>/controle_yeux.json + controle_yeux.jpg   (defaut : <tete>/controle)
Mesures par oeil : ouverture (largeur, hauteur, inclinaison, position des coins), iris (clarte et teinte relatives au blanc), cils (noirceur et hauteur au-dessus de la paupiere),
sourcils (clarte et teinte relatives a la peau). ALERTE quand l'ecart depasse le seuil : c'est l'image vue qui est jugee, pas le maillage."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); import chemins as _ch; RAC = _ch.RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, os, json, base64, socket, subprocess, tempfile, threading, time, shutil, numpy as np, cv2
from http.server import ThreadingHTTPServer
from pathlib import Path
from scipy import ndimage as ndi
from PIL import Image, ImageOps
T = Path(__file__).parent; sys.path.insert(0, str(T))
MP_PY = (RAC + '/Face3D/venv-mp/Scripts/python.exe'); EDGE = _ch.EDGE; SORTIE = Path(_ch.SORTIE)
SEUILS = dict(largeur_pct=8, hauteur_pct=15, inclinaison_deg=2.5, coins_pct=2.5, ouverture_visible_pct=8, iris_clarte_pct=25, iris_taille_pct=10, iris_degage=.2, iris_teinte=.05, cils_noirceur=.12, cils_hauteur_pct=35, sourcil_clarte_pct=25, sourcil_teinte=.05)
HAUT = {'droit': [33, 246, 161, 160, 159, 158, 157, 173, 133], 'gauche': [263, 466, 388, 387, 386, 385, 384, 398, 362]}; BAS = {'droit': [33, 7, 163, 144, 145, 153, 154, 155, 133], 'gauche': [263, 249, 390, 373, 374, 380, 381, 382, 362]}
SOUR = {'droit': [70, 63, 105, 66, 107, 55, 65, 52, 53, 46], 'gauche': [300, 293, 334, 296, 336, 285, 295, 282, 283, 276]}; IRIS = {'droit': 468, 'gauche': 473}; COTE = 1400
JS = """
{ const J = __JOB__; for (const q of J.jobs) { await charger(q.tete); for (let k = 0; k < 400 && !(couches['maillage']); k++) await new Promise(r => setTimeout(r, 50));
  $('rendu').value = q.rendu; rendu(); await new Promise(r => setTimeout(r, 2500)); rendu();
  const i = donnees.vues.findIndex(v => v.url.includes(q.vue)), v = donnees.vues[i]; if (!v) { await fetch('/cap/' + q.f + '.erreur', { method: 'POST', body: 'x,' }); continue; }
  choisirVue('' + i); renderer.setAnimationLoop(null); v.taille = [q.W, q.H];
  const [x0, y0, c] = q.boite, K = v.K, n = 0.01, f = 50, P = new THREE.Matrix4().set(2 * K[0][0] / c, 0, 1 - 2 * (K[0][2] - x0) / c, 0, 0, 2 * K[1][1] / c, 2 * (K[1][2] - y0) / c - 1, 0, 0, 0, -(f + n) / (f - n), -2 * f * n / (f - n), 0, 0, -1, 0);
  renderer.setPixelRatio(1); renderer.setSize(__COTE__, __COTE__, false); camera.projectionMatrix.copy(P); camera.projectionMatrixInverse.copy(P).invert(); renderer.render(scene, camera);
  await fetch('/cap/' + q.f, { method: 'POST', body: canvas.toDataURL('image/png') }); } }
"""


def capture(jobs, dossier):
    """jobs : [{tete, vue, rendu, f, boite [x0, y0, cote], W, H}] -> dossier/<f>.png"""
    sys.argv = [sys.argv[0]]; import studio_serveur as s
    js = JS.replace('__JOB__', json.dumps({'jobs': jobs})).replace('__COTE__', str(COTE)); faits = {}

    class H(s.H):
        def do_GET(self):
            if self.path.split('?')[0] != '/': return super().do_GET()
            h = (T / 'studio.html').read_text(encoding='utf-8'); i = h.rindex('</script>'); return self.envoie(200, (h[:i] + js + h[i:]).encode(), 'text/html; charset=utf-8')

        def do_POST(self):
            if not self.path.startswith('/cap/'): return super().do_POST()
            if not self.local(): self.close_connection = True; return self.envoie(403, {'erreur': 'refuse'})
            b = self.rfile.read(int(self.headers['Content-Length'])); f = self.path[5:]; f.endswith('.erreur') or (dossier / f'{f}.png').write_bytes(base64.b64decode(b.split(b',')[1])); faits[f.removesuffix('.erreur')] = not f.endswith('.erreur'); return self.envoie(200, b'ok', 'text/plain')

        def log_message(self, *a): pass

    class S(ThreadingHTTPServer): request_queue_size = 128; daemon_threads = True; handle_error = lambda self, *a: None        # connexions coupees a la fermeture du navigateur
    with socket.socket() as q: q.bind(('127.0.0.1', 0)); port = q.getsockname()[1]
    srv = S(('127.0.0.1', port), H); threading.Thread(target=srv.serve_forever, daemon=True).start(); prof = tempfile.mkdtemp(prefix='ctl_', dir=os.environ.get('TEMP'))
    p = subprocess.Popen([EDGE, '--headless=new', '--use-angle=d3d11', '--enable-gpu', '--ignore-gpu-blocklist', '--no-first-run', '--remote-debugging-port=0', f'--user-data-dir={prof}', '--window-size=1100,1100', f'http://127.0.0.1:{port}/'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    t = time.time()
    while len(faits) < len(jobs) and time.time() - t < 45 + 15 * len(jobs): time.sleep(.2)
    subprocess.run(['taskkill', '/PID', str(p.pid), '/T', '/F'], capture_output=True); srv.shutdown(); time.sleep(.5); shutil.rmtree(prof, ignore_errors=True); return {j['f']: faits.get(j['f'], False) for j in jobs}


def reperes_images(images, dossier):
    j = {}
    for n, p in images.items(): (dossier / f'mp_{n}').mkdir(exist_ok=True); j[n] = dict(photo=str(p), dossier=str(dossier / f'mp_{n}'))
    (dossier / 'mp_job.json').write_text(json.dumps(j), encoding='utf-8'); subprocess.run([MP_PY, '-I', str(T / 'mp_vue.py'), str(dossier / 'mp_job.json')], capture_output=True); f = lambda n: dossier / f'mp_{n}' / 'mp.json'
    return {n: np.array(json.loads(f(n).read_text())[n]['L']) for n in images if f(n).exists()}


def recadre(ph, L):
    """carre de 3 distances des yeux centre sur le haut du visage, ramene a COTE pixels. Retour image, boite, reperes dans l'image"""
    D = np.linalg.norm(L[263] - L[33]); c = .25 * (L[33] + L[263]) + .5 * L[4]; cote = float(3.0 * D); o = c - cote / 2; k = COTE / cote
    return cv2.warpAffine(ph, np.array([[k, 0, -o[0] * k], [0, k, -o[1] * k]]), (COTE, COTE), flags=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE), [*o.tolist(), cote], (L - o) * k


def style(photo, mpj):
    """reglages des cils et des sourcils lus sur la photo (pour details.py). De face un cil est vu en raccourci : la hauteur lue vaut environ la moitie de sa longueur"""
    ph = np.asarray(ImageOps.exif_transpose(Image.open(photo)).convert('RGB')); im, _, L = recadre(ph, np.array(next(iter(json.loads(Path(mpj).read_text()).values()))['L'])); M = mesures(im, L)
    bon = [m for m in M.values() if not m['sourcil_cache']]; h = np.mean([m['cils_hauteur'] for m in M.values()]); n = np.mean([m['cils_noirceur'] for m in M.values()])
    return dict(cils=dict(haut_mm=round(float(np.clip(2.1 * h, 8.5, 11.)), 2), bas_mm=round(float(np.clip(.9 * h, 4.5, 5.5)), 2), densite=round(float(np.clip(n * 1.35, .75, 1)), 2)), sourcils=dict(coul_rel=np.mean([m['sourcil_rgb'] for m in bon], 0).round(4).tolist()))


def lin(x): return (np.asarray(x, np.float64) / 255) ** 2.2


def limbe(im,L,s):
    """cercle du bord de l'iris : (x, y, r). Cherche autour des reperes le cercle au plus fort passage sombre->clair, sur les bords lateraux non couverts"""
    g=ndi.gaussian_filter(np.asarray(im,float).mean(-1)/255,1.2); k=IRIS[s]; p=L[k]; r0=np.linalg.norm(L[k+1:k+5]-p,axis=1).mean(); D=np.linalg.norm(L[263]-L[33])
    H,B=L[HAUT[s]],L[BAS[s]]; m=np.zeros(g.shape,np.uint8); cv2.fillPoly(m,[np.round(np.concatenate([H,B[::-1][1:-1]])).astype(np.int32)],1); di=ndi.distance_transform_edt(m)
    a=np.r_[np.linspace(-.9,.9,37),np.pi+np.linspace(-.9,.9,37)]; co,si=np.cos(a),np.sin(a); best=(-9., *p, r0)
    e=max(1.,.05*r0)
    for r in r0*np.linspace(.8,1.25,46):
        for dx in r0*np.linspace(-.22,.22,23):
            for dy in r0*np.linspace(-.16,.16,9):
                x,y=p[0]+dx,p[1]+dy
                f=lambda q:ndi.map_coordinates(g,[y+q*si,x+q*co],order=1)
                w=ndi.map_coordinates(di,[y+(r+e)*si,x+(r+e)*co],order=1)>.012*D
                if w[:37].sum()<8 or w[37:].sum()<8: continue
                d=np.clip(f(r+e)-f(r-e),-.05,.25); n=(np.average(d[:37],weights=w[:37])+np.average(d[37:],weights=w[37:]))/2-.05*((r/r0-1)**2+(dx/r0)**2+(dy/r0)**2)
                if n>best[0]: best=(n,x,y,r)
    return best


def mesures(im, L):
    """im : uint8 RGB carre ; L : 478 reperes. Couleurs relatives (blanc de l'oeil, peau voisine) : comparables malgre un eclairage different"""
    I = lin(im); D = np.linalg.norm(L[263] - L[33]); R = {}; h, w = I.shape[:2]
    def masque(P, e=0):
        m = np.zeros((h, w), np.uint8); cv2.fillPoly(m, [np.round(P * 8).astype(np.int32)], 1, cv2.LINE_8, 3); k = int(abs(e)); return (cv2.erode if e < 0 else cv2.dilate)(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * k + 1,) * 2)) > 0 if k else m > 0
    teinte = lambda c: (c / max(c.sum(), 1e-6))[[0, 2]]
    for s in HAUT:
        H, B = L[HAUT[s]], L[BAS[s]]; ex, it = H[0], H[-1]; d = ex - it; lg = np.linalg.norm(d); ax = d / lg; no = np.array([ax[1], -ax[0]]); no = no * (1 if no[1] < 0 else -1); ligne = (L[263] - L[33]) / D
        r = dict(largeur=100 * lg / D, hauteur=100 * ((H - it) @ no).max() / D - 100 * ((B - it) @ no).min() / D, inclinaison=float(np.degrees(np.arcsin(np.clip(-(ax[0] * ligne[1] - ax[1] * ligne[0]) * (1 if s == 'droit' else -1), -1, 1)))), coin_int=(it - (L[33] + L[263] + L[133] + L[362]) / 4).tolist(), coin_ext=(ex - (L[33] + L[263] + L[133] + L[362]) / 4).tolist(), iod=float(D))
        c, ri = L[IRIS[s]], np.mean([np.linalg.norm(L[IRIS[s] + k] - L[IRIS[s]]) for k in range(1, 5)]); yy, xx = np.mgrid[:h, :w]; rr = np.hypot(xx - c[0], yy - c[1]); dans = masque(np.concatenate([H, B[::-1][1:-1]]), -max(1, .012 * D))
        ir = dans & (rr > .5 * ri) & (rr < .88 * ri); bl = dans & (rr > 1.15 * ri) & (rr < 2.2 * ri)
        if ir.sum() > 30 and bl.sum() > 30:
            Y = I.mean(-1); bl &= Y > np.quantile(Y[bl], .5); W = np.median(I[bl], 0); ir &= Y < np.quantile(Y[ir], .85); C = np.median(I[ir], 0) / np.maximum(W, 1e-4); r['iris_clarte'] = float(C.mean()); r['iris_teinte'] = teinte(C).tolist()
        peau = np.median(I[masque(np.stack([ex + ax * .02 * D - no * .16 * D, it - no * .16 * D, it - no * .24 * D, ex - no * .24 * D]))], 0)
        _, x0_, y0_, r0_ = limbe(im, L, s); r['iris_taille'] = float(100 * r0_ / D)
        if 'iris_clarte' in r:                                               # iris degage vers le haut : part du rayon ou il reste sombre avant une bande claire (paupiere trop basse, couche posee dessus)
            yv = np.arange(.45, 1.02, .01); xv = np.linspace(-.45, .45, 19); g_ = ndi.map_coordinates(ndi.gaussian_filter(Y, .8), [y0_ + r0_ * (no[1] * yv[:, None] - no[0] * xv[None]), x0_ + r0_ * (no[0] * yv[:, None] + no[1] * xv[None])], order=1); g_ = np.quantile(g_, .35, axis=1)       # quantile : le reflet ne compte pas
            ic = np.median(I[ir].mean(-1)); k_ = np.where(g_ > ic + .35 * (min(W.mean(), peau.mean()) - ic))[0]; r['iris_degage'] = float(yv[k_[0]] if len(k_) else 1.)
        # cils : profil de noirceur au-dessus du bord de la paupiere, par rapport a la paupiere plus haut
        t = np.linspace(.25, .92, 60); q = np.linspace(0, .16, 65); seg = np.r_[0, np.cumsum(np.linalg.norm(np.diff(H[::-1], axis=0), axis=1))]; P = np.stack([np.interp(t * seg[-1], seg, H[::-1][:, k]) for k in (0, 1)], 1); X = P[:, None] + no * (q[None, :, None] * D)
        g = cv2.remap(I.mean(-1).astype(np.float32), X[..., 0].astype(np.float32), X[..., 1].astype(np.float32), cv2.INTER_LINEAR); fond = np.quantile(g[:, 12:50], .8, axis=1, keepdims=True); n = np.clip(1 - g / np.maximum(fond, 1e-4), 0, 1).mean(0)
        r['cils_noirceur'] = float(n[:26].mean()); k = np.where(n > .5 * n[:20].max())[0]; k = k[:np.argmax(np.diff(np.r_[k, 999]) > 1) + 1]; r['cils_hauteur'] = float(100 * q[k[-1]]) if len(k) else 0.
        S = L[SOUR[s]]; m = masque(cv2.convexHull(S.astype(np.float32))[:, 0]); Y = I.mean(-1); m &= Y < np.quantile(Y[m], .5); C = np.median(I[m], 0) / np.maximum(peau, 1e-4); r['sourcil_clarte'] = float(C.mean()); r['sourcil_teinte'] = teinte(C).tolist(); r['sourcil_rgb'] = C.tolist(); R[s] = r
    a, b = R['droit']['sourcil_clarte'], R['gauche']['sourcil_clarte']                  # une meche devant un sourcil le fait paraitre bien plus sombre que l'autre : il n'est pas juge
    R['droit']['sourcil_cache'], R['gauche']['sourcil_cache'] = bool(a < .55 * b), bool(b < .55 * a); return R


def visible(R, cam):
    """part de la largeur de l'ouverture ou l'oeil se voit vraiment (globe, ou couche des coins posee dans cils/), en % : -25 = un quart bouche par la peau.
    Le detecteur de reperes devine le coin de l'oeil meme bouche ; cette mesure-ci regarde la geometrie affichee."""
    from cils import ouverture
    from flame_outils import F, idx
    from studio_serveur import repere
    X = np.load(cam)['Xc'].astype(np.float64); o0, R0 = repere(X); V = (X - o0) @ R0; r = {}; coin = (R / 'cils/coin.glb').exists()
    for s, k in (('droit', 'right'), ('gauche', 'left')):
        E = ouverture(V, F, idx(f'{k}_eyeball')); r[s] = -100. if E is None else 0. if coin else float(100 * (E['vu'].any(0).sum() / max(E['ouv'].any(0).sum(), 1) - 1))
    return r


def maillage(raw, v):
    """contour des paupieres du maillage contre les reperes de la photo : avec la meme expression (juge la forme) et au repos (ce qui est affiche). Pour information, sans alerte"""
    from flame_outils import reperes
    L = np.array(next(iter(json.loads((raw / v / 'mp.json').read_text()).values()))['L']); ids = sorted({i for d in (HAUT, BAS) for q in d.values() for i in q}); out = {}
    def m(P, s):
        H, B = P[HAUT[s]], P[BAS[s]]; D = np.linalg.norm(P[263] - P[33]); li = (P[263] - P[33]) / D; d = H[0] - H[-1]; lg = np.linalg.norm(d); ax = d / lg; no = np.array([ax[1], -ax[0]]); no = no * (1 if no[1] < 0 else -1)
        return 100 * lg / D, 100 * (((H - H[-1]) @ no).max() - ((B - H[-1]) @ no).min()) / D, np.degrees(np.arcsin(np.clip(-(ax[0] * li[1] - ax[1] * li[0]) * (1 if s == 'droit' else -1), -1, 1)))
    for n, f in (('expression', 'cam_tete.npz'), ('repos', 'cam_tete_repos.npz')):
        z = np.load(raw / v / f); p = reperes(z['Xc'].astype(np.float64), ids) @ z['K'].astype(np.float64).T; P = np.zeros((478, 2)); P[ids] = p[:, :2] / p[:, 2:]
        for s in HAUT: a, b = m(L, s), m(P, s); out.setdefault(s, {})[n] = dict(largeur_pct=round(100 * (b[0] / a[0] - 1), 1), hauteur_pct=round(100 * (b[1] / a[1] - 1), 1), inclinaison_deg=round(float(b[2] - a[2]), 1))
    return out


def compare(A, B):
    """A photo, B rendu : ecarts et alertes"""
    pc = lambda a, b: 100 * (b / max(a, 1e-6) - 1); out, al = {}, []
    for s in A:
        a, b = A[s], B[s]; e = dict(largeur_pct=pc(a['largeur'], b['largeur']), hauteur_pct=pc(a['hauteur'], b['hauteur']), inclinaison_deg=b['inclinaison'] - a['inclinaison'], coins_pct=max(100 / a['iod'] * np.linalg.norm(np.array(b[k]) - a[k]) for k in ('coin_int', 'coin_ext')))
        if 'iris_clarte' in a and 'iris_clarte' in b: e.update(iris_clarte_pct=pc(a['iris_clarte'], b['iris_clarte']), iris_teinte=float(np.linalg.norm(np.subtract(b['iris_teinte'], a['iris_teinte']))))
        e['iris_taille_pct'] = pc(a['iris_taille'], b['iris_taille'])
        if 'iris_degage' in a and 'iris_degage' in b: e['iris_degage'] = min(0., b['iris_degage'] - a['iris_degage'])      # seulement si le rendu coupe l'iris plus que la photo : des cils sombres le prolongent
        e.update(cils_noirceur=b['cils_noirceur'] - a['cils_noirceur'], cils_hauteur_pct=pc(a['cils_hauteur'], b['cils_hauteur']) if a['cils_hauteur'] > .5 else 0., **({} if a['sourcil_cache'] else dict(sourcil_clarte_pct=pc(a['sourcil_clarte'], b['sourcil_clarte']), sourcil_teinte=float(np.linalg.norm(np.subtract(b['sourcil_teinte'], a['sourcil_teinte']))))))
        out[s] = {k: round(float(v), 3) for k, v in e.items()}; al += [f'{s} : {k} {v:+.2f} (seuil {SEUILS[k]})' for k, v in out[s].items() if abs(v) > SEUILS[k]]
    return out, al


def controler(noms, rendu='unlit', vue=None, dossier=None):
    J, infos = [], {}; tmp = Path(tempfile.mkdtemp(prefix='ctl_', dir=os.environ.get('TEMP'))); photos = {}
    for n in noms:
        R = SORTIE / n; rg = json.loads((R / 'reglages.json').read_text(encoding='utf-8')); raw = R / 'travail' / f'9F-bake-uv-{n}-multi-20261216'; v = vue or json.loads((raw / 'forme.json').read_text(encoding='utf-8'))['principale']; ph = np.asarray(ImageOps.exif_transpose(Image.open(rg['vues'][v])).convert('RGB'))
        im, boite, _ = recadre(ph, np.array(next(iter(json.loads((raw / v / 'mp.json').read_text()).values()))['L'])); Image.fromarray(im).save(tmp / f'photo_{n}.png'); photos[n] = im; J.append(dict(tete=n, vue=v, rendu=rendu, f=f'rendu_{n}', boite=boite, W=ph.shape[1], H=ph.shape[0]))
    import studio_serveur as s_
    for n in noms: s_.tete(n)                                         # une tete neuve se prepare a l'ouverture (expressions, poils, peau) : avant le navigateur, qui n'attend que 60 s
    ok = capture(J, tmp); im = {f'photo_{n}': tmp / f'photo_{n}.png' for n in noms}; rend = {}
    for n in noms:
        if not ok[f'rendu_{n}']: continue
        a = np.asarray(Image.open(tmp / f'rendu_{n}.png').convert('RGBA'), np.float64); al = a[..., 3:] / 255; rend[n] = (a[..., :3] * al + 120 * (1 - al)).astype(np.uint8); Image.fromarray(rend[n]).save(tmp / f'rendu_{n}.png'); im[f'rendu_{n}'] = tmp / f'rendu_{n}.png'
    L = reperes_images(im, tmp); res = {}
    for n in noms:
        if f'rendu_{n}' not in L or f'photo_{n}' not in L: res[n] = dict(erreur='visage non retrouve dans le rendu' if n in rend else 'capture impossible'); continue
        A, B = mesures(photos[n], L[f'photo_{n}']), mesures(rend[n], L[f'rendu_{n}']); e, al = compare(A, B); vi = visible(SORTIE / n, SORTIE / n / 'travail' / f'9F-bake-uv-{n}-multi-20261216' / J[noms.index(n)]['vue'] / 'cam_tete_repos.npz')
        for s, v in vi.items():
            e[s]['ouverture_visible_pct'] = round(v, 1); al += [f"{s} : ouverture_visible_pct {v:+.0f} (seuil {SEUILS['ouverture_visible_pct']})"] * (abs(v) > SEUILS['ouverture_visible_pct'])
        res[n] = dict(vue=J[noms.index(n)]['vue'], rendu=rendu, ecarts=e, alertes=al, maillage=maillage(SORTIE / n / 'travail' / f'9F-bake-uv-{n}-multi-20261216', J[noms.index(n)]['vue']), photo=A, rendu_mesures=B)
        out = Path(dossier) if dossier else SORTIE / n / 'controle'; out.mkdir(parents=True, exist_ok=True); (out / 'controle_yeux.json').write_text(json.dumps(res[n], indent=1), encoding='utf-8'); t = []
        for q, l in ((photos[n], L[f'photo_{n}']), (rend[n], L[f'rendu_{n}'])):
            y = int(l[[33, 263], 1].mean()); b = q[max(y - 230, 0):y + 170].copy(); t.append(b)
        Image.fromarray(np.concatenate(t)).save(out / 'controle_yeux.jpg', quality=93)
        d = []
        for q, l in ((photos[n], L[f'photo_{n}']), (rend[n], L[f'rendu_{n}'])):
            q = q.copy(); [cv2.polylines(q, [np.round(l[i]).astype(np.int32)], False, (60, 255, 60), 2, cv2.LINE_AA) for i in (*HAUT.values(), *BAS.values(), [168, 6, 197, 195, 5, 4, 1])]; d.append(q)
        Image.fromarray(np.concatenate(d, 1)).resize((COTE, COTE // 2)).save(out / 'controle_reperes.jpg', quality=90)
    shutil.rmtree(tmp, ignore_errors=True); return res


if __name__ == '__main__':
    a = sys.argv[1:]; noms = a[0].split(','); r = controler(noms, a[2] if len(a) > 2 else 'unlit', a[1] if len(a) > 1 and a[1] != '-' else None, a[3] if len(a) > 3 else None)
    for n, q in r.items():
        print('==', n, q.get('erreur', ''))
        for s, e in q.get('ecarts', {}).items(): print('  ', s, e); print('      photo', {k: np.round(np.asarray(v, float), 3).tolist() for k, v in q['photo'][s].items() if 'coin' not in k}); print('      rendu', {k: np.round(np.asarray(v, float), 3).tolist() for k, v in q['rendu_mesures'][s].items() if 'coin' not in k})
        print('   maillage', q.get('maillage'))
        if 'alertes' in q: print('   ALERTES' if q['alertes'] else '   OK', len(q['alertes']))
