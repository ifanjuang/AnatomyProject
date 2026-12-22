"""GNM Head (Google) ajuste sur une ou plusieurs photos d'une meme personne, sans le rendu Mitsuba de l'exemple officiel.
usage (venv GNM) : gnm_fit.py <job.json>
job : {"photos": [chemins], "focales_px": [f par photo ou null], "sortie": "gnm.npz", "preset": "vit_large"}
Les focales viennent du pipeline (camera FLAME calee) : GNM, lui, prend par defaut la plus grande dimension de l'image,
ce qui fausse la perspective (visage trop petit pour le crane sur une photo recadree).
Ecrit : identity (partagee), par photo : vertices (repere camera OpenCV), K, world_to_camera, expression ; triangles, uv par triangle.
"""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, os, json, shutil, tempfile
os.environ.setdefault('GNM_CACHE_DIR', (RAC + '/models/gnm'))
import numpy as np
from PIL import Image, ImageOps
from gnm.prediction import gnm_loader
from gnm.prediction.fitter import collection as collection_module, first_order_fitter, forward, parameters as parameters_module, sample_data_loader
from gnm.prediction.fitter.losses import face_losses
from gnm.prediction.fitter.processors import box as box_processor, gmr as gmr_processor, intrinsics, landmark_weights, landmarks as landmarks_processor, pipeline as pipeline_module, pnp_initializer
from gnm.prediction.fitter.scenarios import collection_builder, presets, scenario
from gnm.prediction.models import catalog
from gnm.prediction.predictors import gmr, landmarks
from gnm.prediction.predictors.detectors import iterative_detector
from gnm.shape import gnm_jax, gnm_numpy

