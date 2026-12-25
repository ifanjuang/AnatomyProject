"""Ce qui est deja calcule pour une tete en cours, arretee ou en echec : cartes Sapiens2 par photo, texture, rendus. Lecture seule, images gardees dans travail/_deja."""
import json, re
from pathlib import Path
import numpy as np
IMAGES = {'.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tif', '.tiff'}


def _raw(R): return next(Path(R).glob('travail/9F-bake-uv-*'), None)


def inachevees(sortie, faites, n=12):
    """tetes commencees sans resultat a ouvrir, la plus recente d'abord : au moins une camera ou des cartes Sapiens2"""
    L = [(max(f.stat().st_mtime for f in F), p.name) for p in Path(sortie).iterdir() if p.is_dir() and p.name not in faites and (F := list(p.glob('travail/9F-bake-uv-*/*/cam.npz')))]
    return [x for _, x in sorted(L, reverse=True)[:n]]


def planches(R):
    """[{nom, fichier}] : une planche par photo (zones, profondeur, normales), refaite seulement si la carte a change"""
    import cv2
    R = Path(R); raw = _raw(R); D = R / 'travail/_deja'; S = []
    if not raw: return S
    for z in sorted(raw.glob('*/sapiens_raw_0.npz')):
        f = D / f'{z.parent.name}.jpg'
        if not f.is_file() or f.stat().st_mtime < z.stat().st_mtime:
            try:
                with np.load(z) as d: P, a, sg, rgb, N = d['points'][..., 2].astype(np.float32), d['alpha'], d['seg'], d['rgb'], d['normales'].astype(np.float32) if 'normales' in d.files else None
            except (OSError, ValueError, KeyError, EOFError): continue      # en cours d'ecriture
            from analyse import couleurs_profondeur, teinte
            m = a > .5; PAL = np.array([teinte(i) for i in range(256)]); s = (rgb * .3).astype(np.uint8); k = sg > 0; s[k] = (rgb[k] * .4 + PAL[sg[k]] * .6).astype(np.uint8); T = [rgb, s, couleurs_profondeur([P], [m])[0][0]]
            if N is not None: T.append(np.where(m[..., None], np.clip((N * [.5, -.5, -.5] + .5) * 255, 0, 255), 24).astype(np.uint8))
            h = 640; T = [cv2.resize(x, (round(x.shape[1] * h / x.shape[0]), h), interpolation=cv2.INTER_AREA) for x in T]; D.mkdir(exist_ok=True); ok, b = cv2.imencode('.jpg', np.hstack(T)[..., ::-1], [1, 90])
            if ok: f.write_bytes(b.tobytes())
        if f.is_file(): S.append({'nom': 'Sapiens2 : photo, zones, profondeur, normales', 'fichier': f'travail/_deja/{f.name}'})
    return S


def photos(R, depot):
    """photos de la derniere creation, encore presentes : liste enregistree, sinon travaux de calcul, sinon dossier de depot"""
    f = Path(depot) / 'photos.json'; L = []
    try: L = [x for x in json.loads(f.read_text(encoding='utf-8')) if Path(x['chemin']).is_file()] if f.is_file() else []
    except (OSError, ValueError, TypeError, KeyError): pass
    if L: return L
    for g in sorted((Path(R) / 'travail/_tmp').glob('*.json')):
        try: J = json.loads(g.read_text(encoding='utf-8')); L += [x['photo'] for x in J.values() if isinstance(x, dict) and isinstance(x.get('photo'), str)] if isinstance(J, dict) else []
        except (OSError, ValueError): continue
    L = [p for p in dict.fromkeys(Path(x).resolve().as_posix() for x in L) if Path(p).is_file()] or [p.resolve().as_posix() for p in sorted(Path(depot).glob('*')) if p.suffix.lower() in IMAGES]
    return [{'chemin': p} for p in L]


def liste(R):
    """tout ce qui peut deja se regarder, et si le nuage peut etre fait sans repartir de zero"""
    R = Path(R); raw = _raw(R); L = planches(R)
    for f, t in (('textures/albedo.png', 'Texture de peau'), ('face.jpg', 'Rendu de face'), ('trois-quarts.jpg', 'Rendu de trois quarts')):
        if (R / f).is_file(): L.append({'nom': t, 'fichier': f})
    return {'images': [x | {'url': f"/deja/{R.name}/{x['fichier']}?{int((R / x['fichier']).stat().st_mtime)}"} for x in L], 'pret_splats': bool(raw and any(raw.glob('*/sapiens_raw_0.npz')))}


def permis(chemin): return bool(re.fullmatch(r'travail/_deja/[\w\-]+\.jpg|textures/albedo\.png|face\.jpg|trois-quarts\.jpg', chemin))
