"""Prepare les photos d'iris de reference (disques sur fond noir) : chaque iris est deroule en carte polaire. worker.
usage : iris_refs.py <sortie.npz> <controle.jpg> <image> [...]   -> cartes (n, NR, NA, 3) lineaires, du bord de la pupille (ligne 0) au bord de l'iris"""
import sys, numpy as np, cv2
from PIL import Image
from scipy import ndimage as ndi
NA, NR = 3072, 640
C, vus = [], []
for f in sys.argv[3:]:
    im = (np.asarray(Image.open(f).convert('RGB'), np.float32) / 255) ** 2.2; Y = im.max(-1); lb, n = ndi.label(ndi.binary_opening(ndi.gaussian_filter(Y, 1.5) > .012, iterations=3))
    T = ndi.sum(np.ones_like(lb), lb, range(1, n + 1))
    # deux iris peuvent se toucher : cercles cherches un par un, par la distance au fond (pupilles bouchees)
    plein = ndi.binary_fill_holes(np.isin(lb, 1 + np.where(T > .15 * T.max())[0])); d = ndi.distance_transform_edt(plein); r0 = d.max()
    while True:
        y, x = np.unravel_index(d.argmax(), d.shape); r = d[y, x]
        if r < .8 * r0: break
        yy, xx = np.mgrid[:d.shape[0], :d.shape[1]]; d[np.hypot(yy - y, xx - x) < 1.3 * r] = 0; a = np.linspace(0, 2 * np.pi, NA, endpoint=False)
        for _ in range(3):                                                # bord exact : dernier rayon clair dans chaque direction
            q = np.linspace(.85, 1.12, 160); L = ndi.map_coordinates(Y, [y + r * q[:, None] * np.sin(a), x + r * q[:, None] * np.cos(a)], order=1); L = ndi.gaussian_filter(L, (2, 12)); e = q[np.argmax(L < .3 * np.median(L[:40], 0), axis=0)] * r; bon = np.abs(e - np.median(e)) < .05 * r
            A = np.c_[2 * e * np.cos(a), 2 * e * np.sin(a), np.ones(NA)][bon]; s = np.linalg.lstsq(A, (e ** 2)[bon], rcond=None)[0]; x, y, r = x + s[0], y + s[1], np.sqrt(s[2] + s[0] ** 2 + s[1] ** 2)
        q = np.linspace(.1, .5, 300); L = ndi.gaussian_filter(ndi.map_coordinates(Y, [y + r * q[:, None] * np.sin(a), x + r * q[:, None] * np.cos(a)], order=1), (2, 10)); ref = np.median(L[230:]); rp = q[np.argmax(L > .3 * ref, axis=0)]; rp = np.clip(ndi.median_filter(rp, 301, mode='wrap'), .15, .42); rp = ndi.gaussian_filter1d(rp, 40, mode='wrap') + .012
        t = np.linspace(0, 1, NR)[:, None]; rr = (rp + (.975 - rp) * t) * r; P = np.stack([ndi.map_coordinates(im[..., c], [y - rr * np.sin(a), x + rr * np.cos(a)], order=1) for c in range(3)], -1); C.append(P); m = P.reshape(-1, 3).mean(0); print(f'{f[-22:]} centre {x:.0f},{y:.0f} rayon {r:.0f} pupille {np.median(rp):.2f} teinte', (m / m.mean()).round(2), 'clarte', m.mean().round(3))
np.savez_compressed(sys.argv[1], cartes=np.stack(C).astype(np.float16)); Image.fromarray((np.concatenate([cv2.resize(c, (1200, 130), interpolation=cv2.INTER_AREA) for c in C]).clip(0, 1) ** (1 / 2.2) * 255).astype(np.uint8)).save(sys.argv[2])
