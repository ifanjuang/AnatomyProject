"""Focale en pixels depuis l'EXIF, seulement si l'image est entiere (pas recadree ni redimensionnee).
usage : focale_exif.py <job.json {cle: {photo, dossier}}>  -> ecrit <dossier>/focale.json {"f_px", "f35", "source"} quand c'est sur.
Image entiere = taille egale a PixelXDimension/PixelYDimension de l'EXIF, ou a une taille native connue de l'appareil."""
import sys, json, math, re
from pathlib import Path
from PIL import Image, ImageOps
NATIVES = {'X-T30 II': [(6240, 4160)], 'iPhone 15 Pro': [(4032, 3024), (5712, 4284)], 'E-M10 Mark III': [(4608, 3456)], 'M2007J3SG': [(2592, 5760), (4000, 3000)]}
FACTEUR = {'X-T30 II': 1.53, 'E-M10 Mark III': 2.0}                    # quand l'EXIF n'a pas la focale 35 mm

DIAG = 43.27                                                           # diagonale du plein format (24 x 36), mm
UNITE = {2: 25.4, 3: 10., 4: 1.}                                       # FocalPlaneResolutionUnit -> mm


def optique(photo):
    """focale lue dans l'EXIF : mm graves sur l'objectif, facteur du capteur, mm en plein format ; None si inconnu"""
    ex = Image.open(photo).getexif(); e = ex.get_ifd(0x8769); m = str(ex.get(0x0110, '')).strip('\x00 '); nb = lambda k: float(e[k]) if e.get(k) else None
    try: mm, f35 = nb(0x920A), nb(0xA405)
    except (TypeError, ValueError, ZeroDivisionError): mm = f35 = None
    k = f35 / mm if f35 and mm else FACTEUR.get(m)
    if not k:                                                          # taille du capteur : pixels de l'image / pixels par unite
        try: u = UNITE[int(e.get(0xA210) or 2)]; k = DIAG / math.hypot(float(e[0xA002]) / float(e[0xA20E]) * u, float(e[0xA003]) / float(e[0xA20F]) * u)
        except (KeyError, TypeError, ValueError, ZeroDivisionError): k = None
        if k and not .6 < k < 9: k = None
    if not f35 and mm and k: f35 = mm * k
    return {'mm': round(mm, 1) if mm else None, 'facteur': round(k, 2) if k else None, 'f35': round(f35, 1) if f35 else None, 'modele': m}


def en_pixels(v, taille):
    """valeur saisie -> pixels. « 45mm*2 » : 45 mm sur un capteur x2, soit 90 mm en plein format ; « 90mm » ou « 90 » : plein format.
    Un nombre seul a partir de 300 est une ancienne saisie en pixels."""
    m = re.fullmatch(r'(\d{1,6}(?:\.\d+)?)(mm)?(?:\*(\d{1,2}(?:\.\d+)?))?', str(v).strip().lower().replace(',', '.').replace(' ', ''))
    if not m or not float(m[1]) or (m[3] and not float(m[3])): raise ValueError(f'focale incomprise : {v} (exemple : 50mm)')
    if not m[2] and not m[3] and float(m[1]) >= 300: return float(m[1])
    f35 = float(m[1]) * float(m[3] or 1)
    if not 8 <= f35 <= 2000: raise ValueError(f'focale hors limites : {f35:.0f} mm en plein format')
    return f35 / DIAG * math.hypot(*taille)


def crop_centre(taille, fractions, f_px):
    """Recadrage centré, sans redimensionnement : K conserve fx/fy.
    Renvoie le rectangle en pixels et la focale équivalente du nouveau cadre."""
    W, H = map(int, taille)
    u, v = map(float, fractions)
    if not (0 < u <= 1 and 0 < v <= 1 and math.isfinite(f_px) and f_px > 0):
        raise ValueError('rectangle ou focale invalide')
    # Marges identiques de part et d'autre : conserve exactement le point principal.
    x, y = round(W * (1-u)/2), round(H * (1-v)/2)
    w, h = W-2*x, H-2*y
    if min(w, h) < 64: raise ValueError('recadrage trop petit (64 px minimum)')
    mm = f_px * DIAG / math.hypot(w, h)
    if not 8 <= mm <= 2000: raise ValueError('focale équivalente du crop hors limites')
    return (x,y,W-x,H-y), mm


def taille_orientee(photo):
    with Image.open(photo) as im:
        return ImageOps.exif_transpose(im).size


def en_mm(v, taille):
    """ancienne saisie en pixels -> mm plein format, pour la page ; le reste est rendu tel quel"""
    v = str(v).strip().lower()
    try: return v if v in ('', 'auto', 'exif') or 'mm' in v else f'{en_pixels(v, taille) * DIAG / math.hypot(*taille):.2f}'.rstrip('0').rstrip('.') + 'mm'
    except ValueError: return 'auto'


def focale(photo):
    # Le crop Atelier ne revendique pas un EXIF de capteur plein format : contrat écrit à côté.
    p = Path(photo)
    sidecar = p.with_suffix('.crop.json')
    if sidecar.is_file():
        try:
            c = json.loads(sidecar.read_text(encoding='utf-8')); W,H = taille_orientee(p)
            x,y,x2,y2 = c['rectangle']; fw,fh = c['taille_source']; f = float(c['f_px'])
            if x+x2 == fw and y+y2 == fh and (W,H) == (x2-x,y2-y) and math.isfinite(f) and f > 0:
                mm = f * DIAG / math.hypot(W,H)
                if 8 <= mm <= 2000: return {'f_px': f, 'f35': mm, 'source': 'Crop centré Atelier'}, 'ok'
        except (OSError,ValueError,TypeError,KeyError): pass
    im = Image.open(photo); ex = im.getexif(); e2 = ex.get_ifd(0x8769); modele = str(ex.get(0x0110, '')).strip('\x00 ')
    f35 = optique(photo)['f35']; W, H = ImageOps.exif_transpose(im).size; brut = im.size
    if not f35: return None, f'pas de focale 35 mm ({modele})'
    tailles = [(e2.get(0xA002), e2.get(0xA003))] if e2.get(0xA002) else []
    tailles += NATIVES.get(modele, [])
    if not any(t and sorted(brut) == sorted(t) for t in tailles): return None, f'image recadree ou redimensionnee ({modele}, {brut})'
    # focale 35 mm equivalente : rapportee a la diagonale 43,27 mm
    return {'f_px': float(f35) / DIAG * math.hypot(W, H), 'f35': float(f35), 'source': f'EXIF {modele}'}, 'ok'

if __name__ == '__main__':
    job = json.load(open(sys.argv[1], encoding='utf-8'))
    for k, v in job.items():
        q, msg = focale(v['photo']); print(k, msg if q is None else f"{q['f_px']:.0f} px ({q['f35']:.0f} mm eq.)")
        f = Path(v['dossier']) / 'focale.json'
        if q: f.write_text(json.dumps(q), encoding='utf-8')
        elif f.exists(): f.unlink()

