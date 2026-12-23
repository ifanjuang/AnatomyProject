"""Pixel3DMM sur les photos d'une tete (venv-p3d, -X utf8). usage : pixel3dmm.py <job.json> <sortie.npz>
job.json : {"tag": nom du suivi, "vues": [[cle, photo], ...], "fl_fixe": focale imposee (optionnel), "size": taille du suivi (256 par defaut, 512 = resolution du reseau)} (photo principale en premier).
fl_fixe : focale commune a toutes les photos, en cotes du recadrage carre du visage (Pixel3DMM la cherche sinon, en partant de 3,9).
Sortie : canonical (5023,3) = tete au repos, frames (N,5023,3) = tete avec l'expression de chaque photo, cles."""
import json, shutil, subprocess, sys, glob, numpy as np, trimesh
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent)); from chemins import CH
B = Path(CH['P3D_TRAVAIL']); PP = B / 'preprocessed'; TR = B / 'tracking'
job = json.load(open(sys.argv[1], encoding='utf-8')); out = Path(sys.argv[2]); tag = job['tag']; vues = job['vues']
L = [sys.executable, '-X', 'utf8', str(Path(__file__).resolve().parents[1] / 'scripts/lance_p3d.py')]
def run(*a):
    r = subprocess.run(L + list(a), capture_output=True, text=True, encoding='utf-8', errors='replace')
    with open(B / 'essais.log', 'a', encoding='utf-8') as f: f.write(r.stdout + r.stderr)
def prep(cle, photo, marge=0.):
    n = f'm_{cle}' + ('_marge' if marge else ''); d = B / 'input' / n; w = PP / n
    if (w / 'p3dmm/uv_map/00000.png').exists() and (w / 'seg_og/00000.png').exists(): return w
    from PIL import Image, ImageOps
    shutil.rmtree(w, ignore_errors=True); shutil.rmtree(d, ignore_errors=True); d.mkdir(parents=True)
    im = ImageOps.exif_transpose(Image.open(photo)).convert('RGB')
    if marge: b = round(marge * max(im.size)); im = ImageOps.expand(im, b, tuple(im.resize((1, 1)).getpixel((0, 0))))      # visage qui remplit toute la photo : leur detecteur le rate sans bord
    im.save(d / 'photo.png')
    run('run_cropping.py', '--video_or_images_path', d.as_posix()); run('run_facer_segmentation.py', '--video_name', n)
    for t in ('normals', 'uv_map'): run('network_inference.py', f'model.prediction_type={t}', f'video_name={n}')
    return w if (w / 'p3dmm/uv_map/00000.png').exists() and (w / 'seg_og/00000.png').exists() else None
pre = {}
for cle, photo in vues:
    pre[cle] = prep(cle, photo) or (prep(cle, photo, .4) if job.get('marge') else None); print('pretraitement', cle, 'ok' if pre[cle] else 'ECHEC', flush=True)
if job.get('pretraitement_seul'): sys.exit(0 if any(pre.values()) else 'pretraitement echoue')   # normales pour --peau, sans le suivi
ok = [c for c, _ in vues if pre[c]]
if not ok or ok[0] != vues[0][0] and not job.get('marge'): sys.exit('Pixel3DMM : photo principale non pretraitee')
w = PP / tag; shutil.rmtree(w, ignore_errors=True)
for i, n in enumerate(ok):
    for sub in ('cropped', 'seg_og', 'p3dmm/normals', 'p3dmm/uv_map', 'PIPnet_landmarks'):
        f = sorted((pre[n] / sub).glob('00000.*'))[0]; (w / sub).mkdir(parents=True, exist_ok=True); shutil.copy(f, w / sub / f'{i:05d}{f.suffix}')
    (w / 'mica' / f'{i:05d}').mkdir(parents=True); np.save(w / 'mica' / f'{i:05d}' / 'identity.npy', np.zeros(300, np.float32))
for o in TR.glob(f'{tag}_nV*'): shutil.rmtree(o)
run('track.py', f'video_name={tag}', 'iters=1500', 'include_neck=False', 'w_exp=0.1', 'use_mouth_lmk=False', 'w_shape=0.01', 'w_shape_general=0.001',
    'normal_super=2000.0', 'sil_super=1000.0', 'use_flame2023=True', 'ignore_mica=True', 'is_discontinuous=True',
    *([f"fl_fixe={float(job['fl_fixe'])}"] if job.get('fl_fixe') else []),
    *([f"size={int(job['size'])}"] if int(job.get('size', 256)) != 256 else []))
m = glob.glob(str(TR / f'{tag}_nV*/mesh'))
if not m: sys.exit('Pixel3DMM : suivi echoue (voir p3d_work/essais.log)')
ld = lambda p: np.asarray(trimesh.load(p, process=False).vertices, np.float64)
np.savez(out, canonical=ld(Path(m[0]) / 'canonical.ply'), frames=np.stack([ld(Path(m[0]) / f'{i:05d}.ply') for i in range(len(ok))]), cles=np.array(ok))
print('Pixel3DMM :', len(ok), 'photos ->', out)
