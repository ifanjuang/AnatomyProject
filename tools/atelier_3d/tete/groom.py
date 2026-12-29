"""Cheveux en meches d'une tete, de bout en bout : recadrage de la photo principale, SAFE-Hair (GPU), pose sur la tete, export studio et Unreal. worker.
usage : groom.py <dossier tete> [photo | usc:<numero>]     coiffure de la photo, ou de la bibliotheque avec les couleurs de la photo ; sans second argument : celle de cheveux/coiffure.json. Ecrit <tete>/cheveux/ (meches.glb, cheveux.abc, meches.npz, meches.json).
SAFE-Hair n'est relance que si la photo recadree ou nos reglages ont change (travail/meches/cle.txt). En cas d'echec, aucun cheveu perime n'est garde."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC, moteur; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, os, hashlib, subprocess
from pathlib import Path
T = Path(__file__).parent; sys.path.insert(0, str(T)); S = Path((moteur('SAFE-Hair'))); FICH = ('meches.glb', 'cheveux.abc', 'meches.npz', 'meches.json')


def lance(cmd, cwd, quoi, **env):
    r = subprocess.run([str(c) for c in cmd], cwd=str(cwd), capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=900, env={**os.environ, 'PYTHONUTF8': '1', **env})
    if r.returncode: raise SystemExit(f'{quoi} : ' + ((r.stderr or r.stdout).strip().splitlines() or ['?'])[-1][:300])
    return r.stdout


if __name__ == '__main__':
    R = Path(sys.argv[1]).resolve(); O = R / 'travail' / 'meches'; O.mkdir(parents=True, exist_ok=True); [(R / 'cheveux' / f).unlink(missing_ok=True) for f in FICH]
    import coiffure
    src = sys.argv[2] if len(sys.argv) > 2 else coiffure.lire(R)['source']; vue = (sys.argv[3] if len(sys.argv) > 3 else None) or coiffure.lire(R)['photo'] or coiffure.photo_auto(R)
    if not (S / 'poids/safehair_hair20k.pt').exists(): raise SystemExit('SAFE-Hair absent : ' + str(S))
    W = [sys.executable, '-I', '-W', 'ignore', '-X', 'utf8']; ph = O / 'photo.png'; lance([*W, T / 'meches_photo.py', R, ph, vue], T, 'recadrage')
    c = hashlib.sha1(ph.read_bytes() + (T / 'meches_infer.py').read_bytes()).hexdigest(); k = O / 'cle.txt'; npz = O / 'photo.npz'; deja = npz.exists() and k.exists() and k.read_text() == c
    if not deja:
        k.unlink(missing_ok=True); npz.unlink(missing_ok=True)
        lance([S / 'venv/Scripts/python.exe', T / 'meches_infer.py', '--ckpt', S / 'poids/safehair_hair20k.pt', '--curl_bank', S / 'poids/curl_bank.npz', '--parsing_model', S / 'poids/parsing', '--landmarker', (RAC + '/Face3D/mediapipe_models/face_landmarker.task'), '--out', O, '--formats', 'npz', '--image', ph],
              S / 'code/SAFE-Hair', 'SAFE-Hair', TORCH_HOME=str(S / 'torch_home'), HF_HOME=str(S / 'hf'), XDG_CACHE_HOME=str(S / 'cache'), HF_HUB_OFFLINE='1', TEMP=(RAC + '/tmp'), TMP=(RAC + '/tmp'))
        if not npz.exists(): raise SystemExit('SAFE-Hair : aucun cheveu trouve sur la photo')
        k.write_text(c)
    if src.startswith('usc:'): npz = O / 'style.npz'; coiffure.style(src[4:], O / 'photo.npz', npz)
    elif src != 'photo': raise SystemExit('coiffure inconnue')
    coiffure.garder(R, source=src, photo=vue); print('deja calcule' if deja else 'calcule'); print(lance([*W, T / 'meches3d.py', R, npz], T, 'pose').strip().splitlines()[-1])
