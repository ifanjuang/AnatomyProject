"""Detail fin de l'iris, calcule : fibres radiales ondulees, collerette, cryptes, centre un peu plus chaud. La photo donne la couleur et les taches ;
ce module n'ajoute que ce qu'elle est trop petite pour montrer. Motif plausible et propre a chaque tete (graine), pas mesure.
usage de controle : iris_detail.py <sortie.jpg>"""
import sys, numpy as np, cv2
from functools import lru_cache
from pathlib import Path
from scipy import ndimage as ndi
sys.path.insert(0, str(Path(__file__).parent)); from chemins import donnee
NA, NR, R0 = 3072, 640, .28                                           # carte polaire : angle x rayon, de R0 a 1 (bord de l'iris)


def _bruit(g, n, s):
    x = ndi.gaussian_filter1d(g.normal(0, 1, n), s, mode='wrap'); return x / max(np.abs(x).max(), 1e-9)


@lru_cache(8)
def carte(graine):
    """retour (NR, NA, 2) : facteur de clarte (moyenne 1 par anneau), chaleur 0-1"""
    g = np.random.default_rng(graine); y = lambda r: (r - R0) / (1 - R0) * NR; larg = NA + 512; A = np.zeros((NR, larg), np.float32); co = .50 + .035 * _bruit(g, NA, 60) + .022 * _bruit(g, NA, 14); C = lambda a: co[np.asarray(a).astype(int) % NA]
    onde = [np.stack([_bruit(g, NA, 90) for _ in range(5)]), np.stack([_bruit(g, NA, 25) for _ in range(5)])]
    def fibre(a, r0, r1, amp, ep, im, dev=1.):
        t = np.linspace(0, 1, 26); r = r0 + (r1 - r0) * t; k = np.minimum((r - R0) / (1 - R0) * 4, 3.999); i = k.astype(int); f = k - i; f = f * f * (3 - 2 * f); ai = int(a) % NA
        d = 26 * (onde[0][i, ai] * (1 - f) + onde[0][i + 1, ai] * f) + 9 * (onde[1][i, ai] * (1 - f) + onde[1][i + 1, ai] * f) + dev * 5 * np.sin(2 * np.pi * (t * g.uniform(.6, 1.8) + g.random())); p = np.stack([a + d + 128, y(r)], 1)
        for q in ((p,) if 260 < a < NA - 260 else (p, p + [NA, 0], p - [NA, 0])): cv2.polylines(im, [np.round(q * 16).astype(np.int32)], False, float(amp), ep, cv2.LINE_AA, 4)
    F = np.zeros((NR, larg), np.float32)
    for ep, nb, lo, hi in ((5, 150, .25, .55), (3, 330, .35, .8), (2, 520, .45, 1.)):                                  # faisceaux larges, puis fibres fines par-dessus
        im = np.zeros_like(F)
        for a in g.uniform(0, NA, nb): fibre(a, C(a) - g.uniform(0, .03), g.uniform(.84, 1.02), g.uniform(lo, hi), ep, im)
        F = np.maximum(F * .92, im)
    I = np.zeros_like(F)
    for a in g.uniform(0, NA, 430): fibre(a, R0, C(a) + g.uniform(-.02, .02), g.uniform(.35, .85), 2, I, .4)              # zone de la pupille : fibres courtes et serrees
    rr = np.linspace(R0, 1, NR)[:, None]; cm = np.r_[co[-128:], co, co[:384]][None]; dedans = np.clip((cm - rr) / .02, 0, 1); H = F * (1 - dedans) + .75 * I * dedans; H = ndi.gaussian_filter(H, (1.2, .6))
    H += .42 * np.exp(-((rr - cm) / .014) ** 2) * (.55 + .45 * np.r_[(q := _bruit(g, NA, 22))[-128:], q, q[:384]][None])        # collerette : liseré clair irregulier
    aa, trou, lis = np.arange(larg)[None] - 128., np.zeros_like(F), np.zeros_like(F)                                         # cryptes : lentilles sombres au bord clair, surtout contre la collerette
    for k in range(int(g.integers(8, 14))):
        a = g.uniform(0, NA); pres = g.random() < .72; lr = g.uniform(.035, .085) if pres else g.uniform(.05, .11); la = g.uniform(22, 58) if pres else g.uniform(16, 34); r = C(a) + lr * 1.05 if pres else g.uniform(.72, .88); da = (aa - a + NA / 2) % NA - NA / 2; e = np.sqrt((da / la) ** 2 / np.maximum(1 - ((rr - r) / lr) ** 2 * .75, .08) + ((rr - r) / lr) ** 2 * .6); trou = np.maximum(trou, np.clip((1.05 - e) / .35, 0, 1) * g.uniform(.45, .9)); lis = np.maximum(lis, np.exp(-((e - 1.12) / .11) ** 2) * .4)
    H = H * (1 - .75 * trou) + lis; H = H[:, 128:128 + NA]; trou = trou[:, 128:128 + NA]
    M = .45 + H; M -= .42 * trou * .8; M = np.maximum(M, .08); M /= ndi.gaussian_filter1d(M.mean(1), 14)[:, None]; M = 1 + (M - 1) * np.clip((1.0 - rr) / .06, .25, 1)
    ch = np.clip((cm[:, 128:128 + NA] + .02 - rr) / .06, 0, 1); return np.stack([M, ch], -1).astype(np.float32)


