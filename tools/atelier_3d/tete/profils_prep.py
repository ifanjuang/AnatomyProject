"""Profils juges : recadrage du visage et segmentation Sapiens2 (sans MediaPipe, qui echoue de profil). worker.
usage : profils_prep.py <job.json> <dossier sortie>
job = {cle: {"personne": nom, "photo": chemin} ou {"personne", "video": chemin, "image": n, "rotation": 90}}
-> <sortie>/<cle>/profil.npz {rgb (recadrage), seg, xy (coin du recadrage dans l'image), personne}"""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import os, sys, json
os.environ.update(HF_HOME=(RAC + '/HuggingFace'), HF_HUB_CACHE=(RAC + '/HuggingFace/hub'), HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')
import numpy as np, torch, cv2
from pathlib import Path
from PIL import Image, ImageOps
from scipy import ndimage as ndi
from transformers import AutoImageProcessor, AutoModelForSemanticSegmentation
REV = "60cf0b3584d68dccca9adb3b59677b72a5611378"
sp = AutoImageProcessor.from_pretrained("facebook/sapiens2-seg-1b", revision=REV)
sm = AutoModelForSemanticSegmentation.from_pretrained("facebook/sapiens2-seg-1b", revision=REV).eval().to("cuda")
def seg(im):
    with torch.inference_mode():
        s = sp.post_process_semantic_segmentation(sm(**sp(im, return_tensors="pt").to("cuda")), target_sizes=[(im.height, im.width)])[0]
    return (s.cpu().numpy() if hasattr(s, "cpu") else np.asarray(s)).astype(np.uint8)
def image(j):
    if 'photo' in j: return ImageOps.exif_transpose(Image.open(j['photo'])).convert('RGB')
    cap = cv2.VideoCapture(j['video']); cap.set(1, j['image']); ok, f = cap.read()
    if j.get('rotation', 90) == 90: f = cv2.rotate(f, cv2.ROTATE_90_CLOCKWISE)
    return Image.fromarray(f[:, :, ::-1])
job = json.load(open(sys.argv[1], encoding='utf-8')); O = Path(sys.argv[2])
for k, j in job.items():
    o = O / k / 'profil.npz'
    if o.exists(): continue
    im = image(j); W, H = im.size; s0 = min(1., 1024 / max(W, H)); g = seg(im.resize((round(W * s0), round(H * s0))))
    f = np.isin(g, (3, 24, 25)); lab, n = ndi.label(f)
    if not n: print(k, 'pas de visage'); continue
    if 'boite' in j: x0, y0, x1, y1 = [v * s0 for v in j['boite']]; ys, xs = np.nonzero(f); ok = (xs > x0) & (xs < x1) & (ys > y0) & (ys < y1); f = np.isin(lab, np.unique(lab[ys[ok], xs[ok]])[1:] if ok.any() else [])
    else: f = lab == (1 + np.argmax(ndi.sum(f, lab, range(1, n + 1))))
    ys, xs = np.nonzero(f); c = np.array([xs.mean(), ys.mean()]) / s0; h = 1.1 * max(np.ptp(xs), np.ptp(ys)) / s0
    bb = [int(max(c[0] - h, 0)), int(max(c[1] - h, 0)), int(min(c[0] + h, W)), int(min(c[1] + h, H))]; cr = im.crop(bb)
    o.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(o, rgb=np.asarray(cr), seg=seg(cr), xy=np.array(bb[:2]), personne=j['personne'])
    print('OK', k, cr.size, flush=True)
