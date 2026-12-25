"""Ecart entre la tete affichee et chaque photo, zone par zone : le meme angle, la meme expression, la lumiere mesuree sur la photo. worker.
usage : ressemblance.py <tete> [dossier sortie]  -> controle/ressemblance.json et ressemblance.jpg (photo, rendu, zones)
Mesures, toutes relatives a la peau ou a l'ecart des yeux : teint (Lab), levres (Lab par rapport a la peau), sourcils (epaisseur, hauteur, noirceur), profil du nez, silhouette (cheveux compris).
note() donne un seul nombre par photo (0 = identique) : une correction n'est gardee que s'il baisse, sur la photo qui n'a pas servi quand il y en a une."""
import sys, json, os, tempfile, numpy as np, cv2
from pathlib import Path
from PIL import Image, ImageOps
T = Path(__file__).parent; sys.path.insert(0, str(T)); import controle_yeux as C
SOR = C.SORTIE; HAUT_S = {'d': [70, 63, 105, 66, 107], 'g': [300, 293, 334, 296, 336]}; BAS_S = {'d': [46, 53, 52, 65, 55], 'g': [276, 283, 282, 295, 285]}; LEV = [61, 185, 40, 39, 37, 0, 267, 269, 270, 409, 291, 375, 321, 405, 314, 17, 84, 181, 91, 146]; DED = [78, 191, 80, 81, 82, 13, 312, 311, 310, 415, 308, 324, 318, 402, 317, 14, 87, 178, 88, 95]
C.JS = C.JS.replace("choisirVue('' + i); renderer", "for (const k in poids) poids[k] = 0; if (q.expression && expr?.morphs.some(m => m.nom === v.photo)) poids[v.photo] = 1; if (expr) appliquerExpression(); for (let k = 0; k < 60 && aMechesQ(); k++) await new Promise(r => setTimeout(r, 200)); choisirVue('' + i); rendu(); renderer").replace("{ const J = __JOB__;", "{ const aMechesQ = () => donnees.couches.some(c => c.meches) && !couches['cheveux en meches']; const J = __JOB__;")
def lab(rgb): return cv2.cvtColor(np.float32(rgb).reshape(1, -1, 3) / 255, cv2.COLOR_RGB2LAB)[0]
def poly(L, ids, hw): m = np.zeros(hw, np.uint8); cv2.fillPoly(m, [np.int32(np.round(L[ids]))], 1); return m > 0
def mesures(im, L, face=True):
    """im RVB, L reperes dans l'image"""
    h = im.shape[:2]; io = np.linalg.norm(L[263] - L[33]); g = cv2.GaussianBlur(im, (0, 0), max(1, io / 120)); r = {}; joues = []
    for k in (50, 280, 205, 425, 151):
        x, y = L[k]; q = int(io * .10); a = g[max(int(y) - q, 0):int(y) + q, max(int(x) - q, 0):int(x) + q].reshape(-1, 3)
        if len(a) > 50: joues.append(np.median(a, 0))
    if not joues: return r
    J = lab(np.array(joues)); p = np.median(J, 0); r['peau'] = p.tolist(); m = poly(L, LEV, h) & ~poly(L, DED, h); m = cv2.erode(m.astype(np.uint8), np.ones((3, 3))) > 0
    if m.sum() > 60: r['levres'] = (np.median(lab(g[m]), 0) - p).tolist()
    lu = cv2.cvtColor(g, cv2.COLOR_RGB2LAB)[..., 0].astype(np.float32) / 2.55
    for s in 'dg':
        A, B = L[HAUT_S[s]], L[BAS_S[s]]; cx = np.concatenate([A, B]); u = L[263] - L[33]; u = u / np.linalg.norm(u); n = np.array([u[1], -u[0]]); c = cx.mean(0); X = (cx - c) @ u; x0, x1 = X.min(), X.max(); H = io * .30; N = 80; gx = np.linspace(x0, x1, 60); gy = np.linspace(-H, H, N); P = c + gx[:, None, None] * u + gy[None, :, None] * n; v = cv2.remap(lu, P[..., 0].astype(np.float32), P[..., 1].astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)      # colonnes perpendiculaires au sourcil, vers le haut
        oeil = ((L[[33, 159, 133]] if s == 'd' else L[[263, 386, 362]]).mean(0) - c) @ n; bas = oeil + io * .075; ok = gy > bas; fond = np.quantile(v[:, ok], .8, axis=1, keepdims=True); d = np.where(ok, np.clip(fond - v, 0, None), 0); s_ = max(.35 * np.quantile(d, .97), 4); q = d > s_; q = cv2.morphologyEx(q.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)) > 0; mil = q[12:48]; e = mil.sum(1) * (gy[1] - gy[0]); bon = e > 0
        if bon.mean() < .5: continue
        ce = (mil * gy).sum(1) / np.maximum(mil.sum(1), 1); r['sourcil_' + s] = dict(epaisseur=float(100 * np.median(e[bon]) / io), hauteur=float(100 * (np.median(ce[bon]) - oeil) / io), noirceur=float(np.median(d[q])))
    return r
