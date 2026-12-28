"""Planche du GNM texture : photo principale + face, trois-quarts, profil (texture cuite, lumiere douce).
usage : gnm_rendu.py <dossier gnm (gnm.npz + textures)> <sortie.jpg> [taille 640]"""
import sys
from pathlib import Path
import numpy as np, cv2
from PIL import Image, ImageOps
sys.path.insert(0, str(Path(__file__).parent)); from chemins import donnee
D = Path(sys.argv[1]); OUT = sys.argv[2]; S = int(sys.argv[3]) if len(sys.argv) > 3 else 640
src = (Path(__file__).with_name('gnm_texture.py')).read_text(encoding='utf-8')
exec(src[src.index('def raster'):src.index('# 1. UV GNM')])                       # meme rasteriseur
G = np.load(D / 'gnm.npz'); F = G['triangles'].astype(np.int64); V = G['vertices'][0].astype(np.float64)
UD = np.load(donnee('gnm_udim.npz')); TU = UD['tuiles']; UVd = UD['uv_udim'].astype(np.float64)
UVl = UVd - np.stack([(TU - 1001) % 10, (TU - 1001) // 10], -1)[:, None, :]
tex = {1001: D / 'gnm_texture.png', **{t: D / f'gnm_texture_oeil_{t}.png' for t in (1002, 1003, 1004, 1005)}}
tex = {t: cv2.cvtColor(cv2.imread(str(p)), cv2.COLOR_BGR2RGB).astype(np.float32) / 255 for t, p in tex.items() if p.exists()}
c = V[TU[np.arange(len(F))] == 1001].mean(0) if False else V[F[TU == 1001]].reshape(-1, 3).mean(0)


def vue(ang):
    a = np.radians(ang); R = np.array([[np.cos(a), 0, -np.sin(a)], [0, 1, 0], [np.sin(a), 0, np.cos(a)]])
    P = (V - c) @ R.T; P[:, 2] += .9                                                # camera a 90 cm, axe optique z (repere camera OpenCV)
    f = S * .9 / .32 * .9; K = np.array([[f, 0, S / 2], [0, f, S / 2], [0, 0, 1.]])
    T3 = P[F]; p = T3 @ K.T; P2 = p[..., :2] / p[..., 2:]
    zb, tid, bc = raster(P2, T3[..., 2], (S, S))
    img = np.full((S, S, 3), .09, np.float32); m = tid >= 0; t = tid[m]; b = bc[m]
    uv = (UVl[t] * b[..., None]).sum(1); col = np.zeros((len(t), 3), np.float32) + [.55, .25, .25]
    for tu, T in tex.items():
        s_ = TU[t] == tu; N = T.shape[0]
        col[s_] = T[np.clip(((1 - uv[s_, 1]) * N).astype(int), 0, N - 1), np.clip((uv[s_, 0] * N).astype(int), 0, N - 1)]
    n = np.cross(T3[:, 1] - T3[:, 0], T3[:, 2] - T3[:, 0]); n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
    l = np.abs(n[t] @ np.array([-.3, -.4, -.87]) / np.linalg.norm([-.3, -.4, -.87]))
    img[m] = col * (.55 + .45 * l[:, None]); return (np.clip(img, 0, 1) * 255).astype(np.uint8)


ph = np.array(ImageOps.exif_transpose(Image.open(str(G['photos'][0]))).convert('RGB'))
K0 = G['K'][0]; q = V @ K0.T; uv0 = q[:, :2] / q[:, 2:]; x0, y0 = uv0.min(0); x1, y1 = uv0.max(0); cx, cy = (x0 + x1) / 2, (y0 + y1) / 2; r = max(x1 - x0, y1 - y0) * .6
x0, y0 = int(max(0, cx - r)), int(max(0, cy - r)); crop = ph[y0:int(cy + r), x0:int(cx + r)]
crop = cv2.resize(crop, (S, S)) if crop.size else np.zeros((S, S, 3), np.uint8)
pl = np.concatenate([crop, vue(0), vue(35), vue(80)], 1)
for i, t_ in enumerate(['photo ' + Path(str(G['photos'][0])).name, 'GNM face', 'trois-quarts', 'profil']):
    cv2.putText(pl, t_, (i * S + 8, 24), cv2.FONT_HERSHEY_SIMPLEX, .6, (0, 0, 0), 3, cv2.LINE_AA); cv2.putText(pl, t_, (i * S + 8, 24), cv2.FONT_HERSHEY_SIMPLEX, .6, (255, 255, 255), 1, cv2.LINE_AA)
cv2.imwrite(OUT, cv2.cvtColor(pl, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 92]); print('OK', OUT)
