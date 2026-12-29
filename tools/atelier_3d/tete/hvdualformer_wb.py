"""Balance des blancs automatique HVDualformer+ (AAAI 2025, C=12, poids Rendered Cube+, epoch 281) sur des photos sRGB. venv-p3d, -X utf8.
usage : hvdualformer_wb.py <entree.json : [chemins photo]> <sortie.json>
Le reseau tourne sur une reduction de la photo (plus grand cote 512) ; on en tire une matrice 3x3 en RGB lineaire (moindres carres
entree -> sortie) a appliquer a la photo pleine resolution (photo_couleur.py). Sortie : {photo: {"M": 3x3 (lignes = canaux sortie), "residu"}}.
Code et poids : <racine>/HVDualformer (fichiers du depot ytpeng-aimlab/HVDualformer, branche master)."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC, moteur; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, json, numpy as np, torch, cv2
from PIL import Image, ImageOps
HV = (moteur('HVDualformer')); sys.path.insert(0, HV)
import warnings; warnings.filterwarnings('ignore')
from histoformer import Histoformer
from visformer import CAFormer
from utils import padding_for_unet

dev = torch.device('cuda')
hm = Histoformer(embed_dim=12, token_projection='linear', token_mlp='TwoDCFF').to(dev).eval()
cf = CAFormer(embed_dim=24, token_projection='linear').to(dev).eval()
hm.load_state_dict(torch.load(f'{HV}/checkpoints/cubed12/Histoformer_3_epoch_281.pth', map_location=dev, weights_only=True)['state_dict'])
cf.load_state_dict(torch.load(f'{HV}/checkpoints/cubed12/CAformer_3_epoch_281.pth', map_location=dev, weights_only=True)['state_dict'])
lin = lambda x: np.where(x <= .04045, x / 12.92, ((x + .055) / 1.055) ** 2.4)


def histo(bgr):
    return np.stack([np.histogram(bgr[..., c], bins=256, range=(0, 256))[0] / bgr[..., c].size for c in range(3)]).astype(np.float32)


res = {}
for p in json.load(open(sys.argv[1], encoding='utf-8')):
    rgb = np.asarray(ImageOps.exif_transpose(Image.open(p)).convert('RGB')); h, w = rgb.shape[:2]; k = 512 / max(h, w)
    small = cv2.resize(rgb, (max(16, round(w * k)), max(16, round(h * k))), interpolation=cv2.INTER_AREA) if k < 1 else rgb
    bgr = small[..., ::-1].copy()
    with torch.no_grad():
        hist = torch.from_numpy(histo(bgr))[None].to(dev)
        x = torch.from_numpy(bgr).permute(2, 0, 1)[None].float().div(255).to(dev)
        _, ch, hf = hm(hist); y = cf(padding_for_unet(x).float(), ch, hf)[:, :, :x.shape[2], :x.shape[3]].clamp(0, 1)
    out = y[0].permute(1, 2, 0).cpu().numpy()[..., ::-1]                       # RGB [0,1]
    a, b = lin(small.reshape(-1, 3) / 255.), lin(out.reshape(-1, 3).astype(np.float64))
    ok = (a.max(1) < .95) & (a.min(1) > .005)                                  # ni brule ni noir
    M, *_ = np.linalg.lstsq(a[ok], b[ok], rcond=None)                          # b ~ a @ M
    r = float(np.sqrt(np.mean((a[ok] @ M - b[ok]) ** 2)))
    res[p] = dict(M=M.T.tolist(), residu=round(r, 4), taille_reseau=list(small.shape[:2]))
    print(p, 'gains diag', np.round(np.diag(M), 3).tolist(), 'residu', round(r, 4), flush=True)
json.dump(res, open(sys.argv[2], 'w', encoding='utf-8'), indent=1)
