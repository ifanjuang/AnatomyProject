"""Sapiens2 sur un recadrage large de la photo maitresse (tete + cheveux). usage (worker) : cheveux_extrait.py <photo> <cam.npz> <sortie.npz> [apercu.jpg]"""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import os, sys
os.environ.update(HF_HOME=(RAC + '/HuggingFace'), HF_HUB_CACHE=(RAC + '/HuggingFace/hub'), HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')
import numpy as np, torch
from PIL import Image, ImageOps
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sapiens2_modeles import charge, points, zones, liberer
photo, camf, out = sys.argv[1:4]
img = ImageOps.exif_transpose(Image.open(photo)).convert("RGB"); W, H = img.size
u = np.load(camf)['uv']; lo, hi = u.min(0), u.max(0); c = (lo + hi) / 2; s = (hi - lo).max()
x0, y0, x1, y1 = int(max(c[0] - 1.35 * s, 0)), int(max(c[1] - 1.25 * s, 0)), int(min(c[0] + 1.35 * s, W)), int(min(c[1] + 1.55 * s, H))
crop = img.crop((x0, y0, x1, y1)); k = min(1., 1400 / max(crop.size)); crop = crop.resize((int(crop.width * k), int(crop.height * k)), Image.LANCZOS); ch, cw = crop.height, crop.width
m = charge('pointmap'); P = points(m, crop); del m; liberer()
mp_, mm, _ = charge('detourage')
with torch.inference_mode():
    A = mp_.post_process_image_matting(mm(**mp_(crop, return_tensors="pt").to("cuda")), target_sizes=[(ch, cw)])[0]["alpha"].cpu()
del mp_, mm; liberer(); sm = charge('seg')              # jamais ensemble : voir sapiens.py
S = zones(sm, crop)
A = A.detach().float().cpu().numpy()[0] if hasattr(A, "detach") else np.asarray(A, np.float32)[0]
rgb = np.asarray(crop)
np.savez_compressed(out, z=P[..., 2].astype(np.float32), alpha=A.astype(np.float16), seg=S, rgb=rgb, xy=np.array([x0, y0]), k=k)
if len(sys.argv) > 4:
    v = rgb.copy(); m = S == 4; v[m] = (.45 * v[m] + .55 * np.array([255, 40, 200])).astype(np.uint8)
    im = Image.fromarray(v); im.thumbnail((520, 560)); im.save(sys.argv[4])
print('OK', crop.size, 'cheveux', float((S == 4).mean()))
