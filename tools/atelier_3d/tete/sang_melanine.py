"""Cartes de sang et de melanine tirees de la couleur de peau (BioSkin, Meta, MIT). worker.
usage : sang_melanine.py <albedo.png> <dossier sortie> [json : sang, melanine (multiplicateurs, 1 = inchange), pixels par lot]
Ecrit melanine.png, sang.png, epaisseur.png, oxygene.png, occlusion.png (16 bits), bio.json, et couleur.png si un multiplicateur differe de 1.
La couleur modifiee = albedo d'origine x (peau recalculee modifiee / peau recalculee) : le detail de la photo reste, seule la teinte bouge.
Calcul pixel par pixel, donc a n'importe quelle taille. Estimation plausible, rien n'est mesure."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC, moteur; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, json, numpy as np, cv2, torch
from pathlib import Path
BIO = Path((moteur('BioSkin') + '/src')); NOMS = ('melanine', 'sang', 'epaisseur', 'oxygene', 'type_melanine', 'occlusion'); EXP = (3, 4)      # melanine et sang : le reseau travaille sur la racine cubique / quatrieme
def lin(x): return np.where(x <= .04045, x / 12.92, ((x + .055) / 1.055) ** 2.4).astype(np.float32)
def srgb(x): x = np.clip(x, 0, 1); return np.where(x <= .0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - .055)
def peau_seule(x, uv_tete=True):                                      # 1 sur la peau, 0 sur poils, narines, yeux et zones vides : gris ou presque noir n'est pas de la peau
    f = cv2.GaussianBlur(x, (0, 0), max(1., x.shape[1] / 700)); g = lambda v, a, b: np.clip((v - a) / (b - a), 0, 1); m = g(f[..., 2] / np.maximum(f[..., 0], 1e-4), 1.12, 1.4) * g(f.max(-1), .05, .12)
    if uv_tete:                                                        # ilots des yeux du depliage FLAME
        sys.path.insert(0, str(Path(__file__).parent)); import flame_outils as fo, chemins; D = np.load(chemins.CH['FLAME_ASSETS']); o = np.isin(fo.F, np.concatenate([fo.idx('left_eyeball'), fo.idx('right_eyeball')])).all(1); c = np.zeros(x.shape[:2], np.uint8); h, w = c.shape
        for t in D['uvs'][D['uv_faces'][o]]: cv2.fillConvexPoly(c, np.int32(np.round(np.stack([t[:, 0] * w, (1 - t[:, 1]) * h], 1))), 1)
        m = m * (cv2.dilate(c, np.ones((3, 3), np.uint8)) == 0)
    return cv2.GaussianBlur(m.astype(np.float32), (0, 0), max(1., x.shape[1] / 700)) * (x.max(-1) > .004)
class Peau:
    def __init__(s, dev='cuda'):
        s.dev = dev; s.w = {k.replace('module.', ''): v.to(dev) for k, v in torch.load(BIO / 'pretrained_models/BioSkinAO.pt', map_location='cpu', weights_only=True).items()}
        sys.path.insert(0, str(BIO)); from bioskin.spectrum.color_spectrum import ColorSpectrum; s.sp = ColorSpectrum(torch.device(dev), 200)      # 380-780 nm, pas de 2 nm
    def _r(s, x, n):
        L = lambda x, k: x @ s.w[f'{k}.weight'].T + s.w[f'{k}.bias']; return torch.sigmoid(L(torch.tanh(L(torch.tanh(L(x, f'fc_{n}_in')), f'fc_{n}')), f'fc_{n}_out'))
    @torch.no_grad()
    def analyse(s, bgr, lot=1 << 19): x = torch.from_numpy(bgr.reshape(-1, 3)); return torch.cat([s._r(b.to(s.dev), 'enc').cpu() for b in x.split(lot)])
    @torch.no_grad()
    def rend(s, p, lot=1 << 19): return torch.cat([s.sp.spectrum_to_rgb(s._r(b.to(s.dev), 'dec')[:, :200]).cpu() for b in p.split(lot)]).numpy()
def modifie(p, sang=1., melanine=1.):
    q = p.clone(); q[:, 0] = (q[:, 0] ** 3 * melanine).clamp(0, 1) ** (1 / 3); q[:, 1] = (q[:, 1] ** 4 * sang).clamp(0, 1) ** .25; return q
if __name__ == '__main__':
    A, O = Path(sys.argv[1]), Path(sys.argv[2]); O.mkdir(parents=True, exist_ok=True); R = {**dict(sang=1., melanine=1., tete=True), **(json.loads(sys.argv[3]) if len(sys.argv) > 3 else {})}
    im = cv2.imread(str(A), cv2.IMREAD_UNCHANGED); mx = 65535. if im.dtype == np.uint16 else 255.; al = im[..., 3:] if im.shape[2] == 4 else None; x = lin(im[..., :3] / mx); h, w = x.shape[:2]; P = Peau(); p = P.analyse(x); r = P.rend(p).reshape(h, w, 3)
    m = peau_seule(x, R['tete']); vis = m > .5; e = np.abs(srgb(r) - srgb(x)).mean(-1)[vis] * 255; q = p.numpy().copy(); q[:, 0] **= 3; q[:, 1] **= 4; q = q.reshape(h, w, -1); bil = dict(taille=[w, h], ecart_reconstruction_255=dict(median=float(np.median(e)), p95=float(np.quantile(e, .95))), reglages=R); u16 = lambda v: (np.clip(v, 0, 1) * 65535 + .5).astype(np.uint16)
    for i, n in enumerate(NOMS):
        if n == 'type_melanine': continue
        v = q[..., i]; k = 1.
        if i < 2: k = float(np.quantile(v[vis], .995)); bil[n] = dict(blanc_vaut=k, median=float(np.median(v[vis])), p5=float(np.quantile(v[vis], .05)), p95=float(np.quantile(v[vis], .95)))      # l'image va de 0 a blanc_vaut
        cv2.imwrite(str(O / f'{n}.png'), u16(v / k * (m if i < 2 else 1)))
    if R['sang'] != 1 or R['melanine'] != 1:
        k = np.clip(P.rend(modifie(p, R['sang'], R['melanine'])).reshape(h, w, 3) / np.maximum(r, 1e-4), 0, 4); c = srgb(x * (1 + (k - 1) * m[..., None])); c = (c * mx + .5).astype(im.dtype); cv2.imwrite(str(O / 'peau.png'), u16(m)); cv2.imwrite(str(O / 'couleur.png'), c if al is None else np.concatenate([c, al], -1))
    (O / 'bio.json').write_text(json.dumps(bil, indent=1), encoding='utf-8'); print('OK sang et melanine', json.dumps(bil))
