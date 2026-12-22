"""Corps a partir d'une ou plusieurs photos : decoupe (Sapiens2) puis SAM-3D-Body. worker. usage : corps_photos.py <dossier sortie> <photo>... ; ecrit <n>.npz, <n>_seg.png, <n>_rgb.png, photos.json, morpho.npz"""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import os, sys, json, subprocess
os.environ.update(HF_HOME=(RAC + '/HuggingFace'), HF_HUB_CACHE=(RAC + '/HuggingFace/hub'), HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')
import numpy as np, torch
from pathlib import Path
from PIL import Image, ImageOps
from scipy import ndimage as ndi
from transformers import AutoImageProcessor, AutoModelForSemanticSegmentation
O = Path(sys.argv[1]); O.mkdir(parents=True, exist_ok=True); rev = '60cf0b3584d68dccca9adb3b59677b72a5611378'; P = {}
sp = AutoImageProcessor.from_pretrained('facebook/sapiens2-seg-1b', revision=rev); sm = AutoModelForSemanticSegmentation.from_pretrained('facebook/sapiens2-seg-1b', revision=rev).eval().to('cuda')
for i, f in enumerate(sys.argv[2:]):
    im = ImageOps.exif_transpose(Image.open(f)).convert('RGB'); im.thumbnail((2400, 2400), Image.LANCZOS); n = f'p{i}'
    with torch.inference_mode(): S = sp.post_process_semantic_segmentation(sm(**sp(im, return_tensors='pt').to('cuda')), target_sizes=[(im.height, im.width)])[0]
    S = (S.cpu().numpy() if hasattr(S, 'cpu') else np.asarray(S)).astype(np.uint8); lb, k = ndi.label(S > 0)
    if not k: print('personne absente :', Path(f).name); continue
    note = ndi.sum(S > 0, lb, range(1, k + 1)) * (ndi.sum(S == 3, lb, range(1, k + 1)) > 50); m = lb == 1 + np.argmax(note); S[~m] = 0; ys, xs = np.nonzero(m)      # la plus grande personne avec un visage
    im.save(O / f'{n}_rgb.png'); Image.fromarray(S).save(O / f'{n}_seg.png'); P[n] = dict(photo=Path(f).as_posix(), rgb=(O / f'{n}_rgb.png').as_posix(), bbox=[int(xs.min()), int(ys.min()), int(xs.max() + 1), int(ys.max() + 1)], classes={int(c): int(q) for c, q in zip(*np.unique(S, return_counts=True))})
del sm; torch.cuda.empty_cache(); (O / 'photos.json').write_text(json.dumps(P, indent=1, ensure_ascii=False), encoding='utf-8'); j = O / 'job.json'; j.write_text(json.dumps(dict(sortie=O.as_posix(), photos=P)), encoding='utf-8')
r = subprocess.run([(RAC + '/SAM3D-Body/venv/Scripts/python.exe'), '-I', '-X', 'utf8', str(Path(__file__).parent / 'corps_worker.py'), str(j)], env=dict(os.environ, TORCH_HOME=(RAC + '\\SAM3D-Body\\torch_home')), capture_output=True, text=True, encoding='utf-8')
print(r.stdout[-1500:]); sys.exit(0 if r.returncode == 0 else 'corps impossible : ' + r.stderr[-1500:])
