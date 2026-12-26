"""Génération SHARP autonome : aucun autre moteur, sortie PLY native dans le repère caméra."""
import json, math, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from focale_exif import focale, en_pixels, taille_orientee, DIAG
from photos_outils import essai_focale
from moteurs import photos_de


def camera(photo, mode):
    taille = taille_orientee(photo)
    if mode in ('', 'auto', 'exif'):
        q, msg = focale(photo)
        if q: return q['f35'], q['source']
        if mode == 'exif': raise ValueError(msg)
        return 35., 'hypothèse 35 mm équiv. (EXIF non fiable, aucune seconde IA)'
    return en_pixels(mode, taille) * DIAG / math.hypot(*taille), 'saisie ' + mode


def principal(R, sortie, remplacement='', source_photo=''):
    rg = json.loads((R / 'reglages.json').read_text(encoding='utf-8'))
    photo = Path(source_photo).resolve() if source_photo else photos_de(R, 'principale')[0]
    if not photo.is_file(): raise ValueError('photo source introuvable')
    mode = str(remplacement or {k.lower(): v for k,v in (rg.get('focales') or {}).items()}.get(photo.name.lower(), 'auto')).strip().lower()
    mm, source = camera(photo, mode)
    print(f'SHARP natif : {mm:.2f} mm équiv. ({source})', flush=True)
    j = {'photo': photo.as_posix(), 'sortie': sortie.as_posix(), 'focales': [mm], 'mode': mode, 'ply_natif': True, 'source_focale': source}
    r = essai_focale(j)
    (sortie / 'camera.json').write_text(json.dumps(r, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    try: principal(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else '', sys.argv[4] if len(sys.argv) > 4 else '')
    except ValueError as e: sys.exit(str(e))
