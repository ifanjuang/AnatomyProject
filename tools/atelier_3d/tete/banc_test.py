"""Test de ressemblance : les tetes faites depuis une photo, notees sur plusieurs photos cachees de la meme personne, avec des tetes d'une autre personne en controle. worker, -I -X utf8.
usage : banc_test.py <travail.json> : {"entree": photo, "temoins": [photos], "tetes": [{"nom", "fichier"}], "controles": [{"nom", "fichier"}], "sortie": dossier, "controle": photo de cette autre personne, verifiee, "cache": dossier des normales}
Ecrit resume.json, test.png et test.csv.
Une photo cachee est ecartee si c'est la photo d'entree, si le visage n'y est pas lu, ou si ArcFace n'y reconnait pas la personne de l'entree.
ressemblance : ArcFace du rendu contre la photo cachee, en % de ce qu'obtient la photo d'entree elle-meme. 100 = aussi ressemblant que l'entree. Un maillage gris n'en a pas.
Le controle dit si une note prouve quelque chose : une tete d'une autre personne qui fait aussi bien sur la meme photo la rend muette."""
import csv, hashlib, json, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

sys.path.insert(0, str(Path(__file__).resolve().parent)); import banc as B
AUTRE = .30                            # vraies photos essayees : personnes differentes 0,22 au plus, meme personne 0,44 au moins
NOTES = {'ressemblance_pct': 1, 'global_pct': -1, 'relief_deg': -1, 'contour_pct': -1, 'manque_pct': -1}      # sens de chaque note
TITRES = {'ressemblance_pct': 'Likeness, % of input', 'global_pct': 'Landmark gap, %', 'relief_deg': 'Relief gap, degrees', 'contour_pct': 'Outline gap, %', 'manque_pct': 'Missing skin, %'}


def tour(L):
    """de quel cote et de combien le visage est tourne : 0 = de face, environ 0,3 = de trois quarts"""
    a, b = (np.linalg.norm(L[4] - L[j]) for j in (33, 263)); return round(float((a - b) / (a + b)), 2)


def tri(entree, temoins, lire, identite):
    """[(photo, lecture, cosinus avec l'entree)] gardees et [{photo, raison}] ecartees ; lire(photo) -> (image, reperes, hw)"""
    h = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest(); vus = {h(entree)}; E = lire(entree); bon, non = [], []
    for p in temoins:
        k = h(p)
        if k in vus: non.append(dict(photo=Path(p).name, raison='same file as the input or as another test photo')); continue
        vus.add(k)
        try: x = lire(p)
        except ValueError: non.append(dict(photo=Path(p).name, raison='no face found')); continue
        c = identite([x[0], E[0]], [x[1], E[1]]); c = c[0] if c else None
        if c is not None and c < AUTRE: non.append(dict(photo=Path(p).name, raison=f'another person, or face too hidden (ArcFace {c:.2f})')); continue
        bon.append((p, x, c))
    return E, bon, non


def bilan(photos, noms, controles):
    """par tete : mediane de chaque note, photos notees, et sur combien de photos elle bat toutes les tetes de controle"""
    R = {}
    for n in noms:
        r = dict(notees=0, photos=len(photos), controle={})
        L = [{x['nom']: x for x in p['resultats'] if 'echec' not in x} for p in photos]; r['notees'] = sum(n in x for x in L)
        for k, s in NOTES.items():
            v = [x[n][k] for x in L if n in x and x[n].get(k) is not None]; r[k] = round(float(np.median(v)), 2) if v else None
            c = [(x[n][k], [x[m][k] for m in controles if m in x and x[m].get(k) is not None]) for x in L if n in x and x[n].get(k) is not None]; c = [(a, b) for a, b in c if b]
            r['controle'][k] = [sum(all((a - y) * s > 0 for y in b) for a, b in c), len(c)]
        for k in ('nez', 'bouche', 'visage', 'machoire'):
            v = [x[n]['largeurs'][k] for x in L if n in x and x[n].get('largeurs', {}).get(k)]; r.setdefault('largeurs_pct', {})[k] = round(100 * float(np.median(v)) - 100, 1) if v else None
        R[n] = r
    return R


def police(k):
    for f in ('segoeui.ttf', 'arial.ttf', 'DejaVuSans.ttf'):
        try: return ImageFont.truetype(f, k)
        except OSError: pass
    return ImageFont.load_default(k)


