"""Versions d'une tete : tout ce qu'il faut pour revenir exactement en arriere (forme, textures, peinture, splats, cheveux, corps, travail).
Un fichier identique n'est garde qu'une fois (versions/objets/<empreinte>) : seule la premiere version prend vraiment de la place.
Refaits tout seuls, donc pas gardes : studio, export. Les photos d'origine ne sont ni copiees ni touchees."""
import sys, json, hashlib, shutil, time, os, base64, io
from pathlib import Path
HORS = {'versions', 'pile', 'studio', 'export', 'metahuman'}; AUTOS = 5      # versions automatiques gardees ; celles de l'utilisateur ne sont jamais retirees


def _fichiers(R):
    for d, ds, fs in os.walk(R):
        d = Path(d)
        if d == R: ds[:] = [x for x in ds if x not in HORS]
        elif d == R / 'travail': ds[:] = [x for x in ds if x != '_tmp']
        for f in fs: yield d / f


def _empreinte(p):
    h = hashlib.sha1()
    with open(p, 'rb') as f:
        while b := f.read(1 << 22): h.update(b)
    return h.hexdigest()


def _toutes(R):
    L = []
    for p in (R / 'versions').glob('v*.json'):
        try: L.append(json.loads(p.read_text(encoding='utf-8')))
        except ValueError: pass
    return sorted(L, key=lambda v: -v['date'])


def _elague(R):
    L = _toutes(R)
    for v in [v for v in L if v['auto']][AUTOS:]: (R / 'versions' / f"{v['id']}.json").unlink(missing_ok=True)
    utiles = {e[0] for v in _toutes(R) for e in v['fichiers'].values()}
    for o in (R / 'versions/objets').glob('*'):
        if o.name not in utiles: o.unlink(missing_ok=True)


def garder(R, nom, auto=False, etat=None, image=None):
    """etat : reglages de l'ecran (curseurs, peau, maps) ; image : petite vue de la tete (data:image/jpeg)"""
    R = Path(R); O = R / 'versions/objets'; O.mkdir(parents=True, exist_ok=True); connu = {}
    for v in _toutes(R):
        for rel, (h, m, t) in v['fichiers'].items(): connu[rel, m, t] = h
    F = {}
    for p in _fichiers(R):
        s = p.stat(); rel = p.relative_to(R).as_posix(); h = connu.get((rel, s.st_mtime_ns, s.st_size)) or _empreinte(p); o = O / h
        if not o.exists(): t = O / (h + '.tmp'); shutil.copyfile(p, t); os.replace(t, o)
        F[rel] = [h, s.st_mtime_ns, s.st_size]
    n = time.time_ns(); i = f'v{n}'; v = {'id': i, 'nom': str(nom)[:60], 'date': n / 1e9, 'auto': bool(auto), 'etat': etat or {}, 'fichiers': F}
    if isinstance(image, str) and image.startswith('data:image/jpeg;base64,') and len(image) < 400_000:
        from PIL import Image
        im = Image.open(io.BytesIO(base64.b64decode(image.split(',', 1)[1])))
        if im.format == 'JPEG' and max(im.size) <= 600: im.convert('RGB').save(R / 'versions' / f'{i}.jpg', quality=85)
    t = R / 'versions' / f'{i}.tmp'; t.write_text(json.dumps(v), encoding='utf-8'); os.replace(t, R / 'versions' / f'{i}.json'); _elague(R); return i


def liste(R):
    R = Path(R); return [{**{k: v[k] for k in ('id', 'nom', 'date', 'auto')}, 'image': f'/tetes/{R.name}/versions/{v["id"]}.jpg' if (R / 'versions' / f"{v['id']}.jpg").exists() else None} for v in _toutes(R)]


def _une(R, i):
    v = next((v for v in _toutes(R) if v['id'] == i), None)
    if not v: raise ValueError('version introuvable')
    return v


def remettre(R, i, etat=None, image=None):
    """remet la version i ; l'etat present est garde d'abord. Rend les reglages de l'ecran de cette version"""
    R = Path(R); v = _une(R, i); O = R / 'versions/objets'; manque = [h for h, _, _ in v['fichiers'].values() if not (O / h).exists()]
    if manque: raise ValueError('version incomplète : rien n’a été changé')
    garde = garder(R, 'Avant le retour en arrière', True, etat, image)
    if not (R / 'versions' / f'{i}.json').exists(): (R / 'versions' / f'{i}.json').write_text(json.dumps(v), encoding='utf-8')      # la plus vieille, retiree par le menage
    for h, _, _ in v['fichiers'].values():
        if not (O / h).exists(): raise ValueError('version incomplète : rien n’a été changé')
    try:
        for p in list(_fichiers(R)):
            if p.relative_to(R).as_posix() not in v['fichiers']: p.unlink()
        for rel, (h, m, t) in v['fichiers'].items():
            p = R / rel
            if p.exists() and (s := p.stat()).st_mtime_ns == m and s.st_size == t: continue
            p.parent.mkdir(parents=True, exist_ok=True); q = p.with_name(p.name + '.vtmp'); shutil.copyfile(O / h, q); os.utime(q, ns=(m, m)); os.replace(q, p)
    except OSError as e: raise ValueError(f'retour interrompu ({e}) : l’état d’avant est dans la version « Avant le retour en arrière »') from e
    shutil.rmtree(R / 'studio', ignore_errors=True)      # refait a l'ouverture : ses dates mentiraient
    return {**v['etat'], 'garde': garde}


def supprimer(R, i):
    R = Path(R); _une(R, i); (R / 'versions' / f'{i}.json').unlink(); (R / 'versions' / f'{i}.jpg').unlink(missing_ok=True); _elague(R)


if __name__ == '__main__':
    R = Path(sys.argv[1]); print(json.dumps(liste(R), ensure_ascii=False, indent=1))