@lru_cache(1)
def references():
    """images d'iris de reference (iris_refs.py) : (cartes lineaires, teintes moyennes) ou None"""
    f = donnee('iris_refs/cartes.npz')
    if not f.exists(): return None
    c = np.load(f)['cartes'].astype(np.float32)[:, 14:]; m = c.reshape(len(c), -1, 3).mean(1); return c, m / m.mean(1, keepdims=True)


@lru_cache(8)
def carte_ref(k):
    """relief de l'iris k (clarte / clarte lissee) et sa teinte / teinte moyenne"""
    c = references()[0][k]; Y = c.mean(-1) + 1e-3; q = lambda a, s: ndi.gaussian_filter(a, s, mode=('nearest', 'wrap')); M = Y / q(Y, (90, 420)); t = np.stack([q(c[..., i], (3, 3)) for i in range(3)], -1) + 2e-3; t = t / t.mean(-1, keepdims=True); m = c.reshape(-1, 3).mean(0); return M, np.log(t / (m / m.mean()))


def choisir(m, blanc):
    """reference la plus proche : m = couleur mediane de l'iris de la personne. Yeux sombres : seulement les iris bruns (les autres ont un bord bleu)"""
    _, T = references(); t = m / max(m.mean(), 1e-5); cl = m.mean() / blanc; L = np.log(np.maximum(T, .05)); c = L[:, 0] - L[:, 2]; d = np.abs(c * .55 - np.log(t[0] / t[2])) + .12 * (np.arange(len(T)) > 4)
    if t[0] / t[2] > (1.3 if cl < .10 else 1.7): d = d + 9 * (c < 1.8)
    return int(d.argmin())


def poser_reference(rgb, u, v, cote, blanc, k, force=1., pup=.32, couleur='photo'):
    """motif de l'iris de reference k ; couleur 'photo' : la teinte moyenne et les taches de la personne restent ; 'iris' : celle de la reference"""
    C, _ = references(); r = np.hypot(u, v); M, H = carte_ref(k); a = (np.arctan2(v, -u if cote else u) / (2 * np.pi)) % 1; px = [np.clip((r - pup) / (1 - pup), 0, 1) * (M.shape[0] - 1), a * M.shape[1]]; f = lambda c: ndi.map_coordinates(np.pad(c, ((0, 0), (0, 2)), mode='wrap'), px, order=1, mode='nearest')
    if couleur == 'iris':
        w = (np.clip((1.02 - r) / .05, 0, 1) * np.clip((r - pup + .01) / .04, 0, 1))[..., None]; q = np.stack([f(C[k][..., i]) for i in range(3)], -1) * blanc * .8; return np.clip(rgb * (1 - w) + q * w, 0, 1)
    w = np.clip((1.03 - r) / .05, 0, 1) * np.clip((r - pup - .01) / .05, 0, 1); g = 1 + (np.clip(f(M), .15, 3.) - 1) * w * force; h = np.stack([f(H[..., i]) for i in range(3)], -1); lis = rgb.mean(-1, keepdims=True); out = rgb * g[..., None] * np.exp(np.clip(h, -.7, .7) * .30 * w[..., None] * force); return np.clip(out * (lis * g[..., None] / np.maximum(out.mean(-1, keepdims=True), 1e-5)), 0, 1)


def appliquer(rgb, u, v, graine, blanc, force=1.):
    """rgb lineaire lu sur la photo aux points (u, v), en rayons d'iris. Les iris sombres cachent leurs fibres : effet reduit d'autant"""
    r = np.hypot(u, v); a = (np.arctan2(v, u) / (2 * np.pi)) % 1; c = carte(graine); px = [(np.clip(r, R0, 1) - R0) / (1 - R0) * (NR - 1), a * NA]; m, ch = (ndi.map_coordinates(np.pad(c[..., k], ((0, 0), (0, 2)), mode='wrap'), px, order=1, mode='nearest') for k in (0, 1))
    z = (r > .45) & (r < .85); cl = float(np.median(rgb[z].mean(-1)) / blanc) if z.any() else .2; f = force * np.interp(cl, [.03, .10, .25], [.6, .9, 1.]); w = np.clip((1.03 - r) / .05, 0, 1) * np.clip((r - .33) / .08, 0, 1)
    k = 1 + (np.clip(m, .3, 2.6) - 1) * .85 * f * w; out = rgb * k[..., None]; g = out.mean(-1, keepdims=True); cla = np.clip(m - 1, 0, 1.2)[..., None] * w[..., None] * f; out = out + (g * 1.05 - out) * .28 * cla                      # fibres claires un peu moins colorees
    return np.clip(out * (1 + (ch * w * .5 * f)[..., None] * np.array([.14, -.05, -.16])), 0, 1), float(f)


if __name__ == '__main__':
    n = 700; y, x = np.mgrid[:n, :n]; u, v = (x - n / 2) / (n * .47), (n / 2 - y) / (n * .47); r = np.hypot(u, v); T = []
    for k, c in enumerate(([.13, .17, .17], [.09, .055, .03], [.025, .015, .012])):
        im = np.ones((n, n, 3)) * c; im[r < .36] = .004; q, f = appliquer(im, u, v, 5 + k, .41); q[r > 1] = 0; T.append(q); print(f)
    from PIL import Image; Image.fromarray((np.concatenate(T, 1) ** (1 / 2.2) * 255).astype(np.uint8)).save(sys.argv[1], quality=93)
