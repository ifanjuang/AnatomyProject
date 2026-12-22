"""Apercu rapide de splats (PLY 3DGS) sur la tete FLAME, de face et de profil. usage : apercu_splats.py <cam_tete.npz> <sortie.jpg> <a.ply> [b.ply ...]
Une ligne par PLY : splats en couleur (opacite > 0.3), sommets FLAME en magenta. Repere camera OpenCV."""
import sys, numpy as np, cv2
from plyfile import PlyData
X = np.load(sys.argv[1])['Xc']; ctr = np.median(X, 0); S = 560; rows = []
for f in sys.argv[3:]:
    v = PlyData.read(f)['vertex']; P = np.stack([v['x'], v['y'], v['z']], 1)
    c = np.clip(np.stack([v['f_dc_0'], v['f_dc_1'], v['f_dc_2']], 1) * .28209 + .5, 0, 1); o = 1 / (1 + np.exp(-v['opacity']))
    P, c = P[o > .3], c[o > .3]; row = []
    for nom, ax, prof in (('face', (0, 1), 2), ('profil', (2, 1), 0)):
        im = np.full((S, S, 3), 255, np.uint8)
        pr = lambda Q: np.int32((Q - ctr)[:, ax] / .32 * S + S / 2)
        q = pr(P); o_ = np.argsort(-P[:, prof]) if prof == 2 else np.argsort(-P[:, 0])
        q, cc = q[o_], (c[o_][:, ::-1] * 255).astype(np.uint8); m = (q[:, 0] >= 0) & (q[:, 0] < S) & (q[:, 1] >= 0) & (q[:, 1] < S)
        im[q[m, 1], q[m, 0]] = cc[m]
        for x, y in pr(X)[::2]:
            if 0 <= x < S and 0 <= y < S: cv2.circle(im, (int(x), int(y)), 1, (255, 0, 255), -1)
        cv2.putText(im, f"{nom} - {f.replace(chr(92), '/').split('/')[-1]}", (8, 20), 0, .5, (0, 0, 0), 1); row.append(im)
    rows.append(np.hstack(row))
cv2.imwrite(sys.argv[2], np.vstack(rows))
