"""Studio 3D local : tete (maillage + splats) avec poignees de transformation, photos superposees dans leur camera, export.
usage : studio_serveur.py [port=8770]   (worker, -I)  puis http://127.0.0.1:8770/
Ecoute seulement 127.0.0.1. Lit les tetes de config.json["sortie"], three.js et Spark de <racine>/web3d (rien d'Internet).
GET  /                         page du studio (studio.html)
GET  /api/tetes                liste des tetes
GET  /api/tete/<nom>           prepare <tete>/studio/ (export sans transformation) puis decrit couches, vues photo, transformation
GET  /api/photo/<nom>/<vue>    photo de la vue (orientation EXIF appliquee, 2048 px max)
POST /api/export/<nom>         {formats, echelle, rotation_deg, translation_m, unite} -> export_tete.py dans <tete>/export/
"""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); import chemins as _ch; RAC = _ch.RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import shutil
import sys, io, json, math, subprocess, os, threading, zipfile, pickle, numpy as np
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import unquote
from PIL import Image, ImageOps

T = Path(__file__).parent; sys.path.append(str(T)); import acces; F = T.parent; WEB = Path((RAC + '/web3d'))
W = _ch.WORKER
SORTIE = Path(json.load(open(T / 'config.json', encoding='utf-8'))['sortie'] or _ch.SORTIE)
ENV = {**os.environ, 'TEMP': (RAC + r'\tmp'), 'TMP': (RAC + r'\tmp')}
VERROU = threading.Lock(); VERSION_S = int(Path(__file__).stat().st_mtime)      # l'interface verifie qu'elle parle au serveur a jour
EAU = threading.Lock()
nettoie = lambda n: ''.join(c for c in n if c.isalnum() or c in '-_')
TYPES = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json', '.wasm': 'application/wasm',
         '.glb': 'model/gltf-binary', '.png': 'image/png', '.jpg': 'image/jpeg', '.splat': 'application/octet-stream', '.ply': 'application/octet-stream',
         '.map': 'application/json', '.css': 'text/css'}


class Safe(pickle.Unpickler):
    def find_class(self, mod, name):
        if mod.split('.')[0] == 'numpy' or (mod, name) == ('_codecs', 'encode'): return super().find_class(mod, name)
        raise pickle.UnpicklingError(f'refuse : {mod}.{name}')


_z = zipfile.ZipFile((RAC + '/FLAME/zips/FLAME_masks.zip'))
MK = Safe(io.BytesIO(_z.read([n for n in _z.namelist() if n.endswith('.pkl')][0])), encoding='latin1').load()
unit = lambda x: x / max(np.linalg.norm(x), 1e-12)


def repere(Xc):
    """meme repere tete que export_tete.py : origine entre les yeux et la bouche, x droite, y haut, z avant"""
    c = lambda k: Xc[np.asarray(MK[k]).astype(int)].mean(0)
    le, re_, li = c('left_eyeball'), c('right_eyeball'), c('lips'); ex = unit(le - re_); up = (le + re_) / 2 - li; up = unit(up - ex * (up @ ex)); ez = np.cross(ex, up)
    if (c('nose') - (le + re_) / 2) @ ez < 0: ex, ez = -ex, -ez
    return ((le + re_) / 2 + li) / 2, np.stack([ex, up, ez], 1)


def est_seul(R):
    from splats_seuls import est_seul as f; return f(R)


class Incomplete(Exception):
    """tete sans les fichiers de la vue 3D : calcul interrompu, ou tete d'avant ces fichiers"""


def dossiers(nom):
    R = SORTIE / nom; raw = R / 'travail' / f'9F-bake-uv-{nom}-multi-20261216'
    if not (raw / 'forme.json').is_file(): raise Incomplete(f'« {nom} » n’a pas de vue 3D : tête trop ancienne ou calcul interrompu. Relance la création à l’étape Photos.')
    return R, raw, json.loads((raw / 'forme.json').read_text(encoding='utf-8')), json.loads((R / 'reglages.json').read_text(encoding='utf-8'))


