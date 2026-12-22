"""Carte UV Pixel3DMM sur les profils juges (ancrage de pose, pas de note). venv-p3d, -X utf8.
usage : p3d_uv_profils.py <dossier profils>   -> <dossier>/<cle>/uv.npz {uv (h,w,2) dans [0,1], masque (h,w), boite [y0,y1,x0,x1] dans le recadrage profil}"""
import sys, shutil, subprocess, numpy as np
from pathlib import Path
from PIL import Image
sys.path.insert(0, str(Path(__file__).parent)); from chemins import CH
B = Path(CH['P3D_TRAVAIL']); PP = B / 'preprocessed'; L = [sys.executable, '-X', 'utf8', str(Path(__file__).resolve().parents[1] / 'scripts/lance_p3d.py')]
def run(*a):
    r = subprocess.run(L + list(a), capture_output=True, text=True, encoding='utf-8', errors='replace')
    with open(B / 'essais.log', 'a', encoding='utf-8') as f: f.write(r.stdout + r.stderr)
for f in sorted(Path(sys.argv[1]).glob('*/profil.npz')):
    o = f.parent / 'uv.npz'
    if o.exists(): continue
    cle = 'prof_' + f.parent.name; d = B / 'input' / cle; w = PP / cle
    shutil.rmtree(d, ignore_errors=True); shutil.rmtree(w, ignore_errors=True); d.mkdir(parents=True)
    rgb = np.load(f)['rgb']; Image.fromarray(rgb).save(d / 'photo.png')
    run('run_cropping.py', '--video_or_images_path', d.as_posix()); run('run_facer_segmentation.py', '--video_name', cle)
    run('network_inference.py', 'model.prediction_type=uv_map', f'video_name={cle}')
    u, s, c = w / 'p3dmm/uv_map/00000.png', sorted((w / 'seg_og').glob('00000.*')), w / 'crop_ymin_ymax_xmin_xmax.npy'
    if not (u.exists() and s and c.exists()): print(f.parent.name, 'ECHEC (detection du visage ?)', flush=True); continue
    uv = np.asarray(Image.open(u).convert('RGB')).astype(np.float32)[..., :2] / 255; seg = np.asarray(Image.open(s[0]))
    if seg.ndim == 3: seg = seg[..., 0]
    seg = np.asarray(Image.fromarray(seg).resize(uv.shape[1::-1], Image.NEAREST))
    m = np.isin(seg, (2, 6, 7, 10, 12, 13))                         # peau du visage, nez, levres (masque uv de Pixel3DMM, sans cou ni oreilles)
    rgb_w = np.asarray(Image.open(sorted((w / 'rgb').glob('00000.*'))[0])); sc = rgb.shape[1] / rgb_w.shape[1]
    np.savez_compressed(o, uv=uv, masque=m, boite=np.load(c), echelle_rgb=sc)
    print(f.parent.name, 'ok', 'pixels', int(m.sum()), flush=True)
