"""Corps par SAM-3D-Body sur la photo maitresse, avec la camera de la tete. usage (worker) : corps_extrait.py <photo> <cam.npz> <sortie.npz>"""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); import chemins as _ch; RAC = _ch.RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import os, sys, json, subprocess, tempfile
os.environ.update(HF_HOME=(RAC + '/HuggingFace'), HF_HUB_CACHE=(RAC + '/HuggingFace/hub'), HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')
import numpy as np, torch
from PIL import Image, ImageOps
from scipy import ndimage as ndi
from transformers import AutoImageProcessor, AutoModelForSemanticSegmentation
photo, camf, out = sys.argv[1:4]
img = ImageOps.exif_transpose(Image.open(photo)).convert('RGB'); W, H = img.size
k = min(1., 1400 / max(W, H)); small = img.resize((int(W * k), int(H * k)), Image.LANCZOS)
rev = "60cf0b3584d68dccca9adb3b59677b72a5611378"
sp = AutoImageProcessor.from_pretrained("facebook/sapiens2-seg-1b", revision=rev); sm = AutoModelForSemanticSegmentation.from_pretrained("facebook/sapiens2-seg-1b", revision=rev).eval().to('cuda')
with torch.inference_mode(): S = sp.post_process_semantic_segmentation(sm(**sp(small, return_tensors='pt').to('cuda')), target_sizes=[(small.height, small.width)])[0]
S = (S.cpu().numpy() if hasattr(S, 'cpu') else np.asarray(S)).astype(np.uint8)
del sm; torch.cuda.empty_cache()
C = np.load(camf); u = C['uv'].mean(0) * k
lab, n = ndi.label(S > 0); i = lab[min(int(u[1]), S.shape[0] - 1), min(int(u[0]), S.shape[1] - 1)]
if not i: sys.exit('personne non trouvee sur la photo')
m = lab == i; ys, xs = np.nonzero(m)
box = [float(xs.min() / k), float(ys.min() / k), float((xs.max() + 1) / k), float((ys.max() + 1) / k)]
tmp = tempfile.mkdtemp(dir=(RAC + '/tmp'))
job = dict(src_dir=(RAC + '/SAM3D-Body/src'), checkpoint=(RAC + '/SAM3D-Body/checkpoints/sam-3d-body-dinov3/model.ckpt'), mhr=(RAC + '/SAM3D-Body/checkpoints/sam-3d-body-dinov3/assets/mhr_model.pt'),
           image=photo, out_dir=tmp, runs=[dict(name='corps', bbox=box, focal_px=float(C['K'][0, 0]))])
jp = os.path.join(tmp, 'job.json'); json.dump(job, open(jp, 'w'))
r = subprocess.run([(RAC + '/SAM3D-Body/venv/Scripts/python.exe'), '-I', (_ch.SHARP2 + '/workers/sam3d_worker.py'), jp], env=dict(os.environ, TORCH_HOME=(RAC + '\\SAM3D-Body\\torch_home')), capture_output=True, text=True)
p = os.path.join(tmp, 'corps.npz')
if r.returncode or not os.path.exists(p): print(r.stdout[-800:], r.stderr[-1500:]); sys.exit('SAM-3D-Body a echoue')
B = np.load(p)
np.savez_compressed(out, V=B['pred_vertices'] + B['pred_cam_t'], focal=B['focal_length'], kp3d=B['pred_keypoints_3d'] + B['pred_cam_t'], kp2d=B['pred_keypoints_2d'], shape=B['shape_params'], scale=B['scale_params'], box=np.array(box), seg=S, rgb=np.asarray(small), k=k, hw=np.array([H, W]))
print('OK corps', [int(x) for x in box], 'focale', float(B['focal_length']))
