"""Lance un script de Pixel3DMM sous Windows. usage : lance_p3d.py <script dans scripts/> args..."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__)) + '/../tete'); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import os, sys, inspect, runpy
B = (RAC + '/Face3D')
os.environ.update(PIXEL3DMM_CODE_BASE=B + '/pixel3dmm', PIXEL3DMM_PREPROCESSED_DATA=B + '/p3d_work/preprocessed', PIXEL3DMM_TRACKING_OUTPUT=B + '/p3d_work/tracking',
                  TEMP=(RAC + '\\tmp'), TMP=(RAC + '\\tmp'), TORCH_HOME=B + '/torch_home', HF_HOME=B + '/hf_home', HF_HUB_OFFLINE='1',
                  TORCHDYNAMO_DISABLE='1', TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD='1', WANDB_MODE='disabled', TORCH_CUDA_ARCH_LIST='8.9', HTTP_PROXY='http://127.0.0.1:9', HTTPS_PROXY='http://127.0.0.1:9')
import numpy as np
for k, v in dict(bool=bool, int=int, float=float, complex=complex, object=object, str=str, unicode=str).items():
    if k not in np.__dict__: setattr(np, k, v)
inspect.getargspec = inspect.getfullargspec
import scipy.integrate
if not hasattr(scipy.integrate, 'simps'): scipy.integrate.simps = scipy.integrate.simpson
P = B + '/pixel3dmm'
import types, timm
_cm = timm.create_model
timm.create_model = lambda name, **k: _cm(name, **{**k, 'pretrained': False})   # les poids du backbone sont dans les .ckpt
def _nms(dets, thresh, *a, **k):
    import torch, torchvision
    d = torch.from_numpy(np.ascontiguousarray(dets)).float(); return torchvision.ops.nms(d[:, :4], d[:, 4], float(thresh)).tolist()
for _n in ('cpu_nms', 'gpu_nms'):
    _m = types.ModuleType('utils.nms.' + _n); _m.cpu_nms = _m.gpu_nms = _m.cpu_soft_nms = _nms; sys.modules[_m.__name__] = _m
sys.path[:0] = [P + '/scripts', P + '/src', P + '/src/pixel3dmm/preprocessing/facer', P + '/src/pixel3dmm/preprocessing/PIPNet/FaceBoxesV2']
os.chdir(P + '/scripts'); s = sys.argv[1]; sys.argv = sys.argv[1:]
if __name__ == '__main__': runpy.run_path(s, run_name='__main__')
