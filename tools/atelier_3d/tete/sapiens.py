"""Sapiens2 pointmap + matting + seg (recadrage visage pour le bake, recadrage large pour les cheveux), modeles charges une fois. usage (worker) : sapiens.py <job.json>"""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import os, sys, json
os.environ.update(HF_HOME=(RAC + '/HuggingFace'), HF_HUB_CACHE=(RAC + '/HuggingFace/hub'), HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')
import numpy as np, torch
from PIL import Image, ImageOps
from transformers import AutoImageProcessor, AutoModelForPointmapEstimation, AutoModelForImageMatting, AutoModelForSemanticSegmentation
def load(mid, rev, cls): return AutoImageProcessor.from_pretrained(mid, revision=rev), cls.from_pretrained(mid, revision=rev).eval().to("cuda")
pp, pm = load("facebook/sapiens2-pointmap-1b", "54215eb82a4d9cbeabdc5c2c2e1b09086212e6f1", AutoModelForPointmapEstimation)
mp_, mm = load("facebook/sapiens2-matting-1b", "88b79074a58a0e2bb5befc00a237488c43cd94da", AutoModelForImageMatting)
sp, sm = load("facebook/sapiens2-seg-1b", "60cf0b3584d68dccca9adb3b59677b72a5611378", AutoModelForSemanticSegmentation)
def seg(crop):
    s = sp.post_process_semantic_segmentation(sm(**sp(crop, return_tensors="pt").to("cuda")), target_sizes=[(crop.height, crop.width)])[0]
    return (s.cpu().numpy() if hasattr(s, "cpu") else np.asarray(s)).astype(np.uint8)
def box(cx, cy, half, W, H): return int(max(cx - half, 0)), int(max(cy - half, 0)), int(min(cx + half, W)), int(min(cy + half, H))
for name, j in json.load(open(sys.argv[1], encoding='utf-8')).items():
    d = j['dossier']; img = ImageOps.exif_transpose(Image.open(j['photo'])).convert("RGB"); W, H = img.size
    b = np.load(os.path.join(d, 'dump.npz'))['bbox0']; L = np.array(json.load(open(os.path.join(d, 'mp.json')))[name]["L"])
    if max(b[2] - b[0], b[3] - b[1]) < .3 * np.ptp(L, 0).max(): b = np.r_[L.min(0), L.max(0)]            # tres gros plan : le detecteur rend parfois un visage de taille nulle
    cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2; side = max(b[2] - b[0], b[3] - b[1])
    x0, y0, x1, y1 = box(cx, cy, side * 1.1, W, H); crop = img.crop((x0, y0, x1, y1)); ch, cw = crop.height, crop.width
    with torch.inference_mode():
        P = pp.post_process_pointmap_estimation(pm(**pp(crop, return_tensors="pt").to("cuda")), source_sizes=[(ch, cw)], target_sizes=[(ch, cw)])[0]["pointmap"]
        A = mp_.post_process_image_matting(mm(**mp_(crop, return_tensors="pt").to("cuda")), target_sizes=[(ch, cw)])[0]["alpha"]
        SG = seg(crop)
        L = np.array(json.load(open(os.path.join(d, 'mp.json')))[name]["L"]); a0, a1 = L.min(0), L.max(0)
        bb = box(*((a0 + a1) / 2), (a1 - a0).max() * 0.9, W, H); sg2 = seg(img.crop(bb))
    P = np.moveaxis(P.float().cpu().numpy() if hasattr(P, "cpu") else np.asarray(P, np.float32), 0, -1)
    A = A.detach().float().cpu().numpy()[0] if hasattr(A, "detach") else np.asarray(A, np.float32)[0]
    np.savez_compressed(os.path.join(d, 'sapiens_raw_0.npz'), points=P.astype(np.float32), alpha=A.astype(np.float32), seg=SG, rgb=np.asarray(crop), crop_xy=np.array([x0, y0]))
    np.savez_compressed(os.path.join(d, f'seg_{name}.npz'), seg=sg2, crop_xy=np.array(bb[:2]))
    print('OK', name, flush=True)