J = json.load(open(sys.argv[1], encoding='utf-8')); photos = J['photos']; foc = J.get('focales_px') or [None] * len(photos)
tmp = Path_ = None
# copies redressees (EXIF) et ordonnees : l'ordre des images GNM = ordre des noms
tmp = tempfile.mkdtemp(dir=os.environ.get('TEMP')); tailles = []
COTE = int(J.get('cote', 2048)); ech = []
ims = [ImageOps.exif_transpose(Image.open(p)).convert('RGB') for p in photos]; tailles = [im.size for im in ims]
fk = [f or max(t) for f, t in zip(foc, tailles)]
# GNM empile les images (meme taille) et partage une camera : chaque photo est mise a l'echelle pour que toutes aient la meme focale F,
# puis posee au centre d'un carre COTE (centre optique garde)
F_commun = COTE * min(f / max(t) for f, t in zip(fk, tailles))
for k, im in enumerate(ims):
    if len(photos) > 1:
        e = F_commun / fk[k]; im = im.resize((max(1, round(im.size[0] * e)), max(1, round(im.size[1] * e))), Image.LANCZOS)
        c = Image.new('RGB', (COTE, COTE)); c.paste(im, ((COTE - im.size[0]) // 2, (COTE - im.size[1]) // 2)); im = c
    else: e = 1.
    ech.append(e); im.save(os.path.join(tmp, f'{k:03d}.png'))
sample = sample_data_loader.load_sample(photos[0] if len(photos) == 1 else tmp)
if len(photos) == 1: sample = sample_data_loader.load_sample(os.path.join(tmp, '000.png'))
ordre = [int(os.path.basename(str(m))[:3]) for m in sample.media_paths]
sc = np.array([F_commun / COTE] if len(photos) > 1 else [fk[0] / max(tailles[0])], np.float32)

intr = intrinsics.IntrinsicsFromImageSizeProcessor()
object.__setattr__(intr, 'focal_scale', sc if len(sc) > 1 else float(sc[0]))     # focale par photo (le controle d'origine n'accepte qu'un nombre)

preset = J.get('preset', 'vit_large')
lm = landmarks.LandmarkModel.from_remote(version=gnm_numpy.GNMMajorVersion.V4, variant=gnm_numpy.GNMVariant.HEAD, preset=catalog.LandmarkModelPreset(preset))
gm = gmr.GMRModel.from_remote(version=gnm_numpy.GNMMajorVersion.V4, variant=gnm_numpy.GNMVariant.HEAD, preset=catalog.GMRModelPreset('vit_large'), signature='inference_with_camera_to_image')
gnp = gnm_loader.load_gnm_from_remote(gnm_numpy.GNM, version=gnm_numpy.GNMMajorVersion.V4, variant=gnm_numpy.GNMVariant.HEAD)
gjx = gnm_jax.GNM.from_gnm(gnp)
det = iterative_detector.IterativeDetector(model=lm)
b = collection_builder.CollectionBuilder.from_scenario(sample.scenario, gnm_np=gnp, image_processor=sample.image_processor)
fit = first_order_fitter.FirstOrderFitter(stages=presets.presets_for_scenario(sample.scenario),
                                          forward_fn=lambda p, c: forward.landmark_fitting_forward(gnm_jnp=gjx, parameters=p, collection=c),
                                          losses=face_losses.build_face_loss(gnm_np=gnp), verbose=False)
pipe = pipeline_module.ProcessorPipeline(processors=(b.processors[0], box_processor.IndependentImageBoxProcessor(detector=det),
                                                     landmarks_processor.DenseLandmarksProcessor(model=lm, refinement_steps=0), *b.processors[1:],
                                                     landmark_weights.OutOfFrameWeightsProcessor(), intr,
                                                     gmr_processor.GMRProcessor(model=gm, gnm_np=gnp), pnp_initializer.GNMPnPInitializer(gnm_np=gnp), fit))
obs, par = pipe.process(collection_module.Collection(), parameters_module.FittingParameters())
val = lambda k: np.asarray(par.get_by_path(k).value)
nf = len(ordre)
ide = val('gnm.identity').reshape(-1, gnp.identity_dim)[0]
ex = np.broadcast_to(val('gnm.expression').reshape(-1, gnp.expression_dim), (nf, gnp.expression_dim)) if val('gnm.expression').size >= nf * gnp.expression_dim else np.tile(val('gnm.expression').reshape(1, -1), (nf, 1))
rot = val('gnm.rotations'); rot = rot.reshape(-1, *rot.shape[-2:]); rot = np.broadcast_to(rot, (nf, *rot.shape[-2:])) if len(rot) == 1 else rot[:nf]
tr = val('gnm.translation').reshape(-1, 3); tr = np.broadcast_to(tr, (nf, 3)) if len(tr) == 1 else tr[:nf]
cam = par.get_by_path('camera'); W2C, KK = [np.asarray(x).reshape(-1, *np.asarray(x).shape[-2:]) for x in cam.get_opencv_matrices()]
W2C = np.broadcast_to(W2C, (nf, 4, 4)) if len(W2C) == 1 else W2C[:nf]; KK = np.broadcast_to(KK, (nf, 3, 3)) if len(KK) == 1 else KK[:nf]
V = np.asarray(gnp(identity=np.tile(ide, (nf, 1)), expression=np.asarray(ex), rotations=np.asarray(rot), translation=np.asarray(tr)))
Vc = np.einsum('fvj,fij->fvi', V, W2C[:, :3, :3]) + W2C[:, None, :3, 3]
inv = np.argsort(ordre)                                                   # retour a l'ordre du job
KK = np.array(KK)[inv]; W2C = np.asarray(W2C)[inv]; Vc = Vc[inv]
for k in range(len(photos)):                                               # K ramenee a la photo d'origine
    KK[k, :2] /= ech[k]; KK[k, 0, 2], KK[k, 1, 2] = tailles[k][0] / 2, tailles[k][1] / 2
V0 = np.asarray(gnp(identity=ide[None], expression=np.zeros((1, gnp.expression_dim)), rotations=np.zeros((1, *rot.shape[-2:])), translation=np.zeros((1, 3))))[0]
np.savez(J['sortie'], identity=ide, neutre=V0.astype(np.float32), vertices=Vc.astype(np.float32), K=KK, world_to_camera=W2C,
         expression=np.asarray(ex)[inv], triangles=np.asarray(gnp.triangles), triangle_uvs=np.asarray(gnp.triangle_uvs), photos=np.array(photos),
         tailles=np.array(tailles), vertex_groups=np.asarray(gnp.skinning_segmentation))
shutil.rmtree(tmp, ignore_errors=True)
print('OK gnm', J['sortie'], len(photos), 'photo(s), focales', [round(float(k[0, 0])) for k in KK], 'px, profondeur', [round(float(np.median(v[:, 2])), 3) for v in Vc], 'm')
