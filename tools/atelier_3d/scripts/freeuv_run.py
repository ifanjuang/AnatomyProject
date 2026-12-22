"""FreeUV en local, hors ligne, sur nos atlas FLAME : complete le recadrage visage, ne garde le resultat que la ou aucune photo ne voit.
usage : freeuv_run.py gen <apres|avant> <personne>...      -> <personne>/freeuv_<mode>_{entree,brut}.png   (avant = entree photo.png, apres = entree albedo_details.png)
        freeuv_run.py compose <apres|avant> <personne>...  -> <personne>/albedo_freeuv_<mode>.png   (avant : lit freeuv_avant_delit.png, sortie Intrinsic du brut)"""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__)) + '/../tete'); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, os
step, mode, persons = sys.argv[1], sys.argv[2], sys.argv[3:]
os.environ['HF_HUB_OFFLINE'] = '1'; os.environ['HF_HOME'] = (RAC + '/HuggingFace')
R = (RAC + '/Face3D/FreeUV'); sys.path.insert(0, R)
import torch, numpy as np, cv2
from PIL import Image
from scipy import ndimage as ndi
from diffusers import UNet2DConditionModel, DDIMScheduler, ControlNetModel
from pipeline_sd15 import StableDiffusionControlNetPipeline
from detail_encoder.encoder_freeuv import detail_encoder
if step == 'gen':
    M = R + '/models/sd15'; C = (RAC + '/Face3D/freeuv_weights')
    def find(name):
        for d, _, fs in os.walk(C):
            if name in fs: return os.path.join(d, name)
        raise FileNotFoundError(name)
    load = lambda n: torch.load(find(n), map_location='cpu', weights_only=True)
    unet = UNet2DConditionModel.from_pretrained(M, subfolder='unet').to('cuda')
    aligner = ControlNetModel.from_unet(unet)
    det = detail_encoder(unet, R + '/models/image_encoder_l/', 'cuda', dtype=torch.float32)
    for mod, n in ((aligner, 'uv_structure_aligner.bin'), (det, 'flaw_tolerant_facial_detail_extractor.bin')):
        sd = load(n); r = mod.load_state_dict(sd, strict=False); print(n, 'cles', len(sd), 'inattendues', len(r.unexpected_keys))
    aligner.to('cuda'); det.to('cuda')
    pipe = StableDiffusionControlNetPipeline.from_pretrained(M, safety_checker=None, unet=unet, controlnet=aligner, torch_dtype=torch.float32).to('cuda')
    pipe.scheduler = DDIMScheduler.from_config(pipe.scheduler.config)
uv = Image.open(R + '/data-process/resources/uv.jpg').convert('RGB').resize((512, 512))
skin = cv2.resize(cv2.imread(R + '/data-process/resources/mask.jpg', 0), (1024, 1024)) > 127
x0, n_ = 192, 640
for who in persons:
    d = __import__('os').environ.get('TETE_OUT', (RAC + '/TESTS/Outputs/')) + f'9F-maps-20261216/{who}/'
    alb = np.array(Image.open(d + 'albedo_details.png').convert('RGB')); obs = np.array(Image.open(d + 'source_vue.png')) > 0
    obs &= alb.sum(-1) > 30
    if step == 'gen':
        src_ = alb if mode == 'apres' else np.array(Image.open(d + 'photo.png').convert('RGB'))
        flaw = src_ * (obs & skin)[..., None]; fc = Image.fromarray(flaw[x0:x0+n_, x0:x0+n_]).resize((512, 512), Image.LANCZOS); fc.save(d + f'freeuv_{mode}_entree.png')
        res = det.generate(uv_structure_image=uv, flaw_uv_image=fc, pipe=pipe, guidance_scale=1.4, seed=7)
        res = res.convert('RGB'); res.save(d + f'freeuv_{mode}_brut.png'); print(who, mode, 'genere', flush=True); continue
    res = Image.open(d + ('freeuv_apres_brut.png' if mode == 'apres' else 'freeuv_avant_delit.png')).convert('RGB')
    gen = np.zeros_like(alb, dtype=np.float64); gen[x0:x0+n_, x0:x0+n_] = np.array(res.resize((n_, n_), Image.BICUBIC))
    valid = np.zeros_like(obs); foot = np.array(Image.open(d + f'freeuv_{mode}_brut.png').convert('RGB').resize((n_, n_), Image.BICUBIC)).sum(-1) > 60
    valid[x0:x0+n_, x0:x0+n_] = ndi.binary_erosion(foot, iterations=3)
    # calage basse frequence de la generation sur notre albedo, puis raccord fondu
    core = ndi.binary_erosion(obs & valid, iterations=4)
    L, G = (alb / 255.) ** 2.2, (gen / 255.) ** 2.2
    r_ = np.log(np.maximum(L, 2e-3)) - np.log(np.maximum(G, 2e-3)); wgt = core.astype(float); F = None
    for s_ in (25, 100):
        den = ndi.gaussian_filter(wgt, s_); f_ = np.stack([ndi.gaussian_filter(r_[..., c] * wgt, s_) / np.maximum(den, 1e-9) for c in range(3)], -1)
        a_ = np.clip(den / .08, 0, 1)[..., None]; F = f_ if F is None else F * A0 + f_ * (1 - A0); A0 = a_
    G = np.clip(G * np.exp(np.clip(F, -1.2, 1.2)), 0, 1)
    k = np.clip(ndi.distance_transform_edt(obs) / 10., 0, 1)[..., None]
    out = np.where(valid[..., None], L * k + G * (1 - k), L * obs[..., None])
    Image.fromarray((np.clip(out, 0, 1) ** (1/2.2) * 255).round().astype(np.uint8)).save(d + f'albedo_freeuv_{mode}.png')
    Image.fromarray(((obs | valid) * 255).astype(np.uint8)).save(d + f'freeuv_{mode}_couverture.png')
    print(who, 'texels vus', int(obs.sum()), 'completes par FreeUV', int((valid & ~obs).sum()), flush=True)
