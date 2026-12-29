"""Depth Pro 2 (Apple) en local : profondeur en metres et focale estimee. venv-p3d, -X utf8.
usage : depthpro2.py <sortie dir> photo [photo ...]   -> <sortie>/<nom>.npz {depth (H,W) m, f_px estimee, f_px_exif, echelle}
La photo est reduite a 1536 px de grand cote ; f_px est donnee pour la photo d'origine."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC, moteur; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import os, sys, types, numpy as np
os.environ.setdefault('HF_HUB_OFFLINE', '1'); os.environ.setdefault('HF_HOME', (moteur('DepthPro2') + '/hf'))
import torchvision, timm                                             # importes avant les faux modules (ils testent av)
for _m in ('av', 'pillow_heif'):                                     # video et HEIC inutiles ici
    if _m not in sys.modules:
        _s = types.ModuleType(_m); _s.register_heif_opener = lambda *a, **k: None; sys.modules[_m] = _s
sys.path.insert(0, (moteur('DepthPro2') + '/code/src'))
import torch
from pathlib import Path
from PIL import Image, ImageOps
from safetensors.torch import load_file
from depth_pro_2 import DepthPro2
from depth_pro_2.model import to_normalized_tensor
from depth_pro_2.network.fov import FOVEstimator
P = Path((moteur('DepthPro2') + '/poids')); GRAND = 1536
def charger():
    m = DepthPro2.from_pretrained(str(P / 'DepthPro2-L'), precision=torch.bfloat16)
    m.fov = FOVEstimator(torch.bfloat16); m.fov.load_state_dict(load_file(str(P / 'DepthPro2-focal/model.safetensors')))
    return m.to('cuda').eval()
def exif_f(im):
    """focale EXIF en px de l'image (equivalent 35 mm), None si absente."""
    e = im.getexif().get_ifd(0x8769); f35 = e.get(0xA405)
    return None if not f35 else float(f35) / 43.27 * np.hypot(*im.size)
if __name__ == '__main__':
    out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True); m = charger()
    for ph in sys.argv[2:]:
        im0 = Image.open(ph); fe = exif_f(im0); im = ImageOps.exif_transpose(im0).convert('RGB'); W, H = im.size
        s = min(1., GRAND / max(W, H)); im = im.resize((round(W * s), round(H * s)), Image.LANCZOS)
        x = to_normalized_tensor(np.asarray(im), device=torch.device('cuda'))
        with torch.no_grad(): r = m.infer(x)
        f = float(r['focallength_px']) / s
        np.savez_compressed(out / f'{Path(ph).stem}.npz', depth=r['depth'].float().cpu().numpy(), f_px=f, f_px_exif=np.nan if fe is None else fe, echelle=s)
        print(f'{Path(ph).name}: focale estimee {f:.0f} px ({f / max(W, H):.2f} x grand cote)' + (f', EXIF {fe:.0f} px, rapport {f / fe:.2f}' if fe else ', pas d EXIF'), flush=True)