def planche(photos, noms, controles, R, titre, chemin, c=230):
    """une ligne par photo cachee, une colonne par tete ; puis le tableau des notes"""
    T = [*noms, *controles]; W = 40 + (len(T) + 1) * c; W = max(W, 1180); H = 90 + len(photos) * (c + 52) + 90 + 34 * (len(noms) + 1); im = Image.new('RGB', (W, H), '#15171a'); d = ImageDraw.Draw(im); t = lambda x, y, s, k=15, q='#e8e8e8': d.text((x, y), s, font=police(k), fill=q)
    t(20, 12, titre, 24); t(20, 46, 'Hidden photos were not used to build the heads. L = likeness in % of what the input photo itself gets. Control = head of another person; a/b = beats it on a photos of b.', 15, '#aab'); y = 78
    for i, n in enumerate(['Hidden photo', *T]): t(20 + i * c, y, ('Control: ' if n in controles else '') + n[:22], 15, '#e0a060' if n in controles else '#9fd0ff')
    y += 24
    for p in photos:
        r = {x['nom']: x for x in p['resultats']}
        for i, n in enumerate(['', *T]):
            v = p['images'].get(n or 'temoin'); x = 20 + i * c
            if v is not None: im.paste(Image.fromarray(v).resize((c - 8, c - 8)), (x, y))
            else: t(x + 8, y + c // 2 - 10, 'not scored', 15, '#e88')
            q = r.get(n, {}); g = lambda k, f: '—' if q.get(k) is None else f.format(q[k])
            t(x, y + c - 4, f"{p['photo'][:16]}  turn {p['tour']:+.2f}" if not n else f"L {g('ressemblance_pct', '{:.0f}')}  gap {g('global_pct', '{:.1f}')}  relief {g('relief_deg', '{:.0f}')}  miss {g('manque_pct', '{:.0f}')}", 14, '#ccc')
        y += c + 28
    y += 10; t(20, y, 'Median over the photos', 16, '#9fd0ff')
    for j, k in enumerate(NOTES): t(270 + j * 175, y, TITRES[k][:28], 13, '#9ab')
    t(1150 if W > 1250 else W - 110, y, 'scored', 13, '#9ab'); y += 26
    for n in noms:
        r = R[n]; t(20, y, n[:32], 16)
        for j, (k, s) in enumerate(NOTES.items()):
            v = [R[m][k] for m in noms if R[m][k] is not None]; b = r[k] is not None and r[k] == (max if s > 0 else min)(v); a, z = r['controle'][k]
            t(270 + j * 175, y, '—' if r[k] is None else f'{r[k]:.1f}' + (f'  control {a}/{z}' if z else ''), 15, '#7ee08a' if b else '#ccc')
        t(1150 if W > 1250 else W - 110, y, f"{r['notees']}/{r['photos']}", 15, '#ccc'); y += 30
    im.crop((0, 0, W, y + 12)).save(chemin)


def releve(photos, cache):
    """normales et zones Sapiens2 de toutes les photos recadrees, en un seul chargement ; gardees d'un essai a l'autre"""
    import subprocess
    cache = Path(cache); cache.mkdir(parents=True, exist_ok=True); F = []
    for p in photos: q = (p * 255).astype(np.uint8); F.append(cache / f'{hashlib.sha1(q.tobytes()).hexdigest()}.npz')
    faire = [(f, p) for f, p in zip(F, photos) if not f.exists()]
    if faire:
        for f, p in faire: Image.fromarray((p * 255).astype(np.uint8)).save(f.with_suffix('.png'))
        r = subprocess.run([sys.executable, '-I', '-X', 'utf8', str(B.T / 'banc_relief.py'), *(str(x) for f, _ in faire for x in (f.with_suffix('.png'), f))], capture_output=True, text=True, encoding='utf-8', errors='replace')
        for f, _ in faire: f.with_suffix('.png').unlink(missing_ok=True)
        if r.returncode: print('relief : indisponible —', r.stderr.strip()[-200:], flush=True)
    out = []
    for f in F:
        if f.exists(): z = np.load(f); out.append((z['normales'].astype(np.float32), z['seg']))
        else: out.append(None)
    return out


def main(j):
    D = Path(j['sortie']); D.mkdir(parents=True, exist_ok=True); noms = [x['nom'] for x in j['tetes']]; cont = [x['nom'] for x in j.get('controles') or []]
    if not noms: raise ValueError('No head to score')
    if len({*noms, *cont}) != len(noms) + len(cont): raise ValueError('Two heads have the same name')

    def lire(p):
        L, hw = B.temoin_reperes(Path(p), D / 'reperes' / hashlib.sha1(str(p).encode()).hexdigest()[:10]); return np.asarray(ImageOps.exif_transpose(Image.open(p)).convert('RGB')), L, hw
    E, bon, non = tri(j['entree'], j['temoins'], lire, B.identite_locale); print(f'{len(bon)} photo(s) cachee(s) gardee(s), {len(non)} ecartee(s)', flush=True)
    if not bon: raise ValueError('No usable test photo: ' + ' ; '.join(f"{x['photo']} : {x['raison']}" for x in non))
    if j.get('controle'):
        x = lire(j['controle']); k = (B.identite_locale([x[0], E[0]], [x[1], E[1]]) or [None])[0]
        if k is not None and k >= AUTRE: raise ValueError(f'The control photo looks like the same person (ArcFace {k:.2f}): choose someone else')
    NS = releve([B.recadre(x[0], x[1])[0] for _, x, _ in bon], j.get('cache') or D / 'normales'); rendu, _ = B.moteur_de_rendu(); verrou = threading.Lock(); T_ = [(x['nom'], x['fichier']) for x in [*j['tetes'], *(j.get('controles') or [])]]

    def rendre(*a):                                                      # un seul rendu a la fois sur la carte ; la lecture des visages, elle, va de front
        with verrou: return rendu(*a)

    def lit(f):
        try: return B.tete_lue(f, B.detecteur_mediapipe, rendre)
        except Exception as e: print(f'{Path(f).name} : {e}', flush=True)

    def note(k):
        (p, (im, L, hw), c), ns = bon[k], NS[k]
        try:
            from focale_exif import focale; q, _ = focale(Path(p)); f = q['f_px'] if q else None
        except Exception: f = None
        G = {}; r = B.juge(T_, im, hw, L, D / f'photo_{k}', B.detecteur_mediapipe, rendre=rendre, f_exif=f, fin=B.detecteur_fin, relief=lambda *_: ns, gardes=G, vus=vus)
        for x in r['resultats']: x['ressemblance_pct'] = round(100 * x['identite'] / c, 1) if c and x.get('identite') is not None else None
        print(f'photo {k + 1}/{len(bon)} notee', flush=True)
        return dict(photo=Path(p).name, tour=tour(L), identite_entree=c, focale_connue=bool(f), resultats=r['resultats'], images={'temoin': (B.recadre(im, L)[0] * 255).astype(np.uint8), **{n: v['im'] for n, v in G.items()}})
    with ThreadPoolExecutor(4) as e:
        F = list(dict.fromkeys(f for _, f in T_)); vus = {f: v for f, v in zip(F, e.map(lit, F)) if v}; photos = list(e.map(note, range(len(bon))))
    R = bilan(photos, noms, cont); planche(photos, noms, cont, R, 'Likeness test', D / 'test.png')
    with open(D / 'test.csv', 'w', newline='', encoding='utf-8') as h:
        w = csv.writer(h); w.writerow(['photo', 'turn', 'head', 'control', *NOTES, 'identity', 'nose_width', 'mouth_width', 'face_width', 'jaw_width', 'not_scored'])
        for p in photos:
            for x in p['resultats']: w.writerow([p['photo'], p['tour'], x['nom'], x['nom'] in cont, *(x.get(k) for k in NOTES), x.get('identite'), *((x.get('largeurs') or {}).get(k) for k in ('nez', 'bouche', 'visage', 'machoire')), x.get('echec', '')])
    for p in photos: p.pop('images')
    s = dict(entree=Path(j['entree']).name, tour_entree=tour(E[1]), photos=photos, ecartees=non, bilan=R, controles=cont, fichiers=['test.png', 'test.csv']); (D / 'resume.json').write_text(json.dumps(s, indent=1, ensure_ascii=False), encoding='utf-8'); return s


if __name__ == '__main__':
    try: main(json.loads(Path(sys.argv[1]).read_text(encoding='utf-8')))
    except ValueError as e: sys.exit(str(e))
