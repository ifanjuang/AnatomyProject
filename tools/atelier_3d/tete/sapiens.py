"""Sapiens2 pointmap + matting + seg (recadrage visage pour le bake, recadrage large pour les cheveux), modeles charges une fois. usage (worker) : sapiens.py <job.json>"""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import os, sys, json
os.environ.update(HF_HOME=(RAC + '/HuggingFace'), HF_HUB_CACHE=(RAC + '/HuggingFace/hub'), HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')
import numpy as np, torch
from PIL import Image, ImageOps
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sapiens2_modeles import charge, points, normales, zones, liberer
def box(cx, cy, half, W, H): return int(max(cx - half, 0)), int(max(cy - half, 0)), int(min(cx + half, W)), int(min(cy + half, H))
J = json.load(open(sys.argv[1], encoding='utf-8'))
def cadre(name, j):
    d = j['dossier']; img = ImageOps.exif_transpose(Image.open(j['photo'])).convert("RGB"); W, H = img.size
    b = np.load(os.path.join(d, 'dump.npz'))['bbox0']; L = np.array(json.load(open(os.path.join(d, 'mp.json')))[name]["L"])
    if max(b[2] - b[0], b[3] - b[1]) < .3 * np.ptp(L, 0).max(): b = np.r_[L.min(0), L.max(0)]            # tres gros plan : le detecteur rend parfois un visage de taille nulle
    cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2; side = max(b[2] - b[0], b[3] - b[1])
    x0, y0, x1, y1 = box(cx, cy, side * 1.1, W, H); crop = img.crop((x0, y0, x1, y1)); ch, cw = crop.height, crop.width
    return d, img, W, H, x0, y0, crop, ch, cw
PT, NM = {}, {}                                                     # les deux 5B d'abord, l'une apres l'autre : chacune prend la moitie de la carte
for quoi, calcule, ou in (('pointmap', points, PT), ('normales', normales, NM)):
    m = charge(quoi)
    for name, j in J.items(): ou[name] = calcule(m, cadre(name, j)[6])
    del m; liberer()
AL = {}                                                             # detourage puis zones, jamais ensemble : Windows reserve la taille entiere du fichier de poids (20 Go) a son ouverture
mp_, mm, _ = charge('detourage')
for name, j in J.items():
    _, _, _, _, _, _, crop, ch, cw = cadre(name, j)
    with torch.inference_mode(): AL[name] = mp_.post_process_image_matting(mm(**mp_(crop, return_tensors="pt").to("cuda")), target_sizes=[(ch, cw)])[0]["alpha"]
    if torch.is_tensor(AL[name]): AL[name] = AL[name].cpu()
del mp_, mm; liberer(); sm = charge('seg')
for name, j in J.items():
    d, img, W, H, x0, y0, crop, ch, cw = cadre(name, j); P = PT.pop(name); A = AL.pop(name)
    with torch.inference_mode():
        SG = zones(sm, crop)
        L = np.array(json.load(open(os.path.join(d, 'mp.json')))[name]["L"]); a0, a1 = L.min(0), L.max(0)
        bb = box(*((a0 + a1) / 2), (a1 - a0).max() * 0.9, W, H); sg2 = zones(sm, img.crop(bb))
    A = A.detach().float().cpu().numpy()[0] if hasattr(A, "detach") else np.asarray(A, np.float32)[0]
    np.savez_compressed(os.path.join(d, 'sapiens_raw_0.npz'), points=P.astype(np.float32), normales=NM.pop(name).astype(np.float16), alpha=A.astype(np.float32), seg=SG, rgb=np.asarray(crop), crop_xy=np.array([x0, y0]))
    np.savez_compressed(os.path.join(d, f'seg_{name}.npz'), seg=sg2, crop_xy=np.array(bb[:2]))
    print('OK', name, flush=True)
