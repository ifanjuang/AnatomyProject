"""Reglages de couleur de l'albedo (la texture couleur) ; les autres cartes ne sont pas touchees. worker, -I.
usage : couleur_maps.py <albedo.png> <sortie.png> <reglages json>
reglages (tous facultatifs, neutres par defaut) :
  exposition (IL, 0)          multiplie la lumiere : +1 = deux fois plus clair (en lineaire)
  temperature (K, 6500)       blanc de la photo a corriger : 5000 = photo trop chaude (on refroidit), 8000 = trop froide
  teinte (-100..100, 0)       vert (-) / magenta (+)
  dominante (0..1, 0)         retire une part de la dominante de couleur de la peau (moyenne ramenee vers un gris de meme luminance)
  saturation (0..2, 1)        1 = inchange
  rotation_teinte (deg, 0)    tourne les teintes
  gamma (0.5..2, 1)           courbe des tons moyens (>1 eclaircit)
  attenuation (0..1, 1)       melange final avec l'original (1 = reglage complet)
Les zones noires (non couvertes) restent noires. Ecrit aussi <sortie>.json (reglages, ecart moyen)."""
import sys, json, math, numpy as np
from PIL import Image

def kelvin_rgb(T):                                          # approximation du corps noir (Tanner Helland), rgb 0..1
    t = T / 100.0
    r = 1.0 if t <= 66 else min(1, max(0, 329.698727446 * (t - 60) ** -0.1332047592 / 255))
    g = min(1, max(0, (99.4708025861 * math.log(t) - 161.1195681661) / 255)) if t <= 66 else min(1, max(0, 288.1221695283 * (t - 60) ** -0.0755148492 / 255))
    b = 1.0 if t >= 66 else (0.0 if t <= 19 else min(1, max(0, (138.5177312231 * math.log(t - 10) - 305.0447927307) / 255)))
    return np.array([r, g, b])

def regler(a, R):
    """a : image sRGB 0..1 (h,w,3). Renvoie l'image reglee, sRGB 0..1."""
    vide = a.sum(2) < .03
    lin = np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4)
    lin = lin * 2 ** float(R.get('exposition', 0))
    T = float(R.get('temperature', 6500))
    if T != 6500:
        g_ = kelvin_rgb(6500) / kelvin_rgb(T); lin = lin * (g_ / g_[1])
    te = float(R.get('teinte', 0))
    if te: lin = lin * np.array([1 + te / 400, 1 - te / 400, 1 + te / 400])
    Y = (lin * [.2126, .7152, .0722]).sum(2, keepdims=True)
    d = float(R.get('dominante', 0))
    if d > 0:
        m = ~vide & (Y[..., 0] > .02)
        moy = lin[m].mean(0); ym = (moy * [.2126, .7152, .0722]).sum(); lin = lin * (1 - d + d * ym / np.maximum(moy, 1e-6))
        Y = (lin * [.2126, .7152, .0722]).sum(2, keepdims=True)
    sat, rot = float(R.get('saturation', 1)), float(R.get('rotation_teinte', 0))
    if sat != 1 or rot:
        c = lin - Y; th = math.radians(rot); k = np.array([1, 1, 1]) / math.sqrt(3)
        if rot: c = c * math.cos(th) + np.cross(k, c) * math.sin(th) + k * (c @ k)[..., None] * (1 - math.cos(th))   # rotation autour du gris
        lin = Y + c * sat
    lin = np.clip(lin, 0, 1)
    gm = float(R.get('gamma', 1))
    if gm != 1: lin = lin ** (1 / gm)
    out = np.where(lin <= .0031308, lin * 12.92, 1.055 * lin ** (1 / 2.4) - .055)
    at = float(R.get('attenuation', 1)); out = a + (out - a) * at
    out[vide] = a[vide]; return np.clip(out, 0, 1)

if __name__ == '__main__':
    src, dst, R = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])
    a = np.asarray(Image.open(src).convert('RGB'), np.float32) / 255.
    o = np.empty_like(a); B = max(1, (1 << 22) // a.shape[1])
    for y in range(0, a.shape[0], B): o[y:y + B] = regler(a[y:y + B], R) if not R.get('dominante') else o[y:y + B]
    if R.get('dominante'): o = regler(a, R)                  # la dominante se mesure sur toute l'image
    Image.fromarray((o * 255 + .5).astype(np.uint8)).save(dst)
    json.dump(dict(source=src, reglages=R, ecart_moyen_255=float(np.abs(o - a).mean() * 255), provenance='albedo observe, couleur reglee a la main'),
              open(dst.rsplit('.', 1)[0] + '.json', 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
    print('OK couleur', dst, 'ecart moyen %.1f/255' % (np.abs(o - a).mean() * 255))