def silhouette(a): return cv2.morphologyEx((a > 128).astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8)) > 0
def compare(nom, dossier=None, rendu='pbr', planche=True):
    import studio_serveur as S; S.tete(nom)                            # prepare tout ce qui manque avant d'ouvrir le navigateur, qui n'attend pas longtemps
    R = SOR / nom; rg = json.loads((R / 'reglages.json').read_text(encoding='utf-8')); raw = R / 'travail' / f'9F-bake-uv-{nom}-multi-20261216'; tmp = Path(tempfile.mkdtemp(prefix='res_', dir=os.environ.get('TEMP'))); J, ph, cl = [], {}, {}
    for v, f in rg['vues'].items():
        im = np.asarray(ImageOps.exif_transpose(Image.open(f)).convert('RGB')); L = np.array(next(iter(json.loads((raw / v / 'mp.json').read_text()).values()))['L']); d = np.ptp(L, axis=0).max(); c = (L.min(0) + L.max(0)) / 2; b = [float(c[0] - 1.35 * d), float(c[1] - 1.35 * d), float(2.7 * d)]; k = C.COTE / b[2]; M = np.array([[k, 0, -k * b[0]], [0, k, -k * b[1]]]); ph[v] = (cv2.warpAffine(im, M, (C.COTE, C.COTE), flags=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE), L * k + M[:, 2]); J.append(dict(tete=nom, vue=v, rendu=rendu, f=v, boite=b, W=im.shape[1], H=im.shape[0], expression=True)); q = raw / v / 'classes.png'
        if q.exists():
            from ajuste_commun import cadre                              # ce masque est recadre autour du visage : 1 visage, 2 cheveux, 3 cou, 4 habits, 0 fond
            a_ = raw / v / 'cam_tete_avant_contour.npz'; d_ = np.load(a_ if a_.exists() else raw / v / 'cam_tete.npz'); bx = cadre(d_['Xc'].astype(float), np.load(raw / v / 'cam_tete.npz')['K'].astype(float), *im.shape[:2]); z = np.zeros(im.shape[:2], np.uint8); z[bx[1]:bx[3], bx[0]:bx[2]] = cv2.resize(cv2.imread(str(q), 0), (bx[2] - bx[0], bx[3] - bx[1]), interpolation=cv2.INTER_NEAREST); cl[v] = cv2.warpAffine(z, M, (C.COTE, C.COTE), flags=cv2.INTER_NEAREST)
    ok = C.capture(J, tmp); rend = {}
    for v in ph:
        if ok.get(v): a = np.asarray(Image.open(tmp / f'{v}.png').convert('RGBA')); rend[v] = a
    ims = {}
    for v, a in rend.items(): al = a[..., 3:] / 255.; i = (a[..., :3] * al + 120 * (1 - al)).astype(np.uint8); Image.fromarray(i).save(tmp / f'r_{v}.png'); ims['r_' + v] = tmp / f'r_{v}.png'
    Lr = C.reperes_images(ims, tmp); out, pl = {}, []
    for v, (im, L) in ph.items():
        if v not in rend: continue
        a = rend[v]; r = (a[..., :3] * (a[..., 3:] / 255.)).astype(np.uint8); l2 = Lr.get('r_' + v); A = mesures(im, L); B = mesures(r, l2) if l2 is not None else {}; e = {}; io = np.linalg.norm(L[263] - L[33])
        if 'peau' in A and 'peau' in B: e['teint_L'], e['teint_a'], e['teint_b'] = (np.array(B['peau']) - A['peau']).tolist()
        if 'levres' in A and 'levres' in B: e['levres_L'], e['levres_a'], e['levres_b'] = (np.array(B['levres']) - A['levres']).tolist()
        for s in 'dg':
            if 'sourcil_' + s in A and 'sourcil_' + s in B: [e.__setitem__(f'sourcil_{s}_{k}', B['sourcil_' + s][k] - A['sourcil_' + s][k]) for k in ('epaisseur', 'hauteur', 'noirceur')]
        if v in cl:
            z = cl[v]; p = np.isin(z, (1, 2, 3)); ment = int(L[152, 1]); bas = np.arange(C.COTE)[:, None] < ment; p &= bas; q = silhouette(a[..., 3]) & bas; e['silhouette_iou'] = float((p & q).sum() / max((p | q).sum(), 1)); tour = (L[1, 0] - (L[234, 0] + L[454, 0]) / 2) / max(np.abs(L[454, 0] - L[234, 0]), 1)
            if abs(tour) > .35 or np.abs(L[454, 0] - L[234, 0]) < .55 * np.ptp(L[:, 1]):      # profil ou trois quarts : bord du visage, ligne par ligne, du front au menton
                g = -1 if L[1, 0] < (L[234, 0] + L[454, 0]) / 2 else 1; f = z == 1; y = np.linspace(L[9, 1], L[152, 1], 60).astype(int); bord = lambda m: np.array([(np.where(m[k])[0].min() if g < 0 else np.where(m[k])[0].max()) if m[k].any() else np.nan for k in y], float); d = g * (bord(q) - bord(f)) / io * 100; e['profil'] = [None if not np.isfinite(x) else round(float(x), 1) for x in d]; e['profil_moyen'] = float(np.nanmean(np.abs(d - np.nanmedian(d))))
        out[v] = dict(ecarts={k: (round(x, 2) if isinstance(x, float) else x) for k, x in e.items()}, photo=A, rendu=B)
        if planche: w = np.where(a[..., 3:] > 0, r, 24).astype(np.uint8); pl.append(np.concatenate([cv2.resize(im, (700, 700), interpolation=cv2.INTER_AREA), cv2.resize(w, (700, 700), interpolation=cv2.INTER_AREA)], 0))
    O = Path(dossier) if dossier else R / 'controle'; O.mkdir(parents=True, exist_ok=True); (O / 'ressemblance.json').write_text(json.dumps(out, indent=1), encoding='utf-8')
    if pl: cv2.imwrite(str(O / 'ressemblance.jpg'), np.concatenate(pl, 1)[..., ::-1], [1, 92])
    return out
POIDS = dict(teint_a=1., teint_b=.7, levres_a=.7, levres_b=.4, levres_L=.4, epaisseur=1.2, hauteur=1.2, noirceur=.25, profil_moyen=1.5)
def note(e): return float(sum(w * abs(v) for k, v in e.items() if not isinstance(v, list) for q, w in POIDS.items() if k == q or k.startswith('sourcil') and k.endswith(q)) + 60 * (1 - e.get('silhouette_iou', 1)))
if __name__ == '__main__':
    o = compare(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
    for v, q in o.items(): print(v, 'note %.1f' % note(q['ecarts']), {k: x for k, x in q['ecarts'].items() if k != 'profil'}); 'profil' in q['ecarts'] and print('   profil (front -> menton, % ecart des yeux)', q['ecarts']['profil'][::4])
