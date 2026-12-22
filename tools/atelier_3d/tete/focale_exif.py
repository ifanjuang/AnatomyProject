"""Focale en pixels depuis l'EXIF, seulement si l'image est entiere (pas recadree ni redimensionnee).
usage : focale_exif.py <job.json {cle: {photo, dossier}}>  -> ecrit <dossier>/focale.json {"f_px", "f35", "source"} quand c'est sur.
Image entiere = taille egale a PixelXDimension/PixelYDimension de l'EXIF, ou a une taille native connue de l'appareil."""
import sys, json, math
from pathlib import Path
from PIL import Image, ImageOps
NATIVES = {'X-T30 II': [(6240, 4160)], 'iPhone 15 Pro': [(4032, 3024), (5712, 4284)], 'E-M10 Mark III': [(4608, 3456)], 'M2007J3SG': [(2592, 5760), (4000, 3000)]}
FACTEUR = {'X-T30 II': 1.53, 'E-M10 Mark III': 2.0}                    # quand l'EXIF n'a pas la focale 35 mm

def focale(photo):
    im = Image.open(photo); ex = im.getexif(); e2 = ex.get_ifd(0x8769); modele = str(ex.get(0x0110, '')).strip('\x00 ')
    f35, fl = e2.get(0xA405), e2.get(0x920A); W, H = ImageOps.exif_transpose(im).size; brut = im.size
    if not f35 and fl and modele in FACTEUR: f35 = float(fl) * FACTEUR[modele]
    if not f35: return None, f'pas de focale 35 mm ({modele})'
    tailles = [(e2.get(0xA002), e2.get(0xA003))] if e2.get(0xA002) else []
    tailles += NATIVES.get(modele, [])
    if not any(t and sorted(brut) == sorted(t) for t in tailles): return None, f'image recadree ou redimensionnee ({modele}, {brut})'
    # focale 35 mm equivalente : rapportee a la diagonale 43,27 mm
    return {'f_px': float(f35) / 43.27 * math.hypot(W, H), 'f35': float(f35), 'source': f'EXIF {modele}'}, 'ok'

if __name__ == '__main__':
    job = json.load(open(sys.argv[1], encoding='utf-8'))
    for k, v in job.items():
        q, msg = focale(v['photo']); print(k, msg if q is None else f"{q['f_px']:.0f} px ({q['f35']:.0f} mm eq.)")
        f = Path(v['dossier']) / 'focale.json'
        if q: f.write_text(json.dumps(q), encoding='utf-8')
        elif f.exists(): f.unlink()
