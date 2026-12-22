"""Profondeur Depth Pro 2 des photos juges. venv-p3d, -X utf8.
usage : dp2_juges.py <job.json> [<job.json> ...]   job = {cle: {photo, dossier}} ; ecrit <dossier>/dp2.npz {depth (h,w) m, echelle, f_px}
Seules les photos dont le dossier a un mp.json sont traitees ; la taille doit etre celle des reperes MediaPipe."""
import sys, json, numpy as np
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from depthpro2 import charger, GRAND, to_normalized_tensor, torch
from PIL import Image, ImageOps
m = charger()
for jf in sys.argv[1:]:
    for k, v in json.load(open(jf, encoding='utf-8')).items():
        d = Path(v['dossier']); o = d / 'dp2.npz'
        if not (d / 'mp.json').exists() or o.exists(): continue
        H, W = json.load(open(d / 'mp.json'))[k]['hw']; im = ImageOps.exif_transpose(Image.open(v['photo'])).convert('RGB')
        if im.size != (W, H): print(k, 'taille', im.size, '!= reperes', (W, H), '-> ignoree'); continue
        s = min(1., GRAND / max(W, H)); im = im.resize((round(W * s), round(H * s)), Image.LANCZOS)
        with torch.no_grad(): r = m.infer(to_normalized_tensor(np.asarray(im), device=torch.device('cuda')))
        np.savez_compressed(o, depth=r['depth'].float().cpu().numpy().astype(np.float32), echelle=s, f_px=float(r['focallength_px']) / s)
        print(k, 'ok', flush=True)
