"""Profondeur Face Anything de la photo principale, avec au plus une 2e photo en appui (venv FaceAnything, -X utf8).
usage : faceanything.py <sortie.npz> <photo>|<cam.npz> [<photo 2>|<cam.npz 2>]
        faceanything.py <travaux.json>   liste [[sortie.npz, photo|cam.npz, (photo 2|cam.npz 2)], ...] : le modele n'est charge qu'une fois"""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC, moteur; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import os, sys, json, shutil, tempfile
os.environ['HF_HUB_OFFLINE'] = '1'
sys.path.insert(0, (moteur('FaceAnything') + '/src/src'))
import torch, numpy as np, cv2
from PIL import Image, ImageOps
from depth_anything_3.api import DepthAnything3
from depth_anything_3.model import dpt

def charger():
    model = DepthAnything3(model_name='da3-giant')
    model.model.deformation_head = dpt.DPT(3072, output_dim=4, head_name='deformation', use_sky_head=False, activation='linear')
    c = torch.load((moteur('FaceAnything') + '/weights/checkpoint.pt'), map_location='cpu', weights_only=True, mmap=True)
    miss, unexp = model.load_state_dict(c['model'] if 'model' in c else c, strict=False); del c
    if any('deformation_head' in k for k in miss): sys.exit('poids Face Anything incomplets')
    return model.cuda().eval()

def profondeur(model, sortie, vues):
    tmp = tempfile.mkdtemp(dir=(RAC + '/tmp')); files = []; first = None
    try:
        for j, a in enumerate(vues[:2]):
            photo, cam = a.split('|')
            ph = np.array(ImageOps.exif_transpose(Image.open(photo)).convert('RGB')); uv = np.load(cam)['uv'][:, :2]
            lo, hi = uv.min(0), uv.max(0); side = (hi - lo).max() * 1.45; o = (lo + hi) / 2 - side / 2; s = 504 / side
            im = cv2.warpAffine(ph, np.float32([[s, 0, -o[0] * s], [0, s, -o[1] * s]]), (504, 504), flags=cv2.INTER_AREA)
            fp = os.path.join(tmp, f'{j}.png'); Image.fromarray(im).save(fp); files.append(fp); first = first or (o, s)
        with torch.no_grad(): q = model.inference(files, export_dir=None, use_ray_pose=True, process_res=504)
        D = np.asarray(q.depth, np.float32)[0]
        if D.shape != (504, 504): sys.exit(f'taille inattendue : {D.shape}')
        np.savez_compressed(sortie, depth=D, K=np.asarray(q.intrinsics, np.float32)[0], origine=first[0], echelle=first[1])
        print('face anything :', len(files), 'photo(s) ->', os.path.basename(str(sortie)), flush=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

if __name__ == '__main__':
    travaux = json.load(open(sys.argv[1], encoding='utf-8')) if sys.argv[1].endswith('.json') else [sys.argv[1:4]]
    model = charger()
    for t in travaux: profondeur(model, t[0], t[1:])