def chemin_photo(rg, vue, nom=''):
    p = (rg.get('vues') or {}).get(vue)
    if p and Path(p).exists(): return Path(p)
    import hashlib                                  # tetes anciennes : on retrouve la photo par son nom, verifiee par l'empreinte de la vue (chemin|taille|date)
    for n in rg.get('photos', []):
        for c in [*(F / 'ui_photos' / nom).glob(n), *Path((RAC + '/TESTS/Input')).rglob(n)]:
            st = c.stat()
            if any('p' + hashlib.sha1(f'{x}|{st.st_size}|{st.st_mtime_ns}'.encode()).hexdigest()[:8] == vue for x in (str(c), c.as_posix())): return c
    return None


def tete(nom):
    from splats_seuls import scene
    if est_seul(SORTIE / nom): return scene(SORTIE / nom, nom)
    R, raw, fo, rg = dossiers(nom); pr = fo['principale']; st = R / 'studio'
    camr = raw / pr / 'cam_tete_repos.npz'
    with VERROU:
        src = [camr, *(R / 'corps').glob('tete_col.npz'), *(R / 'splats').glob('*.ply'), *(R / 'textures').glob('*.png')]
        a_jour = (st / f'{nom}.glb').exists() and (st / f'{nom}.glb').stat().st_mtime >= max(x.stat().st_mtime for x in src)
        if not a_jour:
            r = subprocess.run([W, '-I', str(T / 'export_tete.py'), str(R), nom, str(camr), json.dumps({'formats': ['glb', 'splat'], 'dossier': 'studio'})],
                               capture_output=True, text=True, env=ENV)
            if r.returncode: raise RuntimeError((r.stdout + r.stderr)[-600:])
    couches = [{'nom': 'maillage', 'type': 'glb', 'url': f'/tetes/{nom}/studio/{nom}.glb'}]
    for f, t in (('avatar_photo.splat', 'avatar photo'), ('tete_match.splat', 'splats MATCH'), ('tete_facelift.splat', 'splats FaceLift'), ('tete_hybride.splat', 'splats hybrides (peau, cheveux, non vu)'), ('tete_maillage.splat', 'peau sur maillage seule'), ('tete_sharp.splat', 'splats SHARP'), ('tete_sharp_multi.splat', 'splats SHARP toutes photos'), ('tete_sapiens.splat', 'splats Sapiens2'), ('tete_fusion.splat', 'splats fusion'), ('tete_net.splat', 'splats nets'), ('tete_corps.splat', 'tete et corps en splats'), ('comble_flame.splat', 'complement FLAME')):
        if (st / f).exists(): couches.append({'nom': t, 'type': 'splat', 'url': f'/tetes/{nom}/studio/{f}?{int((st / f).stat().st_mtime)}'})
    import nuage_libre; couches += nuage_libre.couches(R, nom)
    for k, t in (('mhr', 'MHR topology'), ('metahuman', 'MetaHuman topology')):
        g_ = R / 'topologie' / k / f'{k}.glb'
        if g_.exists():
            # Les anciennes conversions depuis les splats utilisaient le repère posé et non celui au repos.
            try:
                info = json.loads(g_.with_name('infos.json').read_text(encoding='utf-8'))
                if info.get('source') == 'splats' and not info.get('repere'):
                    pose = raw / pr / 'cam_tete.npz'
                    if max(pose.stat().st_mtime,camr.stat().st_mtime) > g_.stat().st_mtime:
                        t += ' (ancienne référence : reconvertir)'
                    else:
                        from topologie import deplace_glb
                        import shutil
                        corr = g_.with_name(k+'_aligne.glb')
                        if not corr.exists() or corr.stat().st_mtime < max(g_.stat().st_mtime,pose.stat().st_mtime,camr.stat().st_mtime):
                            with VERROU:
                                o,Q=repere(np.load(pose)['Xc'].astype(float)); r,A=repere(np.load(camr)['Xc'].astype(float))
                                tmp=corr.with_suffix('.tmp.glb'); shutil.copy2(g_,tmp); deplace_glb(tmp,(o-r)@A,A.T@Q); os.replace(tmp,corr)
                        g_=corr
                elif camr.stat().st_mtime > g_.stat().st_mtime:
                    t += ' (ancienne référence : reconvertir)'
            except (OSError,ValueError,KeyError,ImportError) as e:
                print(f'Topologie {k} : repère non vérifié ({e})',flush=True)
            couches.append({'nom': t, 'type': 'glb_brut', 'url': f'/tetes/{nom}/topologie/{k}/{g_.name}?{g_.stat().st_mtime_ns}'})
    for k, t in (('cornee', 'cornee (reflet)'), ('coin', 'coins de l oeil (caroncule)'), ('paupiere', 'bord interne des paupieres'), ('larme', 'film de larme'), ('sourcils', 'sourcils'), ('cils', 'cils')):
        g_ = R / 'cils' / f'{k}.glb'
        if g_.exists():
            couches.append({'nom': t, 'type': 'glb_brut', 'coche': True, 'reflet': k in ('cornee', 'larme'), 'url': f'/tetes/{nom}/cils/{k}.glb?{int(g_.stat().st_mtime)}'}); ij = g_.with_name('coin_iris.json')
            if k == 'coin' and ij.exists(): u_ = lambda n: f'/tetes/{nom}/cils/{n}?{int(ij.stat().st_mtime)}'; couches[-1]['iris'] = {'yeux': json.loads(ij.read_text(encoding='utf-8')), 'fond': u_('coin_fond.png'), 'left': u_('coin_iris_left.png'), 'right': u_('coin_iris_right.png')}
    cs = R / 'corps' / 'corps_specular_2k.png'
    if (R / 'corps' / 'corps.glb').exists() and (R / 'corps' / 'corps.npz').exists() and not cs.exists():      # corps d'avant : matiere de peau faite a l'ouverture, une fois
        with VERROU: rp = subprocess.run([W, '-I', '-X', 'utf8', str(T / 'corps_peau.py'), str(R / 'corps')], capture_output=True, text=True, encoding='utf-8', errors='replace', env=ENV)
        if rp.returncode: print('matiere du corps :', rp.stderr[-400:], flush=True)
    for k, t in (('corps', 'corps (sous-couche unie)'), ('bas', 'habit : bas'), ('haut', 'habit : haut'), ('chaussures', 'chaussures')):
        g_ = R / 'corps' / f'{k}.glb'
        if g_.exists(): couches.append({'nom': t, 'type': 'glb_brut', 'coche': True, 'corps': True, **({'specular': f'/tetes/{nom}/corps/{cs.name}?{int(cs.stat().st_mtime)}'} if k == 'corps' and cs.exists() else {}), 'url': f'/tetes/{nom}/corps/{k}.glb?{int(g_.stat().st_mtime)}'})
        if g_.exists() and k == 'corps' and (cu := g_.with_name('corps_couleur_base.png')).exists(): couches[-1]['textures'] = {'unie': f'/tetes/{nom}/corps/{cu.name}?{int(cu.stat().st_mtime)}'}
    pj = st / 'poils.json'; sp = [T / 'poils.py', camr, T / 'corps_zones.npz', *(R / 'corps').glob('corps.npz'), *(R / 'cheveux').glob('meches.json')]      # vrais poils : refaits si la forme, le corps ou les cheveux changent
    if not pj.exists() or pj.stat().st_mtime < max(x.stat().st_mtime for x in sp if x.exists()):
        with VERROU: rp = subprocess.run([W, '-I', '-X', 'utf8', str(T / 'poils.py'), str(R), str(camr)], capture_output=True, text=True, encoding='utf-8', errors='replace', env=ENV)
        if rp.returncode: pj.unlink(missing_ok=True); print('poils :', rp.stderr[-400:], flush=True)
    g_ = R / 'cheveux' / 'meches.glb'
    if g_.exists():
        import coiffure
        mj_ = json.loads((R / 'cheveux' / 'meches.json').read_text()); couches.append({**coiffure.lire(R), 'points': mj_['points'], 'couleur': mj_['couleur'], 'nom': 'cheveux en meches', 'type': 'glb_brut', 'meches': True, 'coche': True, 'url': f'/tetes/{nom}/cheveux/meches.glb?{int(g_.stat().st_mtime)}'})
    if (R / 'gnm' / 'gnm.glb').exists():
        # GNM a sa propre caméra ; il doit être recalé sur le même FLAME de référence que MHR/MetaHuman.
        try:
            from gnm_repere import prepare
            with VERROU: g_ = prepare(R,camr)
            couches.append({'nom': 'GNM (Google), texture des photos', 'type': 'glb_brut', 'url': f'/tetes/{nom}/gnm/{g_.name}?{g_.stat().st_mtime_ns}'})
        except (OSError,ValueError,KeyError,ImportError) as e:
            print(f'GNM non aligné : {e}',flush=True)
            couches.append({'nom': 'GNM brut (alignement indisponible)', 'type': 'glb_brut', 'url': f'/tetes/{nom}/gnm/gnm.glb'})

    sv = st / 'sapiens_visu.json'; srcs = [raw / v / 'sapiens_raw_0.npz' for v in fo['vues'] if (raw / v / 'sapiens_raw_0.npz').exists()]
    if srcs and (not sv.exists() or sv.stat().st_mtime < max(x.stat().st_mtime for x in srcs)):
        with VERROU: subprocess.run([W, '-I', '-X', 'utf8', str(T / 'sapiens_visu.py'), str(R)], capture_output=True, env=ENV)
    sapiens = json.loads(sv.read_text(encoding='utf-8'))['planches'] if sv.exists() else []
    if (st / 'sapiens_brut.splat').exists(): couches.append({'nom': 'Sapiens2 brut (photo principale, sans calage)', 'type': 'splat', 'url': f'/tetes/{nom}/studio/sapiens_brut.splat'})
    ej = st / 'expressions.json'; se = [T / 'expressions.py', T / 'formes.py', R / 'fondu.json', *R.glob('travail/9F-maps-*/*/pixel3dmm.npz'), T / 'sapiens_forme.py', T / 'zones.py', st / f'{nom}.glb', camr, *(R / 'cils').glob('*.glb')]      # curseurs d'expression ; un echec n'empeche pas d'ouvrir la tete
    if not ej.exists() or ej.stat().st_mtime < max(x.stat().st_mtime for x in se if x.exists()):
        with VERROU: re_ = subprocess.run([W, '-I', '-X', 'utf8', str(T / 'expressions.py'), str(R)], capture_output=True, text=True, encoding='utf-8', env=ENV)
        if re_.returncode: ej.unlink(missing_ok=True); print('expressions :', re_.stderr[-400:], flush=True)
    expr = {**json.loads(ej.read_text(encoding='utf-8')), 'url': f'/tetes/{nom}/studio/expressions.bin?{int(ej.stat().st_mtime)}'} if ej.exists() else None
    if expr and (st / 'bouche.glb').exists(): couches.append({'nom': 'interieur de la bouche', 'type': 'glb_brut', 'coche': True, 'bouche': True, 'url': f'/tetes/{nom}/studio/bouche.glb?{int(ej.stat().st_mtime)}'})
    vues = []
    for v in fo['vues']:
        cf = raw / v / 'cam_tete_repos.npz'; ph = chemin_photo(rg, v, nom)
        if not cf.exists(): continue
        d = np.load(cf); K = d['K'].astype(float); o0, R0 = repere(d['Xc'].astype(np.float64))
        # camera OpenCV (x droite, y bas, z avant) -> repere tete ; three.js : y haut, regarde vers -z
        pos = (-o0) @ R0; ax = np.stack([R0[0], -R0[1], -R0[2]], 1)          # colonnes = axes x, y, z de la camera three.js dans le repere tete
        if ph:
            im = ImageOps.exif_transpose(Image.open(ph)); w_, h_ = im.size
        else:
            w_, h_ = int(round(2 * K[0, 2] + 1)), int(round(2 * K[1, 2] + 1))
        vues.append({'vue': v, 'photo': ph.name if ph else None, 'url': f'/api/photo/{nom}/{v}' if ph else None, 'principale': v == pr,
                     'K': K.tolist(), 'taille': [w_, h_], 'centre': [float(K[0, 0] * o0[0] / o0[2] + K[0, 2]), float(K[1, 1] * o0[1] / o0[2] + K[1, 2])], 'position': pos.tolist(), 'axes': ax.tolist()})
    # Centre du volume crânien dans le repère anatomique commun ; x=0 verrouille le plan sagittal.
    Xref = np.load(camr)['Xc'].astype(float); oc,Qc = repere(Xref)
    ids = np.unique(np.concatenate([np.asarray(MK[k],int) for k in ('scalp','face') if k in MK])) if any(k in MK for k in ('scalp','face')) else np.arange(len(Xref))
    pmin,pmax = np.percentile((Xref[ids]-oc)@Qc,[1,99],axis=0); pivot = (pmin+pmax)/2; pivot[0]=0
    tr = {'echelle': rg.get('echelle', [1, 1, 1]), 'rotation_deg': rg.get('rotation_deg', [0, 0, 0]), 'translation_m': rg.get('translation_m', [0, 0, 0]),
          'unite': rg.get('unite', 'm'), 'formats': rg.get('export') or ['glb']}
    maps = {}
    with VERROU:                                                        # maps du rendu : texture photo (unlit), speculaire et SSS (PBR)
        tx = R / 'textures'; ph_ = st / f'{nom}_photo.png'
        al_ = st / f'{nom}_albedo.png'                                   # albedo comble (celui du glb)
        if al_.exists() and (not ph_.exists() or ph_.stat().st_mtime < max(al_.stat().st_mtime, (T / 'texture_photo.py').stat().st_mtime)):
            mv_ = pr                                                     # la photo principale de forme : celle que le controle et la camera par defaut comparent
            subprocess.run([W, '-I', str(T / 'texture_photo.py'), str(raw), str(al_), str(ph_), mv_], capture_output=True, env=ENV)
        if ph_.exists(): maps['photo'] = f'/tetes/{nom}/studio/{ph_.name}'
        import textures_choix; maps['choix'] = textures_choix.possibles(R); maps['calques'] = textures_choix.lire_calques(R); import matieres; maps['perso'] = {k: f'/tetes/{nom}/textures/perso/{p.name}?{p.stat().st_mtime_ns}' for k, p in matieres.presentes(R).items()}; maps['minis'] = {'albedo': (st / f'{nom}_albedo.png').as_posix(), 'photo': (st / f'{nom}_photo.png').as_posix(), **{c['cle']: (R / 'textures/choix' / f"{c['cle']}.png").as_posix() for c in maps['choix'] if c['url']}}      # autres textures de peau, au choix
        for k in ('specular', 'sss'):
            if (tx / f'{k}.png').exists():
                d_ = st / f'{nom}_{k}.png'
                if not d_.exists() or d_.stat().st_mtime < (tx / f'{k}.png').stat().st_mtime: shutil.copy(tx / f'{k}.png', d_)
                maps[k] = f'/tetes/{nom}/studio/{d_.name}'
    lj, la = st / 'lumieres.json', st / f'{nom}_albedo.png'                 # lumiere de chaque photo, lue sur la texture affichee ; un echec n'empeche pas d'ouvrir la tete
    if la.exists() and (not lj.exists() or lj.stat().st_mtime < la.stat().st_mtime) and all((raw / v / 'classes.png').exists() for v in fo['vues']):
        with VERROU: rl = subprocess.run([(RAC + '/Face3D/venv-p3d/Scripts/python.exe'), '-X', 'utf8', str(T / 'lumiere_photos.py'), str(R)], capture_output=True, text=True, encoding='utf-8', errors='replace', env=ENV)
        if rl.returncode: lj.unlink(missing_ok=True); print('lumiere des photos :', rl.stderr[-400:], flush=True)
    lumieres = json.loads(lj.read_text(encoding='utf-8')) if lj.exists() else None
    try: from regard import regards; reg_ = regards(raw, fo['vues'])
    except Exception as e: reg_ = {}; print('regard :', repr(e)[:200], flush=True)
    liste = []                                                          # toutes les maps produites, par dossier
    for grp, d in (('textures', R / 'textures'), ('studio (rendu)', st), ('export', R / 'export'), ('cils', R / 'cils'), ('corps et habits', R / 'corps')):
        if not d.exists(): continue
        fs = []
        for f in sorted(d.iterdir()):
            if not f.is_file() or f.suffix.lower() not in ('.png', '.jpg', '.jpeg', '.exr', '.tif', '.tiff'): continue
            try:
                with Image.open(f) as im_: info = f'{im_.size[0]}x{im_.size[1]} {im_.mode}'
            except Exception: info = ''
            info += f', {f.stat().st_size / 1e6:.1f} Mo'
            fs.append({'nom': f.name, 'info': info, 'image': f.suffix.lower() in ('.png', '.jpg', '.jpeg'), 'url': f'/tetes/{nom}/{d.name}/{f.name}'})
        if fs: liste.append({'groupe': grp, 'fichiers': fs})
    return {'poils': {**json.loads(pj.read_text()), 'url': f'/tetes/{nom}/studio/poils.bin?{int(pj.stat().st_mtime)}'} if pj.exists() else None, 'corps': json.loads((R / 'corps' / 'corps.json').read_text()) if (R / 'corps' / 'corps.json').exists() else None, 'nom': nom, 'couches': couches, 'expressions': expr, 'maps': maps, 'lumieres': lumieres, 'regards': reg_, 'liste_maps': liste, 'sapiens': sapiens, 'vues': vues, 'transformation': tr, 'pivot_correction': pivot.tolist(),
            'note': '' if any(v['url'] for v in vues) else "chemins des photos inconnus pour cette tete (refaire la tete une fois pour les enregistrer)"}


