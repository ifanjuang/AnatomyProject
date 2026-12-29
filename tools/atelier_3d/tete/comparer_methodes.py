"""Toutes les methodes d'une tete, jugees de la meme facon : chaque couche est rendue avec la camera de chaque photo, puis comparee a cette photo (tete seule, sans habit ni fond). worker.
usage : comparer_methodes.py <tete> [dossier] [une seule methode]  -> controle/methodes.json, methodes.jpg
LPIPS : ecart percu, 0 = identique. reperes : ecart des traits du visage, en % de sa hauteur, 0 = identique. identite : ressemblance de visage ArcFace, 1 = identique. contour : recouvrement de la tete, 1 = identique.
Une photo qui a servi a la methode l'avantage : 'vue' dit si la photo a servi ; seules les photos non vues prouvent quelque chose."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC, moteur; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, json, os, subprocess, tempfile, numpy as np, cv2, torch
from pathlib import Path
from PIL import Image, ImageOps
T = Path(__file__).parent; sys.path[:0] = [str(T)]; sys.path.append((moteur('Essais3D') + '/libs')); import controle_yeux as C, studio_serveur as S
os.environ.setdefault('TORCH_HOME', (moteur('Metrics') + '/torch_home'))
DET = ['maillage', 'cornee', 'coins de l', 'bord interne', 'film de larme', 'sourcils', 'cils', 'cheveux en meches']
# nom affiche : (couches, photos utilisees, reglage)
M = {'Maillage GNM + details': (DET, 'toutes'), 'FlexAvatar + detail photo': (['avatar photo'], 'toutes'), 'Sapiens2 5B une photo': (['Sapiens2 brut'], 'principale'), 'Sapiens2 5B en bloc': (['splats Sapiens2'], 'toutes'), 'SHARP': (['splats SHARP'], 'principale'), 'MATCH + miroir': (['splats MATCH'], 'toutes'), 'Hybride': (['splats hybrides'], 'toutes'), 'FaceLift': (['splats FaceLift'], 'principale')}
C.JS = C.JS.replace('for (const q of J.jobs) { await charger(q.tete);', 'let vu; for (const q of J.jobs) { if (vu !== q.tete) await charger(q.tete); vu = q.tete;').replace("choisirVue('' + i); renderer", """for (let k = 0; k < 400 && q.couches.some(n => !Object.keys(couches).some(c => c.startsWith(n))); k++) await new Promise(r => setTimeout(r, 100));
  for (const e of document.querySelectorAll('#couches input')) { const n = e.parentElement.textContent.trim(), on = q.couches.some(c => n === c || n.startsWith(c)); if (e.checked !== on) { e.checked = on; e.onchange({ target: e }); } }
  choisirVue('' + i); renderer""").replace("renderer.render(scene, camera);\n", "for (let k = 0; k < 14; k++) { dessine(); await new Promise(r => setTimeout(r, 120)); } dessine();\n")
REF = np.float32([[38.2946, 51.6963], [73.5318, 51.5014], [56.0252, 71.7366], [41.5493, 92.3655], [70.7299, 92.2041]])
CLE = {'Maillage': 'maillage', 'FlexAvatar': 'avatar', 'Sapiens2 5B en': 'sapiens', 'Sapiens2 5B une': 'brut', 'SHARP': 'sharp', 'MATCH': 'match', 'Hybride': 'hybride', 'FaceLift': 'facelift'}; us_ = lambda k: next(c for c in CLE if k.startswith(c))
def aligne(A, B):
    """rotation, echelle et deplacement par moindres carres, sans tirage au hasard : la meme image recoit toujours la meme note"""
    a, b = A.mean(0), B.mean(0); u, s, v = np.linalg.svd((B - b).T @ (A - a)); d = np.array([1, np.sign(np.linalg.det(u @ v))]); r = u @ np.diag(d) @ v; k = (s * d).sum() / ((A - a) ** 2).sum(); return np.c_[k * r, b - k * r @ a]


def main(nom, dossier=None, seul=None):
    S.tete(nom); R = C.SORTIE / nom; rg = json.loads((R / 'reglages.json').read_text(encoding='utf-8')); raw = next(R.glob('travail/9F-bake-uv-*')); pr = json.loads((raw / 'forme.json').read_text(encoding='utf-8'))['principale']; tmp = Path(tempfile.mkdtemp(prefix='met_', dir=os.environ.get('TEMP'))); J, ph, gros = [], {}, {}
    dispo = [c['nom'] for c in S.tete(nom)['couches']]; me = {k: v for k, v in M.items() if (not seul or seul in k) and any(d.startswith(v[0][0]) for d in dispo)}
    for v, f in rg['vues'].items():
        im = np.asarray(ImageOps.exif_transpose(Image.open(f)).convert('RGB')); L = np.array(next(iter(json.loads((raw / v / 'mp.json').read_text()).values()))['L']); z = np.load(raw / v / 'sapiens_raw_0.npz'); x0, y0 = z['crop_xy']; seg = np.zeros(im.shape[:2], np.uint8); h, w = z['seg'].shape; seg[y0:y0 + h, x0:x0 + w] = np.where(z['alpha'] > .5, z['seg'], 0); t = np.isin(seg, (2, 3, 4, 24, 25, 26, 27, 28)); n = cv2.connectedComponentsWithStats(t.astype(np.uint8))[2:0:-1]; lb = cv2.connectedComponentsWithStats(t.astype(np.uint8)); t = lb[1] == 1 + lb[2][1:, 4].argmax(); y, x = np.where(t); c = int(max(np.ptp(x), np.ptp(y)) * 1.1); b = [int((x.min() + x.max() - c) / 2), int((y.min() + y.max() - c) / 2), c]
        g = np.float32([[C.COTE / c, 0, -b[0] * C.COTE / c], [0, C.COTE / c, -b[1] * C.COTE / c]]); P = cv2.warpAffine(im, g, (C.COTE, C.COTE), flags=cv2.INTER_CUBIC, borderValue=(127,) * 3); m = cv2.warpAffine(t.astype(np.uint8), g, (C.COTE, C.COTE), flags=cv2.INTER_NEAREST) > 0; hab = cv2.warpAffine(((seg > 0) & ~t).astype(np.uint8), g, (C.COTE, C.COTE), flags=cv2.INTER_NEAREST) > 0; ph[v] = (P, m, hab, (L - b[:2]) * C.COTE / c)
        for i, (k, (co, _)) in enumerate(me.items()): J.append(dict(tete=nom, vue=v, rendu='unlit', f=f'm{i}_{v}', couches=co, boite=b, W=im.shape[1], H=im.shape[0])); io = np.linalg.norm(L[263, :2] - L[33, :2]); q_ = L[[33, 263, 61, 291], :2].mean(0); g0 = int(max(io * 1.5, np.ptp(L[:, 1]) * .55)); J.append(dict(J[-1], f=f'g{i}_{v}', boite=[int(q_[0] - g0 / 2), int(q_[1] - g0 / 2), g0])); gros[v] = (im, J[-1]['boite'])
    ok = C.capture(J, tmp); import lpips
    net = lpips.LPIPS(net='alex', verbose=False).eval(); res, pl = {}, []
    T3 = lambda a: torch.from_numpy(cv2.resize(a, (512, 512), interpolation=cv2.INTER_AREA).astype(np.float32) / 127.5 - 1).permute(2, 0, 1)[None]
    fi = {}
    for i in range(len(me)):
        for v in ph:
            if ok.get(f'm{i}_{v}'): a = np.asarray(Image.open(tmp / f'm{i}_{v}.png').convert('RGBA')).astype(np.float32); al = a[..., 3:] / 255; Image.fromarray((a[..., :3] * al + 127 * (1 - al)).astype(np.uint8)).save(tmp / f'r{i}_{v}.png'); fi[f'r{i}_{v}'] = tmp / f'r{i}_{v}.png'
    Lr = C.reperes_images(fi, tmp); INT = [33, 133, 159, 145, 263, 362, 386, 374, 70, 105, 107, 300, 334, 336, 1, 4, 98, 327, 168, 61, 291, 13, 14, 17, 152, 172, 397]
    def rep(L, l2):
        if l2 is None: return None
        e = l2[INT, :2] - L[INT]; e = e - np.median(e, 0); x = round(float(100 * np.median(np.linalg.norm(e, axis=1)) / np.ptp(L[:, 1])), 2); return x if x < 8 else None      # au-dela, le lecteur de reperes s'est perdu (profil)
        # % de la hauteur du visage
    PA = {}
    for i, (k, (_, us)) in enumerate(me.items()):
        li = []
        for v, (P, m, hab, L) in ph.items():
            if not ok.get(f'm{i}_{v}'): li.append(np.zeros((500, 500, 3), np.uint8)); continue
            a = np.asarray(Image.open(tmp / f'm{i}_{v}.png').convert('RGBA')).astype(np.float32); al = a[..., 3:] / 255; r = a[..., :3] * al + 127 * (1 - al); p = np.where(m[..., None], P, 127).astype(np.uint8); r = np.where(hab[..., None], 127, r).clip(0, 255).astype(np.uint8); s_ = (al[..., 0] > .5) & ~hab; sous = np.arange(C.COTE)[:, None] < L[152, 1]
            A_ = aligne(np.float32([L[[33, 133], :2].mean(0), L[[263, 362], :2].mean(0), L[1, :2], L[61, :2], L[291, :2]]), REF); k_ = np.linalg.norm(A_[0, :2]); fa, fb = tmp / f'ia_{v}.png', tmp / f'ib{i}_{v}.png'
            for a_, f_ in ((p, fa), (r, fb)): Image.fromarray(cv2.warpAffine(cv2.GaussianBlur(a_, (0, 0), max(.4 / k_, .1)), A_, (112, 112), flags=cv2.INTER_LINEAR)).save(f_)
            PA[f'{k}|{v}'] = [str(fa), str(fb)]
            with torch.inference_mode(): d = float(net(T3(p), T3(r)))
            res.setdefault(k, {})[v] = dict(cle=CLE.get(us_(k)), lpips=round(d, 3), reperes=rep(L, Lr.get(f'r{i}_{v}')), contour=round(float((s_ & m & sous).sum() / max(((s_ | m) & sous).sum(), 1)), 3), vue=us == 'toutes' or v == pr); li.append(cv2.resize(r, (500, 500), interpolation=cv2.INTER_AREA))
        pl.append(np.concatenate(li, 1))
    (tmp / 'paires.json').write_text(json.dumps(PA)); q_ = subprocess.run([(RAC + '/Face3D/venv-p3d/Scripts/python.exe'), '-I', str(T / 'identite.py'), str(tmp / 'paires.json')], capture_output=True, text=True)
    for k, x in (json.loads(q_.stdout) if not q_.returncode else {}).items(): a_, v_ = k.split('|'); res[a_][v_]['identite'] = x
    ref = np.concatenate([cv2.resize(np.where(m[..., None], P, 127).astype(np.uint8), (500, 500), interpolation=cv2.INTER_AREA) for P, m, _, _ in ph.values()], 1); O = Path(dossier) if dossier else R / 'controle'; O.mkdir(parents=True, exist_ok=True); (O / 'methodes.json').write_text(json.dumps(res, indent=1), encoding='utf-8'); Image.fromarray(np.concatenate([ref, *pl], 0)).save(O / 'methodes.jpg', quality=92)
    for v, (im, b) in gros.items() if dossier else []:
        G = np.float32([[1000 / b[2], 0, -b[0] * 1000 / b[2]], [0, 1000 / b[2], -b[1] * 1000 / b[2]]]); Image.fromarray(cv2.warpAffine(im, G, (1000, 1000), flags=cv2.INTER_CUBIC)).save(O / f'gros_photo_{v}.png')
        for i in range(len(me)):
            if ok.get(f'g{i}_{v}'): Image.open(tmp / f'g{i}_{v}.png').convert('RGBA').resize((1000, 1000), 3).save(O / f'gros_{i}_{v}.png')
    for k, r in res.items(): print(f'{k:28s}', *(f"{v} lpips {q['lpips']} reperes {q['reperes']} identite {q.get('identite')} contour {q['contour']}{'' if q['vue'] else ' (non vue)'} |" for v, q in r.items()))
if __name__ == '__main__': main(*sys.argv[1:])
