"""Carte d'eau sur la peau : gouttes et trainees (rouge), coulures (vert), film flou (bleu). 1024 px repetables = EAU_MM. worker.
usage : eau.py                              -> eau.png dessinee par calcul (faite toute seule au premier affichage)
        eau.py <gouttes.png> <coulures.png> -> eau.png d'apres deux images en niveaux de gris, repetables, le bas en bas
teint.js la pose par projection de face et de cote, dans le repere du corps : les coulures descendent, partout a la meme echelle."""
import sys, numpy as np
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent)); from chemins import donnee
from PIL import Image
from scipy import ndimage as ndi
T = Path(__file__).parent; N = 1024; EAU_MM = 150.


def gouttes(r):
    """gouttes rondes un peu irregulieres, et trainees courtes qui ondulent en descendant"""
    a = np.zeros((N, N), np.float32)
    def pose(x, y, ra, f):
        n = int(np.ceil(ra)) + 1; j, i = np.arange(int(y) - n, int(y) + n + 1), np.arange(int(x) - n, int(x) + n + 1); d = ((j[:, None] - y) ** 2 + (i[None] - x) ** 2) / ra ** 2; g = np.ix_(j % N, i % N); a[g] = np.maximum(a[g], f * np.clip(1 - d, 0, 1) ** .6)
    for _ in range(620):
        x, y, ra, f = r.uniform(0, N), r.uniform(0, N), r.uniform(2.2, 5.6), r.uniform(.5, 1)
        for _ in range(3): pose(x + r.normal(0, ra * .25), y + r.normal(0, ra * .25), ra * r.uniform(.75, 1), f)
    for _ in range(430):
        x, y, v, lg, ra, f = r.uniform(0, N), r.uniform(0, N), 0., r.gamma(2., 16.), r.uniform(.8, 2.2), r.uniform(.2, .75); gros = r.random() < .12; n = max(6, int(lg))
        for k in range(n): v = .86 * v + r.normal(0, .22); x += v; y += 1; t = k / n; pose(x, y, max(.8, ra * (.5 + (2.6 if gros else .9) * t ** 2) * (1 if t < .93 else .8)), f * (.45 + .55 * t))
    return ndi.gaussian_filter(a, .6, mode='wrap')


def coulures(r):
    """bords d'eau seches qui descendent : lignes de niveau d'un bruit etire vers le bas"""
    b = lambda sy, sx: (lambda q: q / q.std())(ndi.gaussian_filter(r.normal(0, 1, (N, N)), (sy, sx), mode='wrap')); q = b(70, 8) + .22 * b(18, 5) + .07 * b(5, 3); g = np.hypot(np.roll(q, -1, 0) - np.roll(q, 1, 0), np.roll(q, -1, 1) - np.roll(q, 1, 1)) / 2 + 1e-3; a = np.zeros((N, N), np.float32)
    for niveau in (-.9, .15, 1.1): a = np.maximum(a, np.exp(-(np.abs(q - niveau) / g / 1.1) ** 2) * np.clip(.55 + .45 * b(26, 14), 0, 1))
    pleine = np.clip(b(16, 5) - 1.9, 0, 1) * .8; return np.clip(np.maximum(a * np.clip(.5 + .7 * b(60, 40), 0, 1), pleine), 0, 1)


def fabrique(sortie=None, images=None):
    sortie = sortie or donnee('eau.png')
    if images: g, c = (np.asarray(Image.open(p).convert('L').resize((N, N), Image.LANCZOS), np.float32) / 255 for p in images)
    else: r = np.random.default_rng(12); g, c = gouttes(r), coulures(r)
    dome = lambda x, s: (lambda y: y * min(1 / max(np.quantile(y, .998), 1e-6), 3))(ndi.gaussian_filter(x, s, mode='wrap')); g, c = dome(g, 2.2), dome(c, 1.3)      # hauteur d'eau bombee : a bords droits, une goutte ressemble a une griffure
    f = ndi.gaussian_filter(np.maximum(g, .7 * c), 9, mode='wrap'); f = f / max(np.quantile(f, .995), 1e-6); u8 = lambda x: (np.clip(x, 0, 1) * 255 + .5).astype(np.uint8); Image.fromarray(np.dstack([u8(g), u8(c), u8(f)])).save(sortie); return sortie


if __name__ == '__main__': print('OK', fabrique(images=sys.argv[1:3] if len(sys.argv) > 2 else None))
