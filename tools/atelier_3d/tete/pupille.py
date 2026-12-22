"""Taille de la pupille et clarte de l'iris, lues sur les photos. worker.
usage : pupille.py <dossier des yeux (MAPS)> [pupille=0.38]
Reecrit oeil_left.png et oeil_right.png (les originaux sont gardes en oeil_*_avant.png, toujours relus : relancer ne cumule pas).
Pupille : taille fixe, choisie a l'oeil ; la mesurer sur les photos n'est pas fiable (reflets, yeux sombres : 0.20 a 0.54 pour une meme personne). Iris : meme rapport au blanc de l'oeil que sur la photo."""
import sys, json, numpy as np, cv2
from pathlib import Path
from PIL import Image
PUP_BASE, PUP_DEFAUT = .32, .38


def etirer(f, ri, p):
    """pupille de PUP_BASE a p : le tour de l'iris ne bouge pas"""
    M = f.shape[0]; y, x = np.mgrid[:M, :M].astype(np.float32); c = M / 2 - .5; r = np.hypot(x - c, y - c) / (M / 2 * ri); q = np.where(r < p, r * PUP_BASE / p, np.where(r < 1, PUP_BASE + (r - p) * (1 - PUP_BASE) / (1 - p), r)); k = (q / np.maximum(r, 1e-6)).astype(np.float32)
    return cv2.remap(f, c + (x - c) * k, c + (y - c) * k, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE), r


if __name__ == '__main__':
    D = Path(sys.argv[1]); p = float(sys.argv[2]) if len(sys.argv) > 2 else PUP_DEFAUT; yx = json.loads((D / 'yeux.json').read_text(encoding='utf-8'))
    bilan = []
    for s in ('left', 'right'):
        o, av = D / f'oeil_{s}.png', D / f'oeil_{s}_avant.png'
        if not av.exists(): av.write_bytes(o.read_bytes())
        f = (np.asarray(Image.open(av).convert('RGB'), np.float32) / 255) ** 2.2; ri = yx[s]['ri']; f, r = etirer(f, ri, p); f = f.clip(0, 1); Y = f.mean(-1); blanc = np.median(Y[(r > 1.15) & (r < 1.8)]); iris = np.median(Y[(r > .5) & (r < .88)]); k = 1.
        if 'iris_sur_blanc' in yx[s] and not yx[s].get('bicolore'): k = float(np.clip(1.25 * np.mean(yx[s]['iris_sur_blanc']) / max(iris / blanc, 1e-4), .35, 1.))
        t = np.clip((1.03 - r) / .08, 0, 1); f = f * (1 + (k - 1) * t * t * (3 - 2 * t))[..., None]; fl = cv2.GaussianBlur(f.astype(np.float32), (0, 0), .045 * ri * f.shape[0] / 2); w = np.exp(-((r - 1) / .08) ** 2)[..., None]; f = f * (1 - w) + fl * w; Image.fromarray((f ** (1 / 2.2) * 255 + .5).astype(np.uint8)).save(o); yx[s].update(pupille=round(p, 3), iris_gain=round(k, 3)); bilan.append(f'{s} iris/blanc {iris / blanc:.2f} -> {k * iris / blanc:.2f}')
    (D / 'yeux.json').write_text(json.dumps(yx, indent=1), encoding='utf-8'); print(f"OK pupille {p:.2f} de l'iris ; " + ' ; '.join(bilan))