def photo(nom, vue):
    _, _, _, rg = dossiers(nom); p = chemin_photo(rg, vue, nom)
    if not p: return None
    im = ImageOps.exif_transpose(Image.open(p)).convert('RGB'); im.thumbnail((2048, 2048)); b = io.BytesIO(); im.save(b, 'JPEG', quality=90); return b.getvalue()


def exporter(nom, j):
    R, raw, fo, _ = dossiers(nom); camr = raw / fo['principale'] / 'cam_tete_repos.npz'
    rg = {'formats': [f for f in j.get('formats', ['glb']) if f in ('obj', 'ply', 'glb', 'usda', 'splats_ply', 'splat')] or ['glb'],
          'echelle': [float(x) for x in j.get('echelle', [1, 1, 1])], 'rotation_deg': [float(x) for x in j.get('rotation_deg', [0, 0, 0])],
          'translation_m': [float(x) for x in j.get('translation_m', [0, 0, 0])], 'unite': 'cm' if j.get('unite') == 'cm' else 'm'}
    import textures_choix, splats_choix; rg['peau'] = j.get('peau') if j.get('peau') in ('photo', 'unie', 'calques', *textures_choix.METHODES) else 'albedo'
    tn = j.get('teint') or {}; rg['teint'] = {k: min(1., max(-1., float(tn.get(k) or 0))) for k in ('rougeur', 'bronzage') if math.isfinite(float(tn.get(k) or 0))}
    cp = j.get('corps_peau') or {}; rg['corps_peau'] = {'peau': 'unie' if cp.get('peau') == 'unie' else 'detail', **{k: [float(x) for x in cp[k]][:3] for k in ('pres', 'loin') if isinstance(cp.get(k), list)}}
    import matieres; rg['matieres'] = matieres.valide(j.get('matieres'))
    pq = j.get('poils') or {}; rg['poils'] = {k: min(1., max(0., float(pq.get(k) or 0))) for k in ('visage', 'bras', 'jambes') if math.isfinite(float(pq.get(k) or 0))}
    if isinstance(j.get('maps'), list): rg['maps'] = [k for k in ('normal', 'roughness', 'specular', 'sss') if k in j['maps']]
    f_ = splats_choix.METHODES[j['splats']][1] if j.get('splats') in splats_choix.METHODES else [splats_choix.moteurs.POSES[j['splats']][0]] if j.get('splats') in splats_choix.moteurs.POSES else None
    if f_: rg['splats'] = f_
    ej = R / 'studio' / 'expressions.json'; noms = {m['nom'] for m in json.loads(ej.read_text(encoding='utf-8'))['morphs']} if ej.exists() else set(); from zones import borne; rg['expression'] = {k: borne(k, float(v)) for k, v in (j.get('expression') or {}).items() if k in noms and math.isfinite(float(v)) and float(v)}
    if not all(map(math.isfinite, rg['echelle'] + rg['rotation_deg'] + rg['translation_m'])): raise ValueError('valeurs non finies')
    with VERROU:
        r = subprocess.run([W, '-I', str(T / 'export_tete.py'), str(R), nom, str(camr), json.dumps(rg)], capture_output=True, text=True, env=ENV)
    (R / 'export' / 'transformation_studio.json').write_text(json.dumps(rg, indent=1), encoding='utf-8')
    return {'ok': r.returncode == 0, 'sortie': (r.stdout + r.stderr).strip()[-800:], 'dossier': str(R / 'export')}


def dans(base, rel):
    p = (base / rel).resolve()
    return p if p.is_file() and p.is_relative_to(base.resolve()) else None


class H(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'; timeout = 30
    def log_message(self, *a): pass

    def finish(self):                                # fermeture douce : sinon Windows coupe (RST) la fin des gros fichiers
        super().finish()
        try:
            import socket as _s
            self.connection.shutdown(_s.SHUT_WR); self.connection.settimeout(10)
            while self.connection.recv(65536): pass
        except OSError: pass

    def envoie(self, code, corps, type_='application/json'):
        if isinstance(corps, (dict, list)): corps = json.dumps(corps, ensure_ascii=False).encode()
        elif isinstance(corps, str): corps = corps.encode()
        self.send_response(code); self.send_header('Content-Type', type_); self.send_header('Content-Length', str(len(corps)))
        self.send_header('Cache-Control', 'no-store'); self.end_headers()
        v = memoryview(corps)                       # le socket peut n'ecrire qu'une partie : on boucle jusqu'au bout
        while v: n = self.wfile.write(v[:1 << 20]); v = v[n:] if n else v[1 << 20:]
        self.wfile.flush()

    def local(self): return acces.local(self.server.server_address[1], self.headers)

    def do_GET(self):
        if not self.local(): return self.envoie(403, {'erreur': 'acces local seulement'})
        u = unquote(self.path.split('?')[0]); s = u.strip('/').split('/')
        try:
            if u in ('/', '/studio.html'): return self.envoie(200, (T / 'studio.html').read_bytes(), TYPES['.html'])
            if u in ('/teint_yeux.png', '/grain_peau.png', '/grain_couleur.png') and not (T / u[1:]).is_file(): return self.envoie(404, b'', 'image/png')      # cartes facultatives, hors depot
            if u in ('/teint_lut.bin', '/teint_yeux.png', '/grain_peau.png', '/grain_couleur.png'): return self.envoie(200, (T / u[1:]).read_bytes(), 'image/png' if u.endswith('png') else 'application/octet-stream')
            if u == '/eau.png':
                with EAU:
                    if not (T / 'eau.png').is_file(): import eau; eau.fabrique()
                return self.envoie(200, (T / 'eau.png').read_bytes(), 'image/png')
            if u == '/pbr_webgpu.html': return self.envoie(200, (T / u[1:]).read_bytes(), TYPES['.html'])
            if u in ('/calques.js', '/comparer.js', '/zones3d.js', '/teint.js', '/matieres.js', '/division.js', '/poils.js', '/eclairages.js', '/peau_geo.js', '/fusion.js'): return self.envoie(200, (T / u[1:]).read_bytes(), 'text/javascript')
            if u == '/api/version': return self.envoie(200, {'version': VERSION_S})
            if s[:2] == ['api', 'fichiers'] and len(s) == 3:
                d_ = SORTIE / nettoie(s[2]) / 'export'; ab = d_.parent / 'cheveux' / 'cheveux.abc'; l_ = [f for f in sorted(d_.iterdir()) if f.is_file() and f.name != 'transformation_studio.json'] if d_.exists() else []; return self.envoie(200, [{'nom': f.name, 'mo': round(f.stat().st_size / 1e6, 1), 'url': f'/tetes/{nettoie(s[2])}/{f.parent.name}/{f.name}'} for f in l_ + ([ab] if ab.exists() else [])])
            if u == '/api/tetes': return self.envoie(200, sorted(p.name for p in SORTIE.iterdir() if (p / 'reglages.json').exists() and ((p / 'travail').exists() or est_seul(p))))
            if s[:2] == ['api', 'tete'] and len(s) == 3: return self.envoie(200, tete(s[2]))
            if s[:2] == ['api', 'photo'] and len(s) == 4:
                b = photo(s[2], s[3]); return self.envoie(200, b, 'image/jpeg') if b else self.envoie(404, {'erreur': 'photo introuvable'})
            if s[0] == 'web3d': p = dans(WEB, '/'.join(s[1:]))
            elif s[0] == 'tetes' and len(s) >= 3 and s[2] in ('studio', 'export', 'textures', 'gnm', 'cils', 'cheveux', 'corps') or s[0] == 'tetes' and len(s) in (4, 7) and s[2] == 'splats' and s[-1].endswith(('.ply', '.splat')) or s[0] == 'tetes' and len(s) == 4 and s[2] == 'versions' and s[3].endswith('.jpg'): p = dans(SORTIE, '/'.join(s[1:]))
            else: p = None
            if not p: return self.envoie(404, {'erreur': 'introuvable'})
            return self.envoie(200, p.read_bytes(), TYPES.get(p.suffix.lower(), 'application/octet-stream'))
        except Incomplete as e:
            return self.envoie(400, {'erreur': str(e)})
        except Exception as e:
            return self.envoie(500, {'erreur': f'{type(e).__name__}: {e}'})

    def do_POST(self):
        if not self.local(): self.close_connection = True; return self.envoie(403, {'erreur': 'refuse'})
        s = unquote(self.path).strip('/').split('/')
        try:
            if s[:2] == ['api', 'export'] and len(s) == 3:
                n = int(self.headers.get('Content-Length', 0)); j = json.loads(self.rfile.read(min(n, 100000)) or b'{}')
                return self.envoie(200, exporter(s[2], j))
            self.envoie(404, {'erreur': 'introuvable'})
        except Exception as e:
            self.envoie(500, {'erreur': f'{type(e).__name__}: {e}'})


if __name__ == '__main__':
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8770
    print(f'studio : http://127.0.0.1:{port}/', flush=True)
    class Serveur(ThreadingHTTPServer):
        request_queue_size = 128; daemon_threads = True          # file d'attente courte = connexions coupees (Windows) quand le navigateur charge en parallele
    Serveur(('127.0.0.1', port), H).serve_forever()
