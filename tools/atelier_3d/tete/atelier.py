"""Atelier 3D : l'interface HTML de l'outil (maquette v2). usage : atelier.bat, ou atelier.py [port=8780]  (worker, -I)  puis http://127.0.0.1:8780/
Reprend le studio 3D (studio_serveur.py) et ajoute : photos deposees, generation par tete.py, journal, controle, export MetaHuman. 127.0.0.1 seulement, rien d'Internet.
GET  /api/personnes                  tetes finies, plus recente d'abord        GET /api/personne/<nom>   photos et reglages d'une tete
GET  /api/etat?depuis=n              calcul en cours, lignes du journal        GET /api/journal/<nom>    GET /api/vignette?chemin=
POST /api/depot/<nom>/<fichier>      photo (octets bruts)                      POST /api/chemins {texte}
POST /api/generer {nom, photos, options}   POST /api/arreter   POST /api/controle/<nom> {photo}   POST /api/metahuman/<nom>"""
import sys, io, json, os, re, shutil, signal, subprocess, tempfile, threading, time
from pathlib import Path
from urllib.parse import unquote, urlparse, parse_qs
from PIL import Image, ImageOps
T = Path(__file__).parent; sys.path.insert(0, str(T))
import studio_serveur as S, coiffure, yeux_choix, textures_choix, splats_choix, moteurs, mesures, banc, verif, gestion, erreurs, memoire, formes, versions, diagnostic, installe, splats_seuls, anny_corps
import chemins, conversion_mhc, topologie, analyse, deja, nuage_libre
from focale_exif import focale as f_exif, optique, en_pixels, en_mm, taille_orientee, DIAG, crop_centre
import agrandir, comfy_local, orbite360, photos_outils, pile, file_calcul

PHOTOS = Path(S._ch.PHOTOS); IMG = {'.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tif', '.tiff'}; CFG = json.loads((T / 'config.json').read_text(encoding='utf-8'))
# seuls reglages que la page peut changer : le reste vient de config.json
CLES = {**{k: bool for k in ('mediane', 'peau', 'sr_photos', 'freeuv', 'corps', 'corps_echelle', 'cils', 'sourcils', 'humide', 'cornee', 'paupieres', 'levres', 'groom', 'cheveux', 'sharp', 'splats_sapiens', 'combler', 'nez_forme', 'nez_dos', 'visage_contour', 'menton', 'levres_forme', 'pli_paupiere', 'nez_peau', 'peau_yeux', 'peau_visage', 'peau_commune', 'grain', 'meches', 'pores')},
        **{k: float for k in ('relief', 'kandinsky', 'coque_cheveux_mm')}, 'forme': ('gnm', 'p3d', 'aucune'), 'splats_moteur': splats_choix.A_LA_CREATION, 'splats_plus': list, 'mesh_plus': list, 'splats_reglages': dict, 'corps_moteur': ('sam3d', 'gnm', 'anny'), **{k: float for k in anny_corps.CURSEURS}, 'texture': ('1024', '2048', '4096', '8192', '16384', 'auto'), 'couleur_photos': ('non', 'peau', 'hvd', 'hvd+peau')}
COUL = {'temperature': (3000, 10000), 'dominante': (0, 1), 'saturation': (0, 2), 'exposition': (-2, 2), 'teinte': (-100, 100), 'gamma': (.5, 2)}
EXTERNE = {'p': None, 'nom': None, 'moteur': None, 'lignes': [], 'fini': True, 'code': None, 'debut': 0, 'arret': False}   # moteur externe en cours (des heures possibles)
TACHE = {'p': None, 'nom': None, 'lignes': [], 'fini': True, 'code': None, 'debut': 0}; VT = threading.Lock(); VC = threading.Lock()


def nom_ok(n):
    n = S.nettoie(str(n or '').strip())
    if not n: raise ValueError('nom vide')
    return n[:60]


def une_photo(c):
    p = Path(str(c).strip().strip('"')).resolve()
    if p.suffix.lower() not in IMG or not p.is_file(): raise ValueError(f'photo introuvable : {c}')
    return p


def decrit(p, role='Tête', focale='auto'):
    try: q, msg = f_exif(p)
    except Exception: q, msg = None, 'EXIF illisible'
    with Image.open(p) as im: l, h = ImageOps.exif_transpose(im).size
    try: o = optique(p)
    except Exception: o = None
    v = photos_outils.version(p); c = Path(v['origine']).with_suffix('.crop.json'); crop = None
    if c.is_file():
        try: crop = json.loads(c.read_text(encoding='utf-8'))
        except (OSError,ValueError): pass
    if crop and q: o = {**(o or {}), 'f35': q['f35']}
    return {'chemin': p.as_posix(), 'nom': p.name, 'taille': [l, h], 'crop': crop, 'exif': bool(q), 'exif_note': '' if q else msg, 'optique': o, **v, 'role': role, 'focale': en_mm(focale, (l, h))}


def options(rg):
    o = {k: rg.get(k, CFG.get(k, True if t is bool else '' if t is list else 0)) for k, t in CLES.items()}; o['texture'] = str(o['texture']); o['splats_moteur'] = rg.get('splats_moteur') or ('avatar' if rg.get('avatar_photo') else 'non'); o['splats_moteur'] = 'sharp_natif' if o['splats_moteur'] == 'sharp' else o['splats_moteur']; o['splats_plus'] = ','.join('sharp_natif' if m == 'sharp' else m for m in str(o.get('splats_plus') or '').split(',')); o['couleur'] = {k: v for k, v in (rg.get('couleur') or {}).items() if k in COUL}; return o


def juge_auto(R):
    """dernier reglage automatique, s'il a ete fait sur la forme actuelle"""
    try: j = next(R.glob('travail/9F-bake-uv-*/juge_auto.json')); return json.loads(j.read_text(encoding='utf-8')) if j.stat().st_mtime >= (j.parent / 'forme.json').stat().st_mtime else None
    except (StopIteration, OSError, ValueError): return None


def decrit_topologie(R):
    """par topologie : ce qui manque pour la faire, et le dernier resultat"""
    S_ = {}
    for t, n in topologie.NOMS.items():
        D = R / 'topologie' / t; F = topologie.fichiers(D, t); d = {'nom': n, 'manque': topologie.manque(t), 'fichiers': [{'nom': p.name, 'mo': round(p.stat().st_size / 1e6, 1), 'url': f'/tetes/{R.name}/topologie/{t}/{p.name}?{int(p.stat().st_mtime)}'} for p in F.values()]}
        if F:
            try: d['infos'] = json.loads(F['infos'].read_text(encoding='utf-8'))
            except (OSError, ValueError): d['infos'] = {}
        S_[t] = d
    return S_


def lit_conversion(R):
    try: return json.loads((R / 'conversion' / 'reglages.json').read_text(encoding='utf-8'))
    except (OSError, ValueError): return {}


def convertit(nom, j):
    """etape Conversion : la personne vers la topologie Anny (conversion_anny.py)"""
    R = S.SORTIE / nom_ok(nom); C = R / 'conversion'; C.mkdir(parents=True, exist_ok=True); cf = C / 'reglages.json'
    rig = j.get('rig') or 'anny'
    if rig not in anny_corps.RIGS: raise ValueError(f'squelette inconnu : {rig}')
    cf.write_text(json.dumps({**anny_corps.reglages(j.get('valeurs')), 'rig': rig, 'expression': j.get('expression') or {}}), encoding='utf-8')
    r = subprocess.run([S.W, '-I', '-X', 'utf8', str(T / 'conversion_anny.py'), str(R), str(cf)], capture_output=True, text=True, encoding='utf-8', errors='replace', env=S.ENV)
    L = [C / f for f in ('personne_anny.zip', 'personne_anny.glb', 'personne_anny.obj', 'albedo.png', 'conversion.json', 'mhc_corps.glb', 'mhc_tete.glb', 'mhc_tete_albedo.png', 'mhc_corps.obj', 'mhc_tete.obj')]
    return {'ok': not r.returncode, 'sortie': (r.stdout + r.stderr).strip()[-400:], 'fichiers': [{'nom': f.name, 'mo': round(f.stat().st_size / 1e6, 1), 'url': f'/tetes/{R.name}/conversion/{f.name}'} for f in L if f.exists()] if not r.returncode else []}


def personne(nom):
    R = S.SORTIE / nom; rg = json.loads((R / 'reglages.json').read_text(encoding='utf-8')); ph, vus = [], set(); fx = {str(k).lower(): str(v) for k, v in (rg.get('focales') or {}).items()}; pr = None
    try: pr = json.loads((R / 'travail' / f'9F-bake-uv-{nom}-multi-20261216' / 'forme.json').read_text(encoding='utf-8'))['principale']
    except (OSError, KeyError, ValueError): pr = rg.get('principale')
    corps = {Path(c).resolve() for c in rg.get('photos_corps') or []}
    for v in rg.get('vues') or {}:
        c = S.chemin_photo(rg, v, nom)
        if c: c = c.resolve(); vus.add(c); ph.append({**decrit(c, 'Tête + corps' if c in corps else 'Tête', fx.get(c.name.lower(), 'auto')), 'principale': v == pr, 'vue': v, 'focale_calculee_px': (rg.get('focales_px') or {}).get(c.name)})
    ph += [decrit(c, 'Corps') for c in corps if c not in vus and c.is_file()]
    return {'nom': nom, 'seul': rg.get('forme') == 'aucune', 'photos': ph, 'options': options(rg), 'corps': (R / 'corps' / 'corps.glb').exists(), 'anny_pret': anny_corps.pret(), 'conversion': lit_conversion(R), 'conversion_prete': (R / 'conversion' / 'personne_anny.glb').exists(), 'topologie': decrit_topologie(R), 'mhc': {'dossier': str(conversion_mhc.dossier()), 'gabarits': [f.name for f in conversion_mhc.fichiers()]}, 'cheveux': (R / 'cheveux' / 'meches.glb').exists(), 'splats': any((R / 'splats').glob('*.splat')) if (R / 'splats').exists() else False,
            'avatar': (R / 'splats' / 'avatar_photo.ply').exists(), 'methodes_splats': splats_choix.etat(R), 'ressemblance': splats_choix.notes(R), 'moteurs_externes': moteurs.externes(R), 'mesures': mesures.etat(R), 'banc': banc.dernier(R), 'fondu': formes.fondu(R), 'juge_auto': juge_auto(R), 'versions': versions.liste(R), 'p3d': any(R.glob('travail/9F-maps-*/*/pixel3dmm.npz')), 'controle_yeux': f'/tetes/{nom}/controle/controle_yeux.jpg' if (R / 'controle/controle_yeux.jpg').exists() else None}


FORCES = {'meches': .05, 'pores': .7}


def valide(j):
    """options de la page -> config de tete.py ; tout ce qui n'est pas dans la liste est refuse"""
    o = {}
    for k, v in (j or {}).items():
        if k == 'couleur': o[k] = {a: min(max(float(b), COUL[a][0]), COUL[a][1]) for a, b in v.items() if a in COUL and float(b) != {'temperature': 6500, 'saturation': 1, 'gamma': 1}.get(a, 0)}
        elif k not in CLES: raise ValueError(f'reglage inconnu : {k}')
        elif k == 'splats_plus': o[k] = ','.join(m for m in splats_choix.A_LA_CREATION[1:] if m in str(v).split(','))
        elif k == 'mesh_plus': o[k] = ','.join(splats_choix.mesh_demandes({k: v}))
        elif k == 'splats_reglages': o[k] = splats_choix.reglages_creation(v or {})
        elif k in FORCES: o[k] = FORCES[k] if v else 0.      # oui ou non dans l'interface, une force dans tete.py
        elif CLES[k] is bool: o[k] = bool(v)
        elif k in anny_corps.CURSEURS: o[k] = min(max(float(v), anny_corps.CURSEURS[k][1]), anny_corps.CURSEURS[k][2])
        elif CLES[k] is float: o[k] = min(max(float(v), 0.), 20. if k == 'coque_cheveux_mm' else 2.)
        elif str(v) in CLES[k]: o[k] = int(v) if k == 'texture' and v != 'auto' else str(v)
        else: raise ValueError(f'valeur refusee pour {k}')
    return o


def generer(j):
    nom = nom_ok(j.get('nom')); L = [(une_photo(p['chemin']), p) for p in j.get('photos', [])]; tete_ = [(p, d) for p, d in L if d.get('role') in ('Tête', 'Tête + corps')]; corps = [p for p, d in L if d.get('role') in ('Corps', 'Tête + corps')]
    if not tete_: raise ValueError('il faut au moins une photo avec le rôle Tête')
    o = valide(j.get('options'))
    if o.get('forme') == 'aucune': o.pop('mesh_plus', None)
    else: o.update(splats_moteur='non', splats_plus='', sharp=False, splats_sapiens=False, combler=False, gnm=o.get('forme','gnm') == 'gnm')
    seul = o.get('forme') == 'aucune'
    multiple = j.get('multiple') is True
    if not multiple and not seul: o.update(mesh_plus='', corps=False, groom=False)
    voulus = splats_choix.demandes(o)
    if not multiple and len(voulus) > 1: raise ValueError('Active Génération multiple pour sélectionner plusieurs moteurs.')
    if seul and not voulus: raise ValueError('Sans maillage, choisis au moins un moteur de splats.')
    maillage_existe = (S.SORTIE / nom / 'textures' / 'albedo.png').exists()
    if seul and not maillage_existe and any(m in splats_choix.AVEC_MAILLAGE for m in voulus): raise ValueError('Hybride a besoin du maillage : décoche-le, ou choisis un mesh.')
    leger = seul and not splats_choix.mesh_demandes(o) and all(m in splats_seuls.SEULS for m in voulus)          # une photo suffit : ni camera, ni Sapiens2
    focales = {}
    for p, x in tete_:
        f = str(x.get('focale') or 'auto').strip().lower()
        if p.name.lower() in focales: raise ValueError(f'photos de tête de même nom : {p.name} ; renomme-les avant de calculer')
        if f == 'exif':
            info, msg = f_exif(p)
            if info is None: raise ValueError(f'{p.name} : {msg}')
        elif f != 'auto':
            en_pixels(f, taille_orientee(p))
        focales[p.name.lower()] = f
    if not seul and o.get('mediane') and len(tete_) < 3: raise ValueError('la médiane demande au moins 3 photos')
    for m in [*voulus, *splats_choix.mesh_demandes(o)]:
        if moteurs.MOTEURS[m]['externe'] and moteurs.manque(m): raise ValueError(f"{moteurs.MOTEURS[m]['nom']} n’est pas installé")
    if seul and maillage_existe:
        if not TACHE['fini'] or not EXTERNE['fini']: raise ValueError('un calcul est déjà en cours')
        R = S.SORTIE / nom
        actuel = personne(nom)
        avant = {Path(x['chemin']).resolve(): x for x in actuel['photos'] if x['role'].startswith('Tête')}
        if voulus != ['sharp_natif'] and (set(avant) != {p for p, _ in tete_} or any(bool(x.get('principale')) != bool(avant[p].get('principale')) for p, x in tete_)):
            raise ValueError('Les photos ou la principale ont changé : recalcule le mesh ou crée une autre personne.')
        changements = any(str(x.get('focale') or 'auto') != str(avant.get(p,{}).get('focale') or 'auto') for p, x in tete_)
        if changements and any(not moteurs.MOTEURS[m]['externe'] for m in voulus):
            raise ValueError('Les focales ont changé : seules les splats SHARP natifs peuvent être recalculés sans modifier la caméra du mesh.')
        if 'sharp_natif' in voulus:
            pr = next((p for p, x in tete_ if x.get('principale')), tete_[0][0])
            o.setdefault('splats_reglages', {}).setdefault('sharp_natif', {}).update(focale=focales[pr.name.lower()], photo_source=pr.as_posix())
        pile.abrite(R)
        return en_fond(nom, 'splats_selection', [str(T / 'splats_selection.py'), str(R), json.dumps(o, ensure_ascii=False)]) | {'nom': nom, 'externe': True, 'moteurs': voulus}
    if (S.SORTIE / nom / 'reglages.json').exists() and not j.get('remplacer'): return {'existe': True}
    if not TACHE['fini']: raise ValueError(f"un calcul est déjà en cours ({TACHE['nom']})")
    if not EXTERNE['fini']: raise ValueError(f"un moteur externe tourne ({EXTERNE['moteur']}), attends sa fin ou arrête-le")
    pile.abrite(S.SORTIE / nom)
    if (S.SORTIE / nom / 'reglages.json').exists():                       # jamais de recalcul sans pouvoir revenir en arriere
        with VC: versions.garder(S.SORTIE / nom, 'Avant le recalcul', True, j.get('etat'), j.get('image'))
    d = PHOTOS / nom; d.mkdir(parents=True, exist_ok=True); cf = d / 'config_atelier.json'; cf.write_text(json.dumps({**o, 'focales': focales}, indent=1, ensure_ascii=False), encoding='utf-8')
    (d / 'photos.json').write_text(json.dumps([{'chemin': p.as_posix(), **{k: x.get(k) for k in ('role', 'principale', 'focale')}} for p, x in L], ensure_ascii=False, indent=1), encoding='utf-8')      # retrouvees apres un arret
    pr = next((p for p, x in tete_ if x.get('principale')), None)
    cmd = [S.W, '-I', '-u', str(T / ('splats_seuls.py' if leger else 'tete.py')), nom, *(str(p) for p, _ in tete_), '--config', str(cf)]
    if pr: cmd += ['--principale', pr.name]
    if isinstance(j.get('mesures'), dict): (S.SORTIE / nom).mkdir(parents=True, exist_ok=True); mesures.ecrit(S.SORTIE / nom, j['mesures'])      # GNM Body part de la, sans photo
    if o.get('corps') and not seul:
        for p in corps: cmd += ['--photo-corps', str(p)]
    if j.get('sans_fond') is True:                                        # copies sur fond blanc, faites juste avant le calcul
        f = d / 'sans_fond.json'; f.write_text(json.dumps({'photos': [str(p) for p, _ in L], 'dossier': (d / 'sans_fond').as_posix(), 'config': cf.as_posix(), 'commande': cmd}, ensure_ascii=False), encoding='utf-8'); cmd = [S.W, '-I', '-u', '-W', 'ignore', '-X', 'utf8', str(T / 'fond.py'), 'avant', str(f)]
    with VT:
        if not TACHE['fini'] or not EXTERNE['fini']: raise ValueError('un calcul est déjà en cours')
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True, encoding='utf-8', errors='replace', env={**S.ENV, 'PYTHONIOENCODING': 'utf-8'}, cwd=str(T.parent), creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        TACHE.update(p=p, nom=nom, lignes=[], fini=False, code=None, debut=time.time(), arret=False)
    def lire():
        for l in p.stdout: TACHE['lignes'].append(l.rstrip())
        code = p.wait()
        if code and not TACHE['arret']: erreurs.note('erreur', f'création de {nom}', f'calcul en échec (code {code})', '\n'.join(TACHE['lignes'][-40:]))
        TACHE.update(code=code, fini=True)
    threading.Thread(target=lire, daemon=True).start()
    A_ = verif.machine() + verif.reserve()
    if leger and any(m != 'sharp_natif' for m in voulus) and any(f != 'auto' for f in focales.values()): A_.append('Focale enregistrée, mais non imposée aux moteurs externes autonomes.')
    for x in A_: erreurs.note('avertissement', f'création de {nom}', x)
    return {'ok': True, 'nom': nom, 'avertissements': A_}


def orbite(nom, j):
    """tour genere autour d'une photo : video et images, rangees dans <sorties>/<nom>/orbite"""
    p = une_photo(j.get('photo')); v = {k: float(j[k]) for k in ('avant', 'apres', 'force') if k in j} | {k: int(j[k]) for k in ('taille', 'seed', 'etapes') if k in j} | {k: bool(j.get(k)) for k in ('turbo', 'sans_fond')} | {k: str(j[k])[:500] for k in ('style', 'texte', 'agrandi') if j.get(k)}
    if j.get('dos'): v['dos'] = une_photo(j['dos']).as_posix()
    v['refs'] = [une_photo(p).as_posix() for p in (j.get('refs') or [])[:6]]; v['dos_auto'] = bool(j.get('dos_auto'))
    O = S.SORTIE / nom / 'orbite'
    if O.exists(): raise ValueError('orbite déjà faite sous ce nom')
    seul_calcul('orbite360.py', nom, 'video', p, O, json.dumps(v)); return {'ok': True, 'url': f'/tetes/{nom}/orbite/', **json.loads((O / 'orbite.json').read_text(encoding='utf-8'))}


def mix(nom, j):
    """deux resultats de la meme photo : range sous le premier, sans changer aucun des deux"""
    P = j.get('genre') == 'pile'; A, B = S.SORTIE / nom, S.SORTIE / nom_ok(nom if P else j.get('avec'))
    if P:
        import splats_pile; splats_pile.verifie([dict(c) for c in j.get('calques') or []])
    if not all((R / 'reglages.json').exists() for R in (A, B, *(S.SORTIE / nom_ok(c.get('tete')) for c in (j['calques'] if P else ())))): raise ValueError('personne inconnue')
    if j.get('genre') not in ('pile', 'splats', 'corps', 'mesh') or not re.fullmatch(r'[0-9a-f]{12}', str(j.get('id'))): raise ValueError('mélange inconnu')
    O = A / 'mix' / j['id']; O.mkdir(parents=True, exist_ok=True); f = O / 'demande.json'; f.write_text(json.dumps(j), encoding='utf-8')
    seul_calcul('mix_tete.py', nom, A, B, f); return {'ok': True, 'url': f'/tetes/{nom}/mix/{j["id"]}/'}


def labo_depot(nom, ext, b):
    """splats a examiner, envoyes tels quels : un melange n'existe que dans le workspace"""
    if ext != 'splat' or not b or len(b) % 32: raise ValueError('résultat 3D illisible')
    if not re.fullmatch(r'labo_[0-9a-f]{12}', nom): raise ValueError('nom inconnu')
    O = S.SORTIE / nom / 'labo'; O.mkdir(parents=True, exist_ok=True); (O / 'entree.splat').write_bytes(b); return {'ok': True}


def labo_(nom, j):
    """diagnostic, ou essai d'un fix ecrit a la demande, dans <sorties>/<nom>/labo"""
    import labo; O = S.SORTIE / nom_ok(nom) / 'labo'; R = S.SORTIE / nom_ok(j.get('tete')); f = labo.valide(j['fix']) if j.get('fix') else None
    if not (O / 'entree.splat').is_file(): raise ValueError('résultat introuvable')
    if not (R / 'reglages.json').exists(): raise ValueError('personne inconnue')
    t = O / 'travail.json'; t.write_text(json.dumps({'tete': str(R), 'entree': str(O / 'entree.splat'), 'sortie': str(O), 'nom': re.sub(r'[^\w +.-]', '', str(j.get('nom') or ''))[:80], 'fix': f}), encoding='utf-8'); 
    try: seul_calcul('labo.py', nom, t)
    finally:
        for x in ('entree.splat', *(() if j.get('garde') else ('resultat.splat',))): (O / x).unlink(missing_ok=True)      # le resultat d'une simple verification ne sert plus
    return {'ok': True, 'rapport': json.loads((O / 'rapport.json').read_text(encoding='utf-8'))}


def labo_visages(noms):
    """ressemblance deux a deux des visages de plusieurs essais : une verification sur « une autre personne » doit en etre une"""
    import itertools
    L = {n: S.SORTIE / n / 'labo/visage.png' for n in dict.fromkeys(noms) if re.fullmatch(r'labo_[0-9a-f]{12}', str(n))}; P = {'|'.join(sorted(c)): [str(L[x]) for x in c] for c in itertools.combinations(L, 2) if all(L[x].is_file() for x in c)}
    if not P or not Path(chemins.CH['ARCFACE']).is_file() or not Path(chemins.CH['P3D_PYTHON']).is_file(): return {'pareil': {}}
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / 'paires.json'; f.write_text(json.dumps(P), encoding='utf-8'); r = subprocess.run([chemins.CH['P3D_PYTHON'], '-I', '-X', 'utf8', str(T / 'identite.py'), str(f)], capture_output=True, text=True, encoding='utf-8', errors='replace', env=S.ENV)
    return {'pareil': json.loads(r.stdout.strip().splitlines()[-1]) if not r.returncode and r.stdout.strip() else {}}


def segment_depot(nom, ext, b):
    """resultat a decouper, envoye tel quel : la segmentation ne depend pas du moteur"""
    if ext not in ('splat', 'glb') or not b or (len(b) % 32 if ext == 'splat' else b[:4] != b'glTF'): raise ValueError('résultat 3D illisible')
    O = S.SORTIE / nom / 'segment'
    if not re.fullmatch(r'segment_[0-9a-f]{12}', nom): raise ValueError('nom inconnu')
    O.mkdir(parents=True, exist_ok=True); (O / f'entree.{ext}').write_bytes(b); return {'ok': True}


def segment(nom, j):
    """elements caches ou isoles par SAM 3.1, dans <sorties>/<nom>/segment"""
    import segmente; v = segmente.valide(j); O = S.SORTIE / nom / 'segment'; e = next(iter(O.glob('entree.*')), None)
    if not e: raise ValueError('résultat introuvable')
    f = O / 'travail.json'; f.write_text(json.dumps({**v, 'scene': bool(j.get('scene'))}), encoding='utf-8'); seul_calcul('segmente.py', nom, e, O / ('resultat' + e.suffix), f); return {'ok': True, 'url': f'/tetes/{nom}/segment/'}


def carte_poils(nom, b):
    """longueur des poils peinte par l'utilisateur ; vide : retour a la carte calculee"""
    O = S.SORTIE / nom / 'details/poils'; f = O / 'carte.png'
    if not (S.SORTIE / nom / 'reglages.json').exists(): raise ValueError('personne inconnue')
    O.mkdir(parents=True, exist_ok=True)
    if b: im = Image.open(io.BytesIO(b)).convert('L'); im.thumbnail((4096, 4096)); im.save(f)
    else: f.unlink(missing_ok=True)
    return {'ok': True}


def inspecte(nom, j):
    """focale, analyses ou suivi d'une photo ou d'une video : attend la fin, puis donne la liste des fichiers"""
    q = j.get('quoi')
    if q == 'focale':
        x = outil_photos(nom, {'quoi': 'focale', 'photo': j.get('photo'), 'focale': j.get('focale') or 'auto'}); attends(); L = essais_focale(nom)
        if not L: raise ValueError('focale : calcul en échec')
        e = L[0]['essais'][0]; return {'ok': True, 'focale': round(e['mm'], 2), 'estimee': bool(e['estimee']), 'fichiers': [{'nom': 'splats', 'fichier': 'apercu.splat', 'url': f"/focales/{nom}/{L[0]['id']}/apercu.splat"}]}
    src = une_photo(j['photo']) if j.get('photo') else video_ok(nom, j.get('video'))
    if q == 'analyse':
        O = ANALYSES / nom / analyser(nom, {**j, 'sources': [str(src)]})['id']; attends(); r = json.loads((O / 'resume.json').read_text(encoding='utf-8')); u = f'/analyses/{nom}/{O.name}/'
        return {'ok': True, 'fichiers': [{'nom': s['moteur'], 'fichier': s['fichier'], 'video': bool(s.get('video')), 'info': str(s.get('info') or ''), 'url': u + s['fichier']} for s in r['sorties'] if s.get('fichier')], 'erreurs': [s['erreur'] for s in r['sorties'] if s.get('erreur')]}
    if q == 'suivi':
        n = lambda k, d, a, z: min(max(float(j.get(k) or d), a), z); P = [{'nom': re.sub(r'[^\w \-]', '', str(p.get('nom')))[:30].strip() or f'point {i + 1}', 'x': min(max(float(p['x']), 0), 1), 'y': min(max(float(p['y']), 0), 1), 'reference': bool(p.get('reference'))} for i, p in enumerate((j.get('points') or [])[:12])]
        if not P or len({p['nom'] for p in P}) != len(P): raise ValueError('place au moins un point, chacun avec un nom différent')
        if src.suffix.lower() not in analyse.VIDEOS: raise ValueError('il faut une vidéo')
        if j.get('pose') and not Path(chemins.CH['POSE']).is_file(): raise ValueError('Modèle de pose absent : décocher la pose.')
        O = ANALYSES / nom / time.strftime('%Y%m%d-%H%M%S'); O.mkdir(parents=True, exist_ok=True); f = O / 'travail.json'
        f.write_text(json.dumps({'video': src.as_posix(), 'sortie': O.as_posix(), 'debut': n('debut', 0, 0, 36000), 'duree': n('duree', 10, .2, 120), 'camera': j.get('camera') if j.get('camera') in ('auto', 'fixe', 'mobile') else 'auto', 'pose': bool(j.get('pose')), 'ips': n('ips', 0, 0, 1000), 'mm_par_px': n('mm_par_px', 0, 0, 100), 'points': P, 'modele': chemins.CH['POSE'], 'mp': chemins.CH['MP_PYTHON']}), encoding='utf-8')
        seul_calcul('suivi.py', nom, f); u = f'/analyses/{nom}/{O.name}/'; return {'ok': True, **json.loads((O / 'resume.json').read_text(encoding='utf-8')), 'fichiers': [{'nom': k, 'fichier': k, 'video': k.endswith('.mp4'), 'info': '', 'url': u + k} for k in ('suivi.mp4', 'courbe.png', 'suivi.csv')]}
    if q == 'ressemblance':
        def tete(x):
            R = S.SORTIE / nom_ok(x['tete']); L = banc.actifs(R, R.name) if R.is_dir() else []
            if not L: raise ValueError(f"No splat file found for {x['nom']}")
            return {'nom': str(x['nom'])[:60], 'fichier': str(L[0][1])}
        O = ANALYSES / nom / time.strftime('%Y%m%d-%H%M%S'); O.mkdir(parents=True, exist_ok=True); f = O / 'travail.json'
        f.write_text(json.dumps({'entree': str(src), 'temoins': [str(une_photo(p)) for p in (j.get('temoins') or [])[:8]], 'tetes': [tete(x) for x in (j.get('tetes') or [])[:12]], 'controles': [tete(x) for x in (j.get('autres') or [])[:2]], 'controle': str(une_photo(j['controle'])) if j.get('controle') else None,
                                 'sortie': O.as_posix(), 'cache': (ANALYSES / nom / 'normales').as_posix()}), encoding='utf-8')
        seul_calcul('banc_test.py', nom, f); u = f'/analyses/{nom}/{O.name}/'; r = json.loads((O / 'resume.json').read_text(encoding='utf-8'))
        return {'ok': True, 'bilan': r['bilan'], 'ecartees': r['ecartees'], 'fichiers': [{'nom': k, 'fichier': k, 'info': '', 'url': u + k} for k in r['fichiers']]}
    raise ValueError('outil inconnu')


def attends():
    """fin du calcul lance en fond ; son dernier message sert d'erreur"""
    while not EXTERNE['fini']: time.sleep(.4)
    if EXTERNE['code'] or EXTERNE['arret']: raise ValueError('arrêté' if EXTERNE['arret'] else next((l for l in reversed(EXTERNE['lignes']) if l.strip()), 'calcul en échec')[-300:])


def seul_calcul(script, nom, *a):
    """un script a part, seul sur la carte graphique ; son dernier message sert d'erreur"""
    if not TACHE['fini'] or not EXTERNE['fini']: raise ValueError('un calcul est en cours, attends sa fin')
    with VC: r = subprocess.run([S.W, '-I', '-W', 'ignore', '-X', 'utf8', str(T / script), *map(str, a)], capture_output=True, text=True, encoding='utf-8', errors='replace', env=S.ENV)
    if r.returncode: erreurs.note('erreur', f'{Path(script).stem} ({nom})', f'calcul en échec (code {r.returncode})', r.stdout + r.stderr); raise ValueError((r.stderr or r.stdout).strip()[-300:] or 'calcul en échec')


def agrandit(nom, j):
    """photo ou images d'une video agrandies par la methode choisie, rangees dans <sorties>/<nom>/agrandi"""
    L = [une_photo(p).as_posix() for p in (j.get('images') or [])[:200]]; O = S.SORTIE / nom / 'agrandi'; m = str(j.get('methode'))
    if not L: raise ValueError('aucune image')
    if O.exists(): raise ValueError('agrandissement déjà fait sous ce nom')
    v = {'methode': m, 'images': L, 'sortie': O.as_posix(), 'facteur': min(max(float(j.get('facteur') or 2), 1), 4), 'cote_max': min(max(int(j.get('cote_max') or 4096), 256), 8192), 'detail': min(max(float(j.get('detail', 1)), 0), 1), 'graine': int(j.get('graine') or 4), 'video': bool(j.get('video')), 'texte': str(j.get('texte') or ''), 'buts': [b for b in agrandir.BUTS if b in (j.get('buts') or [])]}
    O.mkdir(parents=True); f = O / 'travail.json'; f.write_text(json.dumps(v), encoding='utf-8')
    try: seul_calcul('agrandir.py', nom, f)
    except Exception: shutil.rmtree(O, ignore_errors=True); raise
    f.unlink(); return {'ok': True, **json.loads((O / 'agrandi.json').read_text(encoding='utf-8'))}


def moteur_externe(nom, j):
    m = j.get('methode'); R = S.SORTIE / nom
    if m not in moteurs.MOTEURS or not moteurs.MOTEURS[m]['externe']: raise ValueError('moteur inconnu')
    if not (R / 'reglages.json').exists(): raise ValueError('personne inconnue')
    C = controle(R, m, j.get('valeurs')); v = moteurs.valeurs(m, j.get('valeurs'))
    return en_fond(nom, m, [str(T / 'moteurs.py'), str(R), m, json.dumps(v)]) | {'avertissements': C['avertissements']}


def controle(R, m, valeurs):
    """refuse un lancement voue a l'echec, avec toutes les raisons d'un coup"""
    C = verif.verifie(R, m, valeurs)
    if C['erreurs']: raise ValueError('Lancement refusé : ' + ' ; '.join(C['erreurs']))
    for x in C['avertissements']: erreurs.note('avertissement', f'lancement {m}', x)
    pile.abrite(R); return C      # le calcul remplace les fichiers de l'ancien ecran : ceux des calques sont mis a l'abri


def calcul_en_cours():
    return TACHE['nom'] and not TACHE['fini'] and f"création de {TACHE['nom']}" or (not EXTERNE['fini'] and f"{EXTERNE['moteur']} ({EXTERNE['nom']})") or None


def libere(j):
    """arrete les calculs de l'atelier si demande, decharge ComfyUI, arrete les Python orphelins choisis"""
    avant = memoire.etat(); faits = []
    if calcul_en_cours():
        if not j.get('arreter'): raise ValueError(f'un calcul est en cours : {calcul_en_cours()}')
        moteur_arreter(); arreter(); faits.append('calcul en cours arrêté')
        for _ in range(50):
            if not calcul_en_cours(): break
            time.sleep(.2)
    faits.append(memoire.comfy_libere(moteurs.valeurs('orbite')['comfy']))
    faits += memoire.tue([int(x) for x in j.get('pids') or []])
    time.sleep(1)
    return {'faits': faits, 'avant': avant, 'apres': memoire.etat()}


def banc_lance(nom, j):
    R = S.SORTIE / nom
    if not (R / 'reglages.json').exists(): raise ValueError('personne inconnue')
    p = une_photo(j.get('photo')); banc.refuse_si_vu(R, p)
    L = [m for m in j.get('lancer') or [] if m in moteurs.MOTEURS and moteurs.MOTEURS[m]['externe'] and moteurs.MOTEURS[m]['categorie'] in ('visage', 'splats') and not moteurs.manque(m)]
    return en_fond(nom, 'banc', [str(T / 'banc.py'), str(R), str(p), *(['--lancer', ','.join(L)] if L else [])])


ANALYSES = S.SORTIE.parent / 'analyses'                                  # a cote des tetes : une analyse ne demande pas de tete


def analyses_de(nom):
    """analyses deja faites, la plus recente d'abord, et videos deposees"""
    L = []
    for f in sorted((ANALYSES / nom).glob('*/resume.json'), reverse=True)[:30]:
        try: L.append({'id': f.parent.name, 'dossier': f.parent.as_posix(), **json.loads(f.read_text(encoding='utf-8'))})
        except (OSError, ValueError): continue
    return {'faites': L, 'focales': essais_focale(nom), 'videos': [{'nom': p.name, 'chemin': p.as_posix(), 'mo': round(p.stat().st_size / 1e6, 1)} for p in sorted((PHOTOS / nom / 'videos').glob('*')) if p.suffix.lower() in analyse.VIDEOS]}


def video_ok(nom, fichier):
    p = S.dans(PHOTOS / nom_ok(nom) / 'videos', fichier)
    if not p or p.suffix.lower() not in analyse.VIDEOS: raise ValueError('vidéo introuvable')
    return p


def image_video(nom, j):
    """l'image de la video a cet instant devient une photo"""
    p = video_ok(nom, j.get('fichier')); [(t, im)] = photos_outils.decode(p, [max(0., float(j.get('t') or 0))]); f = photos_outils.nom_image(PHOTOS / nom, p, t); f.parent.mkdir(parents=True, exist_ok=True); im.save(f, quality=97, subsampling=0); return decrit(f)


def essais_focale(nom):
    L = []
    for f in sorted((PHOTOS / nom / 'focales').glob('*/essai.json'), reverse=True)[:12]:
        try: L.append({'id': f.parent.name, **json.loads(f.read_text(encoding='utf-8'))})
        except (OSError, ValueError): continue
    return L


def recadrer(nom, j):
    """Crop centré CPU, nouveau fichier PNG, focales traçables et aucun modèle lancé."""
    import hashlib
    if not TACHE['fini'] or not EXTERNE['fini']: raise ValueError('attends la fin du calcul')
    p = une_photo(j['photo']); taille = taille_orientee(p)
    mode = str(j.get('focale') or 'auto').strip().lower()
    if mode in ('auto', 'exif'):
        q, msg = f_exif(p)
        if q: f = q['f_px']
        else:
            e = next((a['essais'][0] for a in essais_focale(nom) if a.get('photo') == p.as_posix() and a.get('mode') == mode and a.get('date',0) >= p.stat().st_mtime and a.get('essais') and a['essais'][0].get('taille') == list(taille)), None)
            if not e: raise ValueError('Focale de départ inconnue : renseigne les mm ou teste et verrouille la focale avant le recadrage.')
            f = float(e['f_px'])
    else: f = en_pixels(mode, taille)
    rect, mm = crop_centre(taille, j['fractions'], f)
    d = PHOTOS / nom / 'crops'; d.mkdir(parents=True, exist_ok=True)
    cle = hashlib.sha256(repr((p.as_posix(),p.stat().st_mtime_ns,rect,mode,f)).encode()).hexdigest()[:16]
    out = d / f'{p.stem[:48]}_crop_{cle}.png'
    meta = {'source': p.as_posix(), 'focale_source': mode, 'rectangle': list(rect), 'taille_source': list(taille), 'f_px': f, 'f35': mm}
    tmp = out.with_suffix('.tmp.png'); photos_outils.droite(p).crop(rect).save(tmp); os.replace(tmp,out)
    out.with_suffix('.crop.json').write_text(json.dumps(meta,ensure_ascii=False),encoding='utf-8')
    return decrit(out, focale=f'{mm:.6f}mm')


def outil_photos(nom, j):
    """fond cache ou photo agrandie, images choisies dans une video, essai de focale : un calcul en fond, resultat relu par la page"""
    q = j.get('quoi'); d = PHOTOS / nom; i = time.strftime('%Y%m%d-%H%M%S') + f'-{time.time_ns() // 1000000 % 1000:03d}'; J = {'quoi': q}
    if q == 'crop': return {'ok': True, 'fait': [recadrer(nom,j)]}
    if q == 'crop_retour':
        p = une_photo(j['photo']); info = decrit(p).get('crop')
        if not info: raise ValueError('aucun recadrage')
        return {'ok': True, 'fait': [decrit(une_photo(info['source']), focale=info['focale_source'])]}
    if q == 'variantes':
        V = [{'origine': photos_outils.version(une_photo(p['chemin']))['origine'], 'sans_fond': bool(p.get('sans_fond')), 'agrandie': str(p.get('agrandie') or '')} for p in j.get('photos') or []]; E = {x['cle']: x for x in comfy_local.etat()}
        for x in V:
            if x['agrandie'] and x['agrandie'] not in E: raise ValueError('agrandissement inconnu')
            if x['agrandie'] and E[x['agrandie']]['manque']: raise ValueError('Agrandissement pas disponible : il manque ' + ', '.join(E[x['agrandie']]['manque']))
            x['fichier'] = photos_outils.nom_version(d, **x).as_posix() if x['sans_fond'] or x['agrandie'] else x['origine']
        J['photos'] = [x for x in V if x['fichier'] != x['origine'] and not (Path(x['fichier']).is_file() and Path(x['fichier']).name in photos_outils.index(d))]
        if not J['photos']: return {'ok': True, 'fait': [decrit(Path(x['fichier'])) for x in V]}
        J['tous'] = [x['fichier'] for x in V]
    elif q == 'video': J |= {'video': video_ok(nom, j.get('fichier')).as_posix(), 'nombre': min(max(int(j.get('nombre') or 5), 1), 12), 'sortie': d.as_posix()}
    elif q == 'focale':
        p = une_photo(j.get('photo')); mode = str(j.get('focale') or 'auto').strip().lower()
        F = [float(x) for x in j.get('focales') or []]
        if len(F) > 1: raise ValueError('une seule focale par essai')
        if mode == 'exif':
            info, msg = f_exif(p)
            if info is None: raise ValueError(msg)
            F = [info['f35']]
        elif mode != 'auto':
            with Image.open(p) as im: taille = ImageOps.exif_transpose(im).size
            F = [en_pixels(mode, taille) * DIAG / __import__('math').hypot(*taille)]
        if any(not 8 <= x <= 2000 for x in F): raise ValueError('focale hors limites (8 à 2000 mm)')
        J |= {'photo': p.as_posix(), 'focales': F, 'mode': mode, 'sortie': (d / 'focales' / i).as_posix()}
        if F:
            J['signature'] = photos_outils.signature_focale(p, F[0])
            for ancien in essais_focale(nom):
                if ancien.get('signature') == J['signature'] and ancien.get('mode') == mode and len(ancien.get('essais', [])) == 1 and all(e.get('fichier') == 'apercu.splat' and (d / 'focales' / ancien['id'] / e['fichier']).is_file() for e in ancien['essais']):
                    return {'ok': True, 'fait': [], 'cache': True}
    else: raise ValueError('outil inconnu')
    t = d / 'travail'; t.mkdir(parents=True, exist_ok=True); J['resultat'] = ((Path(J['sortie']) / 'essai.json') if q == 'focale' else t / f'{i}.fait.json').as_posix(); f = t / f'{i}.json'; f.write_text(json.dumps(J, ensure_ascii=False), encoding='utf-8')
    try: return en_fond('_photos', 'photos', [str(T / 'photos_outils.py'), str(f)]) | {'id': i}
    except ValueError: f.unlink(); raise


def outil_resultat(nom, i):
    if not re.fullmatch(r'[\d-]{10,30}', i): raise ValueError('travail inconnu')
    J = json.loads((PHOTOS / nom / 'travail' / f'{i}.json').read_text(encoding='utf-8')); f = Path(J['resultat'])
    if not f.is_file(): return {'ok': False, 'texte': 'arrêté' if EXTERNE['arret'] else next((l for l in reversed(EXTERNE['lignes']) if l.strip()), 'calcul en échec')}
    r = json.loads(f.read_text(encoding='utf-8')); return {'ok': True, 'fait': [] if J['quoi'] == 'focale' else [decrit(Path(p)) for p in J.get('tous') or r]}


def analyser(nom, j):
    v = analyse.valide(j); L = [Path(str(c)).resolve() for c in j.get('sources') or []]
    if not L: raise ValueError('choisis une photo ou une vidéo')
    for p in L:
        if p.suffix.lower() not in analyse.IMAGES | analyse.VIDEOS or not p.is_file(): raise ValueError(f'fichier introuvable : {p.name}')
    if any(m in analyse.rbsm.MODELES for m in v['moteurs']) and any(p.suffix.lower() not in analyse.VIDEOS for p in L):
        raise ValueError('iRBSM demande une vidéo')
    absent = [x['nom'] + ' : ' + ' ; '.join(x['manque']) for x in analyse.etat() if x['cle'] in v['moteurs'] and x['manque']]
    if absent: raise ValueError('Pas disponible sur ce poste. ' + ' ; '.join(absent))
    O = ANALYSES / nom / time.strftime('%Y%m%d-%H%M%S'); O.mkdir(parents=True, exist_ok=True); f = O / 'travail.json'; f.write_text(json.dumps({**v, 'sources': [p.as_posix() for p in L], 'sortie': O.as_posix()}, ensure_ascii=False, indent=1), encoding='utf-8')
    try: return en_fond('_analyse', 'analyse', [str(T / 'analyse.py'), str(f)]) | {'id': O.name}
    except ValueError: f.unlink(); O.rmdir(); raise


def faites_():
    return [p.name for p in S.SORTIE.iterdir() if (p / 'textures' / 'albedo.png').exists() and (p / 'travail' / f'9F-bake-uv-{p.name}-multi-20261216').exists() and (p / 'reglages.json').exists() or splats_seuls.est_seul(p)]


def en_fond(nom, m, argv):
    """un seul calcul long a la fois (moteur externe ou banc), journal suivi par la page"""
    with VT:
        if not TACHE['fini'] or not EXTERNE['fini']: raise ValueError('un calcul est en cours, attends sa fin')
        p = subprocess.Popen([S.W, '-I', '-u', '-X', 'utf8', *argv], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True, encoding='utf-8', errors='replace', env={**S.ENV, 'PYTHONIOENCODING': 'utf-8'}, start_new_session=True)
        EXTERNE.update(p=p, nom=nom, moteur=m, lignes=[], fini=False, code=None, debut=time.time(), arret=False)

    def lire():
        f = S.SORTIE / nom / 'journaux' / f"{m}-{time.strftime('%Y%m%d-%H%M%S')}.log"; f.parent.mkdir(parents=True, exist_ok=True)
        EXTERNE['journal'] = f.as_posix(); EXTERNE['conseil'] = None
        with f.open('w', encoding='utf-8') as o:                                       # journal complet ; la page n'en garde que la fin
            for l in p.stdout: o.write(l); o.flush(); EXTERNE['lignes'] = [*EXTERNE['lignes'][-199:], l.rstrip()]     # sans VC : des heures ; les calculs GPU sont refuses a la place
        code = p.wait()
        if code and not EXTERNE['arret']:
            fin = '\n'.join(EXTERNE['lignes'][-30:])
            e = erreurs.note('erreur', f'{m} ({nom})', f'calcul en échec (code {code}), journal : {f.as_posix()}', fin); EXTERNE['conseil'] = e and e['conseil']
        EXTERNE.update(code=code, fini=True)
    threading.Thread(target=lire, daemon=True).start(); return {'ok': True}


# ---------- calques (pile.py) et leur file de calcul
FILE, VF = {'f': None}, threading.Lock()


def file_():
    """la file de ce serveur ; un fichier par port, deux ateliers ouverts ne se marchent pas dessus"""
    with VF:
        if FILE['f'] is None:
            def lance(t):
                R = S.SORTIE / t['personne']; c = pile.trouve(pile.lit(R), t['calque'])
                if c['sorte'] == 'splats': controle(R, c['moteur'], c['reglages'])
                en_fond(t['personne'], 'calque', [str(T / 'pile_calcul.py'), str(R), t['calque']])

            def suit():
                if not EXTERNE['fini']: return None
                return EXTERNE['code'] or 0, next((l for l in reversed(EXTERNE['lignes']) if l.strip()), 'calcul en échec')

            def fini(t):
                pile.deverrouille(S.SORTIE / t['personne'])
                if t['etat'] in ('echec', 'arrete'): pile.note_echec(S.SORTIE / t['personne'], t['calque'], t['texte'] if t['etat'] == 'echec' else None)
            FILE['f'] = file_calcul.File(S.SORTIE.parent / 'files' / f"{FILE.get('port', 'atelier')}.json", lambda: TACHE['fini'] and EXTERNE['fini'] and not VC.locked(), lance, suit, moteur_arreter, fini)
            if FILE.get('port'): threading.Thread(target=FILE['f'].boucle, daemon=True).start()
        return FILE['f']


def travaux_de(nom): return [t for t in file_().etat()['travaux'] if t['personne'] == nom]


def tete_a_calques(nom):
    R = S.SORTIE / nom_ok(nom)
    if not (R / 'reglages.json').exists(): raise ValueError('personne inconnue')
    return R


def pile_de(R):
    if not calcul_en_cours() and not VC.locked(): pile.synchronise(R)      # pendant un calcul, les fichiers changent encore
    F = file_().etat(); return {**pile.decrit(R, [t for t in F['travaux'] if t['personne'] == R.name]), 'pause': F['pause']}


def pile_agir(R, j):
    if not isinstance(j, dict): raise ValueError('demande illisible')
    a = j.get('action'); V = [t for t in travaux_de(R.name) if t['etat'] in ('attente', 'cours')]
    if a == 'lancer':                                                      # sans confirmation : dit seulement ce qui sera calcule
        L = pile.plan(R, [str(i) for i in j.get('calques') or []], V)
        if j.get('confirme') is not True: return {'prevu': L}
        return {'travaux': file_().ajoute(R.name, L)}
    j = {k: x for k, x in j.items() if k != 'fichier'}
    if a == 'masque' and j.get('image'): j['fichier'] = masque_calque(R, j['image'])
    return pile.agir(R, j, {t['calque'] for t in V})


def masque_calque(R, d):
    import base64
    if not isinstance(d, str) or not d.startswith('data:image/png;base64,') or len(d) > 20_000_000: raise ValueError('image attendue')
    t = R / 'pile' / f'masque-{time.time_ns()}.png'; t.parent.mkdir(exist_ok=True)
    try:
        with Image.open(io.BytesIO(base64.b64decode(d.split(',', 1)[1], validate=True))) as i:
            if i.width * i.height > 40_000_000: raise ValueError('image trop grande')
            i.convert('L').save(t)
        return pile.range_(R, t, 'masque.png')
    finally: t.unlink(missing_ok=True)


def file_agir(j):
    a, F = j.get('action'), file_()
    if a in ('retirer', 'monter'): {'retirer': F.retire, 'monter': F.monte}[a](j.get('id'))
    elif a in ('reprendre', 'pause'): F.reprend(a == 'reprendre')
    else: raise ValueError('action inconnue')
    return F.etat()


def moteur_arreter():
    p = EXTERNE['p']
    if EXTERNE['fini'] or not p: return {'ok': False}
    EXTERNE['arret'] = True
    if sys.platform == 'win32': subprocess.run(['taskkill', '/PID', str(p.pid), '/T', '/F'], capture_output=True)
    else: os.killpg(p.pid, signal.SIGTERM)                               # le groupe : les etapes lancees avec
    return {'ok': True}


def arreter():
    p = TACHE['p']
    if TACHE['fini'] or not p: return {'ok': False}
    TACHE['arret'] = True; subprocess.run(['taskkill', '/PID', str(p.pid), '/T', '/F'], capture_output=True); return {'ok': True}      # le calcul lance ici, avec ses etapes en cours


class A(S.H):
    def envoie(self, code, corps, type_='application/json'):
        """tout echec renvoye a la page est aussi garde dans le journal"""
        if isinstance(corps, dict) and (corps.get('erreur') or corps.get('ok') is False) and self.command:
            texte = corps.get('erreur') or corps.get('texte') or corps.get('sortie') or ''
            e = erreurs.note('avertissement' if code == 400 else 'erreur', f'{self.command} {unquote(self.path)[:100]}', texte or 'échec sans message')
            if e and e['conseil']: corps = {**corps, 'conseil': e['conseil']}
        return super().envoie(code, corps, type_)

    def do_GET(self):
        if not self.local(): return self.envoie(403, {'erreur': 'acces local seulement'})
        u = urlparse(self.path); s = unquote(u.path).strip('/').split('/'); q = parse_qs(u.query)
        try:
            if u.path == '/favicon.ico': return self.envoie(200, b'', 'image/x-icon')           # demandée par tous les navigateurs : pas une erreur
            if u.path in ('/', '/studio.html', '/pbr_webgpu.html'):
                self.send_response(302)
                self.send_header('Location', 'http://127.0.0.1:8000/')
                self.end_headers()
                return
            if s == ['api', 'coiffures']: f = coiffure.VIG / 'index.json'; return self.envoie(200, {'liste': json.loads(f.read_text()) if f.exists() else [], 'defaut': coiffure.DEFAUT})
            if s[0] == 'coiffures' and len(s) == 2 and re.fullmatch(r'\d+\.jpg', s[1]): return self.envoie(200, (coiffure.VIG / s[1]).read_bytes(), 'image/jpeg')
            if s[0] == 'iris' and len(s) == 2 and re.fullmatch(r'[0-7]\.jpg', s[1]): return self.envoie(200, (T / 'iris_refs' / s[1]).read_bytes(), 'image/jpeg')
            if s[:2] == ['api', 'yeux'] and len(s) == 3: return self.envoie(200, yeux_choix.lire(S.SORTIE / nom_ok(s[2])))
            if s == ['api', 'defaut']: return self.envoie(200, {**options(CFG), 'peau': True, 'texture': '2048'})
            if s == ['api', 'moteurs_mesh']: return self.envoie(200, splats_choix.mesh_plus())
            if s == ['api', 'moteurs']: return self.envoie(200, gestion.tous())
            if s == ['api', 'moteurs_splats']: return self.envoie(200, splats_choix.a_la_creation())
            if s == ['api', 'personnes']:
                if q.get('inachevees'): return self.envoie(200, deja.inachevees(S.SORTIE, set(faites_())))
                L = [p for p in S.SORTIE.iterdir() if (p / 'reglages.json').exists() and ((p / 'textures' / 'albedo.png').exists() and (p / 'travail' / f'9F-bake-uv-{p.name}-multi-20261216').exists() or splats_seuls.est_seul(p))]; return self.envoie(200, [p.name for p in sorted(L, key=lambda p: -(p / 'reglages.json').stat().st_mtime)])
            if s[:2] == ['api', 'personne'] and len(s) == 3: return self.envoie(200, personne(nom_ok(s[2])))
            if s[:2] == ['api', 'inachevee'] and len(s) == 3:
                n = nom_ok(s[2]); d = PHOTOS / n; f = d / 'config_atelier.json'; o = json.loads(f.read_text(encoding='utf-8')) if f.is_file() else {}
                return self.envoie(200, {'nom': n, 'options': options({**CFG, **o}), 'photos': [decrit(Path(x['chemin']), x.get('role') or 'Tête', x.get('focale') or 'auto') | {'principale': bool(x.get('principale'))} for x in deja.photos(S.SORTIE / n, d)], **deja.liste(S.SORTIE / n)})
            if s[:2] == ['api', 'deja'] and len(s) == 3: return self.envoie(200, deja.liste(S.SORTIE / nom_ok(s[2])))
            if s[0] == 'deja' and len(s) > 2:
                p = deja.permis('/'.join(s[2:])) and S.dans(S.SORTIE / nom_ok(s[1]), '/'.join(s[2:])); return self.envoie(200, p.read_bytes(), S.TYPES[p.suffix]) if p else self.envoie(404, {'erreur': 'introuvable'})
            if s[0] == 'nuages' and len(s) == 3 and s[2].endswith('.splat'):
                m = s[2][:-6]; p = S.SORTIE / nom_ok(s[1]) / 'splats/externe' / m / 'affichage.splat'; return self.envoie(200, p.read_bytes(), 'application/octet-stream') if m in nuage_libre.SORTIES and p.is_file() else self.envoie(404, {'erreur': 'introuvable'})
            if s[:2] == ['api', 'nuage'] and len(s) == 4:                     # .ply du moteur, tel quel
                p = nuage_libre.trouve(S.SORTIE / nom_ok(s[2]), s[3]); return self.envoie(200, p.read_bytes(), 'application/octet-stream') if p else self.envoie(404, {'erreur': 'introuvable'})
            if s == ['api', 'file']: return self.envoie(200, file_().etat())
            if s[:2] == ['api', 'pile'] and len(s) == 3: return self.envoie(200, pile_de(tete_a_calques(s[2])))
            if s == ['api', 'analyses']: return self.envoie(200, analyse.etat())
            if s[:2] == ['api', 'analyses'] and len(s) == 3: return self.envoie(200, analyses_de(nom_ok(s[2])))
            if s[0] == 'analyses' and len(s) == 4:
                p = S.dans(ANALYSES / nom_ok(s[1]), '/'.join(s[2:])); return self.fichier(p) if p else self.envoie(404, {'erreur': 'introuvable'})
            if s == ['api', 'agrandir']: return self.envoie(200, comfy_local.etat())
            if s == ['api', 'methodes_agrandir']: return self.envoie(200, {'methodes': agrandir.etat(), 'orbites': {k: orbite360.manque(k) for k in orbite360.STYLES}, 'turbo': {k: not orbite360.manque(k, True) for k in orbite360.STYLES}})
            if s[0] == 'videos' and len(s) == 3: return self.fichier(video_ok(s[1], s[2]))
            if s[:2] == ['api', 'image_video'] and len(s) == 4:                # apercu quand le navigateur ne sait pas lire la video
                v = video_ok(s[2], s[3]); t = max(0., float(q.get('t', ['0'])[0])); im = photos_outils.decode(v, [t], 900)[0][1]; b = io.BytesIO(); im.save(b, 'JPEG', quality=84); return self.envoie(200, b.getvalue(), 'image/jpeg')
            if s[:2] == ['api', 'duree_video'] and len(s) == 4: return self.envoie(200, {'duree': photos_outils.duree(video_ok(s[2], s[3]))})
            if s[0] == 'focales' and len(s) == 4 and s[3] == 'apercu.splat' and re.fullmatch(r'[\d-]{10,30}', s[2]):
                p = S.dans(PHOTOS / nom_ok(s[1]) / 'focales', '/'.join(s[2:])); return self.fichier(p) if p else self.envoie(404, {'erreur': 'introuvable'})
            if s[0] == 'focales' and len(s) == 4 and s[3].endswith('.jpg'):
                p = S.dans(PHOTOS / nom_ok(s[1]) / 'focales', '/'.join(s[2:])); return self.envoie(200, p.read_bytes(), 'image/jpeg') if p else self.envoie(404, {'erreur': 'introuvable'})
            if s[:2] == ['api', 'photos_outil'] and len(s) == 4: return self.envoie(200, outil_resultat(nom_ok(s[2]), s[3]))
            if s == ['api', 'erreurs']: return self.envoie(200, {'evenements': erreurs.recents(), 'fichier': (erreurs.DOSSIER / 'atelier.log').as_posix()})
            if s == ['api', 'memoire']: return self.envoie(200, {**memoire.etat(), 'calcul': calcul_en_cours()})
            if s == ['api', 'moteur']:
                return self.envoie(200, {**{k: EXTERNE.get(k) for k in ('nom', 'moteur', 'fini', 'code', 'arret', 'conseil', 'journal')}, 'secondes': int(time.time() - EXTERNE['debut']) if EXTERNE['debut'] else 0, 'lignes': EXTERNE['lignes'][-8:]})
            if s == ['api', 'etat']:
                n = int(q.get('depuis', ['0'])[0]); return self.envoie(200, {'nom': TACHE['nom'], 'fini': TACHE['fini'], 'code': TACHE['code'], 'arret': TACHE.get('arret', False), 'secondes': int(time.time() - TACHE['debut']) if TACHE['debut'] else 0, 'total': len(TACHE['lignes']), 'lignes': TACHE['lignes'][n:]})
            if s[:2] == ['api', 'journal'] and len(s) == 3:
                f = S.SORTIE / nom_ok(s[2]) / 'travail' / 'journal.txt'; return self.envoie(200, f.read_text(encoding='utf-8', errors='replace')[-200000:] if f.exists() else 'pas de journal', 'text/plain; charset=utf-8')
            if s == ['api', 'vignette']:
                im = Image.open(une_photo(q['chemin'][0])); im.draft('RGB', (1600, 1600)); im = ImageOps.exif_transpose(im).convert('RGB'); im.thumbnail((640, 640)); b = io.BytesIO(); im.save(b, 'JPEG', quality=86); return self.envoie(200, b.getvalue(), 'image/jpeg')
            if s[:2] == ['api', 'topologie_cartes'] and len(s) == 4:           # adresses des cartes d'une topologie, par role (apercu WebGPU)
                if s[3] not in topologie.NOMS: raise ValueError('topologie inconnue')
                R = S.SORTIE / nom_ok(s[2]); F = topologie.fichiers(R / 'topologie' / s[3], s[3]); return self.envoie(200, {k: f'/tetes/{R.name}/topologie/{s[3]}/{p.name}?{int(p.stat().st_mtime)}' for k, p in F.items()}) if F else self.envoie(404, {'erreur': 'introuvable'})
            if s[0] == 'tetes' and len(s) == 4 and (s[2] in ('controle', 'metahuman', 'conversion', 'orbite', 'agrandi', 'segment', 'labo')) or s[0] == 'tetes' and len(s) == 5 and (s[2] in ('banc', 'remplissage', 'details', 'fix', 'mix') or s[2:4] in (['orbite', 'images'], ['agrandi', 'images']) or s[2] == 'topologie' and s[3] in topologie.NOMS):
                p = S.dans(S.SORTIE, '/'.join(s[1:])); return self.envoie(200, p.read_bytes(), S.TYPES.get(p.suffix.lower(), 'application/octet-stream')) if p else self.envoie(404, {'erreur': 'introuvable'})
        except ConnectionError: self.close_connection = True; return                     # page fermée ou rechargée pendant l'envoi : rien à signaler
        except Exception as e:
            erreurs.note('erreur', f'GET {unquote(self.path)[:100]}', f'{type(e).__name__}: {e}', e); return self.envoie(500, {'erreur': f'{type(e).__name__}: {e}'})
        super().do_GET()

    def fichier(self, p):
        """fichier servi par morceaux : une video se lit et s'avance sans tout charger"""
        t = p.stat().st_size; type_ = {'.mp4': 'video/mp4', '.csv': 'text/csv; charset=utf-8', '.png': 'image/png', '.mov': 'video/mp4', '.m4v': 'video/mp4', '.webm': 'video/webm', '.mkv': 'video/x-matroska'}.get(p.suffix.lower(), 'application/octet-stream'); g = re.fullmatch(r'bytes=(\d*)-(\d*)', self.headers.get('Range') or ''); a, z = 0, t - 1
        if g and (g[1] or g[2]): a, z = (int(g[1]), min(int(g[2] or t - 1), t - 1)) if g[1] else (max(t - int(g[2]), 0), t - 1)
        if a > z: self.send_response(416); self.send_header('Content-Range', f'bytes */{t}'); self.send_header('Content-Length', '0'); self.end_headers(); return
        self.send_response(206 if g else 200); self.send_header('Content-Type', type_); self.send_header('Content-Length', str(z - a + 1)); self.send_header('Accept-Ranges', 'bytes'); self.send_header('Cache-Control', 'no-store')
        if g: self.send_header('Content-Range', f'bytes {a}-{z}/{t}')
        self.end_headers(); reste = z - a + 1
        with p.open('rb') as f:
            f.seek(a)
            while reste > 0 and (b := f.read(min(1 << 20, reste))): self.wfile.write(b); reste -= len(b)

    def recoit_video(self, nom, fichier, n):
        """video deposee, ecrite au fil de l'eau ; un envoi coupe ne laisse rien"""
        f = re.sub(r'[^\w.\- ()]', '_', Path(fichier).name)
        if Path(f).suffix.lower() not in analyse.VIDEOS: self.close_connection = True; raise ValueError('format vidéo non pris en charge : ' + f)
        d = PHOTOS / nom / 'videos'; d.mkdir(parents=True, exist_ok=True); tmp = d / (f + '.partiel'); reste = n
        with tmp.open('wb') as o:
            while reste > 0 and (b := self.rfile.read(min(1 << 20, reste))): o.write(b); reste -= len(b)
        if reste: tmp.unlink(); raise ValueError('envoi interrompu')
        os.replace(tmp, d / f); return {'nom': f, 'chemin': (d / f).as_posix()}

    def do_POST(self):
        n = int(self.headers.get('Content-Length', 0) or 0)
        if not self.local() or n > (4_000_000_000 if '/api/depot_video/' in self.path else 200_000_000): self.close_connection = True; return self.envoie(403, {'erreur': 'refuse'})
        s = unquote(self.path).strip('/').split('/')
        if s[:2] == ['api', 'export']: return super().do_POST()
        try:
            if s[:2] == ['api', 'depot_video'] and len(s) == 4: return self.envoie(200, self.recoit_video(nom_ok(s[2]), s[3], n))
            b = self.rfile.read(n); lit = lambda: json.loads(b or b'{}')
            if s[:2] == ['api', 'depot'] and len(s) == 4:
                f = Path(s[3]).name
                if Path(f).suffix.lower() not in IMG: raise ValueError('format non pris en charge : ' + f)
                with Image.open(io.BytesIO(b)) as im: im.verify()
                f = re.sub(r'[^\w.\- ()]', '_', f); d = PHOTOS / nom_ok(s[2]); d.mkdir(parents=True, exist_ok=True); p = d / f; i = 1
                while p.exists() and p.read_bytes() != b: p = d / f'{Path(f).stem}_{i}{Path(f).suffix}'; i += 1
                if not p.exists(): p.write_bytes(b)
                return self.envoie(200, decrit(p.resolve()))
            if s == ['api', 'file']: return self.envoie(200, file_agir(lit()))
            if s[:2] == ['api', 'pile'] and len(s) == 3: return self.envoie(200, pile_agir(tete_a_calques(s[2]), lit()))
            if s[:2] == ['api', 'photos_outil'] and len(s) == 3: return self.envoie(200, outil_photos(nom_ok(s[2]), lit()))
            if s[:2] == ['api', 'image_video'] and len(s) == 3: return self.envoie(200, image_video(nom_ok(s[2]), lit()))
            if s[:2] == ['api', 'video_retirer'] and len(s) == 3:               # rangee a cote, jamais effacee
                p = video_ok(s[2], lit().get('fichier')); d = p.parent / 'retirees'; d.mkdir(exist_ok=True); os.replace(p, d / p.name); return self.envoie(200, {'ok': True})
            if s[:2] == ['api', 'nuage_tour'] and len(s) == 3:
                j = lit(); R = S.SORTIE / nom_ok(s[2]); nuage_libre.tourne(R, j.get('methode'), j.get('axe')); return self.envoie(200, {'ok': True})
            if s[:2] == ['api', 'analyse'] and len(s) == 3: return self.envoie(200, analyser(nom_ok(s[2]), lit()))
            if s == ['api', 'chemins']: return self.envoie(200, [decrit(une_photo(l)) for l in lit().get('texte', '').splitlines() if l.strip()])
            if s == ['api', 'generer']: return self.envoie(200, generer(lit()))
            if s == ['api', 'arreter']: return self.envoie(200, arreter())
            if s == ['api', 'moteur_arreter']: return self.envoie(200, moteur_arreter())
            if s == ['api', 'moteur_install']:
                j = lit(); moteurs.regle_installation(j.get('methode'), j.get('dossier'), j.get('python')); return self.envoie(200, {'ok': True})
            if s == ['api', 'moteur_etat']:
                m = lit().get('methode')
                if not moteurs.MOTEURS.get(m, {}).get('externe'): raise ValueError('moteur externe inconnu')
                return self.envoie(200, diagnostic.moteur(m, moteurs))
            if s == ['api', 'moteur_gerer']:
                j = lit(); m, a = j.get('methode'), j.get('action')
                if not moteurs.MOTEURS.get(m, {}).get('externe'): raise ValueError('moteur externe inconnu')
                if a == 'taille': t, fini = gestion.taille(m); return self.envoie(200, {'octets': t, 'complet': fini})
                if a == 'version': return self.envoie(200, gestion.en_ligne(m))
                if a not in gestion.ACTIONS: raise ValueError('action inconnue')
                if j.get('confirme') is not True: raise ValueError('confirmation requise')
                if calcul_en_cours(): raise ValueError('un calcul est en cours, attends sa fin')
                if a == 'vider': return self.envoie(200, en_fond('_installation', 'installation-' + m, [str(T / 'gestion.py'), m, a]))
                return self.envoie(200, {'texte': gestion.ACTIONS[a](m)})
            if s == ['api', 'moteur_dependances']: return self.envoie(200, {'dependances': installe.dependances(lit().get('methode'))})
            if s == ['api', 'anny_installer']: return self.envoie(200, en_fond('_installation', 'installation-anny', [str(T / 'anny_corps.py'), '--installer']))
            if s == ['api', 'moteur_installer']:
                j = lit(); m, cle = j.get('methode'), j.get('cle'); C = installe.commandes_prevues(m, cle)
                if not j.get('confirme'): return self.envoie(200, {'commandes': C})
                return self.envoie(200, en_fond('_installation', 'installation-' + m, [str(T / 'installe.py'), m, cle]))
            if s == ['api', 'moteur_preset']:
                j = lit(); moteurs.garde_preset(j.get('methode'), j.get('nom'), j.get('valeurs'), confirme=j.get('confirme', False)); return self.envoie(200, {'ok': True})
            if s[:2] == ['api', 'mesures'] and len(s) == 3:
                R = S.SORTIE / nom_ok(s[2])
                if not (R / 'reglages.json').exists(): raise ValueError('inconnu')
                mesures.ecrit(R, lit()); return self.envoie(200, mesures.etat(R))
            if s == ['api', 'log']:                                  # erreurs de la page elle-meme
                j = lit(); erreurs.note('erreur', 'page', str(j.get('message'))[:500], str(j.get('detail') or '')[:3000]); return self.envoie(200, {})
            if s == ['api', 'memoire']: return self.envoie(200, libere(lit()))
            if s[:2] == ['api', 'verifie'] and len(s) == 3:
                j = lit(); return self.envoie(200, verif.verifie(S.SORTIE / nom_ok(s[2]), j.get('methode'), j.get('valeurs')))
            if s[:2] == ['api', 'banc'] and len(s) == 3: return self.envoie(200, banc_lance(nom_ok(s[2]), lit()))
            if s[:2] == ['api', 'banc_classement'] and len(s) == 3: return self.envoie(200, banc.classe(S.SORTIE / nom_ok(s[2]), lit().get('ordre') or []))
            if s[:2] == ['api', 'moteur_config'] and len(s) == 3:
                R = S.SORTIE / nom_ok(s[2]); j = lit(); m = j.get('methode')
                if not (R / 'reglages.json').exists() or m not in moteurs.MOTEURS: raise ValueError('inconnu')
                moteurs.garde(R, m, j.get('valeurs')); return self.envoie(200, {'ok': True})
            if s[:2] == ['api', 'generation'] and len(s) == 3:      # remet une generation conservee a l'ecran, sans calcul
                R = S.SORTIE / nom_ok(s[2]); j = lit(); m = j.get('methode')
                if not (R / 'reglages.json').exists(): raise ValueError('personne inconnue')
                if not TACHE['fini'] or not EXTERNE['fini']: raise ValueError('un calcul est en cours, attends sa fin')
                pile.abrite(R)
                with VC, S.VERROU: v = splats_choix.reprendre(R, m, j.get('id'))
                moteurs.garde(R, m, moteurs.relu(m, v)); return self.envoie(200, {'ok': True})
            if s[:2] == ['api', 'moteur'] and len(s) == 3: return self.envoie(200, moteur_externe(nom_ok(s[2]), lit()))
            if s[:2] == ['api', 'coiffure'] and len(s) == 3:      # reglages : gardes, et cheveux.abc refait
                R = S.SORTIE / nom_ok(s[2]); r = coiffure.valide(lit())
                if not (R / 'cheveux' / 'meches.npz').exists(): raise ValueError('pas encore de cheveux en mèches')
                with VC: coiffure.garder(R, reglages=r); coiffure.exporte(R)
                return self.envoie(200, {'ok': True})
            if s[:2] == ['api', 'coiffer'] and len(s) == 3:       # change de coiffure
                src = str(lit()['source'])
                if not re.fullmatch(r'photo|usc:\d+', src): raise ValueError('coiffure inconnue')
                R = S.SORTIE / nom_ok(s[2])
                if not (R / 'reglages.json').exists(): raise ValueError('personne inconnue')
                with VC: r = subprocess.run([S.W, '-I', '-W', 'ignore', '-X', 'utf8', str(T / 'groom.py'), str(R), src], capture_output=True, text=True, encoding='utf-8', errors='replace', env=S.ENV)
                return self.envoie(200, {'ok': not r.returncode, 'texte': (r.stdout + r.stderr).strip()[-300:]})
            if s[:2] == ['api', 'fondu'] and len(s) == 3:         # largeur du fondu entre les zones de forme ; les curseurs sont refaits a la reouverture
                R = S.SORTIE / nom_ok(s[2])
                if not (R / 'reglages.json').exists(): raise ValueError('personne inconnue')
                (R / 'fondu.json').write_text(json.dumps({'mm': min(max(float(lit()['mm']), 2.), 40.)}))
                return self.envoie(200, {'ok': True})
            if s[:2] == ['api', 'versions'] and len(s) == 3:      # garder, remettre ou supprimer une version
                R = S.SORTIE / nom_ok(s[2]); j = lit(); a = j.get('action')
                if not (R / 'reglages.json').exists(): raise ValueError('personne inconnue')
                if not TACHE['fini'] and TACHE['nom'] == R.name: raise ValueError('un calcul est en cours pour cette personne')
                with VC:
                    if a == 'garder': r = {'id': versions.garder(R, j.get('nom') or 'Version gardée', False, j.get('etat'), j.get('image'))}
                    elif a == 'remettre':
                        with S.VERROU: r = {'etat': versions.remettre(R, str(j.get('id')), j.get('etat'), j.get('image'))}
                    elif a == 'supprimer': versions.supprimer(R, str(j.get('id'))); r = {}
                    else: raise ValueError('action inconnue')
                return self.envoie(200, {**r, 'versions': versions.liste(R)})
            if s[:2] == ['api', 'matiere'] and len(s) == 3:       # image fournie pour une carte de peau, d'yeux, de cils
                import matieres; R = S.SORTIE / nom_ok(s[2]); j = lit()
                if not (R / 'textures').is_dir(): raise ValueError('personne inconnue')
                f = matieres.garder_image(R, str(j.get('carte')), j.get('image')); return self.envoie(200, {'url': f'/tetes/{R.name}/textures/perso/{f.name}?{f.stat().st_mtime_ns}'})
            if s[:2] == ['api', 'calques'] and len(s) == 3:       # melange de textures peint dans la page
                R = S.SORTIE / nom_ok(s[2])
                if not (R / 'textures/albedo.png').exists(): raise ValueError('personne inconnue')
                with VC: textures_choix.garder_calques(R, lit())
                return self.envoie(200, {'ok': True})
            if s[:2] in (['api', 'splats'], ['api', 'texture'], ['api', 'pixel3dmm']) and len(s) == 3:      # methode choisie pour une tete deja faite : rien d'autre n'est recalcule
                R = S.SORTIE / nom_ok(s[2])
                if not (R / 'reglages.json').exists(): raise ValueError('personne inconnue')
                if not TACHE['fini'] or not EXTERNE['fini']: raise ValueError('un calcul est en cours, attends sa fin')
                j = lit(); m = j.get('methode'); c = {'splats': ['splats_choix.py', R, m, json.dumps(splats_choix.options(m, j.get('valeurs'))) if m in splats_choix.METHODES else ''], 'texture': ['textures_choix.py', R, m], 'pixel3dmm': ['formes.py', R]}[s[1]]
                if m not in {'splats': splats_choix, 'texture': textures_choix}.get(s[1], splats_choix).METHODES and s[1] != 'pixel3dmm': raise ValueError('méthode inconnue')
                if s[1] == 'splats': controle(R, m, splats_choix.options(m, j.get('valeurs')))
                with VC: r = subprocess.run([S.W, '-I', '-W', 'ignore', '-X', 'utf8', str(T / c[0]), *map(str, c[1:])], capture_output=True, text=True, encoding='utf-8', errors='replace', env=S.ENV)
                if r.returncode: erreurs.note('erreur', f'{s[1]} {m} ({R.name})', f'calcul en échec (code {r.returncode})', r.stdout + r.stderr)
                return self.envoie(200, {'ok': not r.returncode, 'texte': (r.stdout + r.stderr).strip()[-300:]})
            if s[:2] == ['api', 'remplir'] and len(s) == 3:       # zones vides de la peau prises sur un autre moteur, cree d'abord s'il manque
                R = S.SORTIE / nom_ok(s[2]); m = lit().get('moteur')
                if not (R / 'reglages.json').exists(): raise ValueError('personne inconnue')
                if m not in ('avatar', 'facelift'): raise ValueError('moteur inconnu')
                if not TACHE['fini'] or not EXTERNE['fini']: raise ValueError('un calcul est en cours, attends sa fin')
                with VC: r = subprocess.run([S.W, '-I', '-W', 'ignore', '-X', 'utf8', str(T / 'remplir_texture.py'), str(R), m], capture_output=True, text=True, encoding='utf-8', errors='replace', env=S.ENV)
                if r.returncode: erreurs.note('erreur', f'remplissage {m} ({R.name})', f'calcul en échec (code {r.returncode})', r.stdout + r.stderr); raise ValueError((r.stdout + r.stderr).strip()[-300:] or 'calcul en échec')
                return self.envoie(200, {'ok': True, 'url': f'/tetes/{R.name}/remplissage/{m}/', 'texte': r.stdout.strip()[-300:]})
            if s[:2] == ['api', 'agrandit'] and len(s) == 3: return self.envoie(200, agrandit(nom_ok(s[2]), lit()))
            if s[:2] == ['api', 'orbite'] and len(s) == 3: return self.envoie(200, orbite(nom_ok(s[2]), lit()))
            if s[:2] == ['api', 'segment_depot'] and len(s) == 4: return self.envoie(200, segment_depot(nom_ok(s[2]), s[3], b))
            if s[:2] == ['api', 'labo_depot'] and len(s) == 4: return self.envoie(200, labo_depot(nom_ok(s[2]), s[3], b))
            if s == ['api', 'labo_visages']: return self.envoie(200, labo_visages((lit().get('noms') or [])[:12]))
            if s[:2] == ['api', 'labo'] and len(s) == 3: return self.envoie(200, labo_(nom_ok(s[2]), lit()))
            if s[:2] == ['api', 'segment'] and len(s) == 3: return self.envoie(200, segment(nom_ok(s[2]), lit()))
            if s[:2] == ['api', 'carte_poils'] and len(s) == 3: return self.envoie(200, carte_poils(nom_ok(s[2]), b))
            if s[:2] == ['api', 'inspecte'] and len(s) == 3: return self.envoie(200, inspecte(nom_ok(s[2]), lit()))
            if s[:2] == ['api', 'mix'] and len(s) == 3: return self.envoie(200, mix(nom_ok(s[2]), lit()))
            if s[:2] == ['api', 'fix'] and len(s) == 3:           # fix de topologie : ranges a part, la tete ne change pas
                import fix_tete; R = S.SORTIE / nom_ok(s[2]); q_ = lit(); k = q_.get('cle')
                if not (R / 'reglages.json').exists(): raise ValueError('personne inconnue')
                if k not in (*fix_tete.TETE, *fix_tete.SPLATS): raise ValueError('fix inconnu')
                if k in fix_tete.PHOTOS: f_ = R / 'fix' / k / 'photos.json'; L_ = [{'chemin': str(une_photo(p['chemin'])), 'focale': str(p.get('focale') or 'auto')} for p in q_.get('photos') or []]; f_.parent.mkdir(parents=True, exist_ok=True); f_.write_text(json.dumps(L_, ensure_ascii=False), encoding='utf-8')
                if not TACHE['fini'] or not EXTERNE['fini']: raise ValueError('un calcul est en cours, attends sa fin')
                with VC: r = subprocess.run([S.W, '-I', '-W', 'ignore', '-X', 'utf8', str(T / 'fix_tete.py'), str(R), k], capture_output=True, text=True, encoding='utf-8', errors='replace', env=S.ENV)
                if r.returncode: erreurs.note('erreur', f'{k} ({R.name})', f'calcul en échec (code {r.returncode})', r.stdout + r.stderr); raise ValueError((r.stderr or r.stdout).strip()[-300:] or 'calcul en échec')
                return self.envoie(200, {'ok': True, 'url': f'/tetes/{R.name}/fix/{k}/'})
            if s[:2] == ['api', 'axe'] and len(s) in (2, 3):      # pivot des deformations : une tete calculee, ou un nuage envoye tel quel
                R = S.SORTIE / nom_ok(s[2]) if len(s) == 3 else None
                if R and not (R / 'reglages.json').exists(): raise ValueError('personne inconnue')
                if not TACHE['fini'] or not EXTERNE['fini']: raise ValueError('un calcul est en cours, attends sa fin')
                with VC, tempfile.TemporaryDirectory() as d:
                    f = R or Path(d) / 'nuage.splat'
                    if not R:
                        if not b or len(b) % 32: raise ValueError('splat incomplet')
                        f.write_bytes(b)
                    r = subprocess.run([S.W, '-I', '-W', 'ignore', '-X', 'utf8', str(T / 'axe_visage.py'), str(f)], capture_output=True, text=True, encoding='utf-8', errors='replace', env=S.ENV)
                a = next((l[4:] for l in r.stdout.splitlines() if l.startswith('AXE=')), None)
                if r.returncode or not a: raise ValueError((r.stderr or r.stdout).strip()[-300:] or 'calcul en échec')
                return self.envoie(200, json.loads(a))
            if s[:2] == ['api', 'details'] and len(s) == 3:       # cheveux, iris : ranges a part, la tete ne change pas
                import details_tete; R = S.SORTIE / nom_ok(s[2]); k, a = details_tete.valide(lit())
                if not (R / 'reglages.json').exists(): raise ValueError('personne inconnue')
                if not TACHE['fini'] or not EXTERNE['fini']: raise ValueError('un calcul est en cours, attends sa fin')
                with VC: r = subprocess.run([S.W, '-I', '-W', 'ignore', '-X', 'utf8', str(T / 'details_tete.py'), str(R), *a], capture_output=True, text=True, encoding='utf-8', errors='replace', env=S.ENV)
                if r.returncode: erreurs.note('erreur', f'{k} ({R.name})', f'calcul en échec (code {r.returncode})', r.stdout + r.stderr); raise ValueError((r.stdout + r.stderr).strip()[-300:] or 'calcul en échec')
                return self.envoie(200, {'ok': True, 'url': f'/tetes/{R.name}/details/{k}/'})
            if s[:2] == ['api', 'fusion_direct'] and len(s) == 3:       # ingredients de la fusion, pour les curseurs et le pinceau de la page
                R = S.SORTIE / nom_ok(s[2])
                if not (R / 'reglages.json').exists(): raise ValueError('personne inconnue')
                if not TACHE['fini'] or not EXTERNE['fini']: raise ValueError('un calcul est en cours, attends sa fin')
                o = splats_choix.options('fusion', lit().get('valeurs'))
                with VC: E = [splats_choix.source(R, o[k]) for k in ('base', 'visage')]; r = subprocess.run([S.W, '-I', '-W', 'ignore', '-X', 'utf8', str(T / 'splats_fusion.py'), 'direct', str(R), *map(str, E), json.dumps(o)], capture_output=True, text=True, encoding='utf-8', errors='replace', env=S.ENV)
                if r.returncode: raise ValueError((r.stdout + r.stderr).strip().splitlines()[-1][-300:])
                f = R / 'studio/fusion_masque.png'; return self.envoie(200, {'url': f'/tetes/{R.name}/studio/', 'masque': f'/tetes/{R.name}/studio/{f.name}?{f.stat().st_mtime_ns}' if f.is_file() else ''})
            if s[:2] == ['api', 'splats_mesh'] and len(s) == 3:         # nuage -> mesh avec UV et texture, garde dans conversion/
                R = S.SORTIE / nom_ok(s[2]); j = lit(); k = j.get('source'); v = j.get('valeurs') or {}
                if not (R / 'reglages.json').exists(): raise ValueError('personne inconnue')
                if not TACHE['fini'] or not EXTERNE['fini']: raise ValueError('un calcul est en cours, attends sa fin')
                if k not in splats_choix.SOURCES: raise ValueError('nuage inconnu')
                o = splats_choix.options_mesh(v); pile.abrite(R)
                D = R / 'conversion'; D.mkdir(exist_ok=True); f = D / f'splats_{k}.glb'; tmp = D / f'splats_{k}.partiel.glb'
                with VC: r = subprocess.run([S.W, '-I', '-W', 'ignore', '-X', 'utf8', str(T / 'splats_mesh.py'), str(R), str(splats_choix.source(R, k)), str(tmp), json.dumps(o)], capture_output=True, text=True, encoding='utf-8', errors='replace', env=S.ENV)
                if r.returncode or not tmp.is_file(): erreurs.note('erreur', f'splats en mesh {k} ({R.name})', f'calcul en échec (code {r.returncode})', r.stdout + r.stderr); raise ValueError(((r.stdout + r.stderr).strip().splitlines() or ['calcul en échec'])[-1][-300:])
                os.replace(tmp, f); i = tmp.with_suffix('.json'); st = json.loads(i.read_text(encoding='utf-8')); os.replace(i, f.with_suffix('.json')); return self.envoie(200, {'url': f'/tetes/{R.name}/conversion/{f.name}', 'nom': f.name, 'octets': f.stat().st_size, **st})
            if s[:2] == ['api', 'topologie'] and len(s) == 3:           # tete -> topologie MHR ou MetaHuman, avec ses textures, gardee dans topologie/<sorte>/
                R = S.SORTIE / nom_ok(s[2]); j = lit(); t = j.get('vers'); k = j.get('source')
                if not (R / 'reglages.json').exists(): raise ValueError('personne inconnue')
                if not TACHE['fini'] or not EXTERNE['fini']: raise ValueError('un calcul est en cours, attends sa fin')
                if t not in topologie.NOMS: raise ValueError('topologie inconnue')
                if k != 'mesh' and k not in splats_choix.SOURCES: raise ValueError('nuage inconnu')
                if m := topologie.manque(t): raise ValueError('il manque : ' + ', '.join(m))
                o = topologie.options(j.get('valeurs')); pile.abrite(R); D = R / 'topologie' / t; tmp = R / 'topologie' / f'{t}.partiel'; vieux = R / 'topologie' / f'{t}.avant'
                with VC:
                    for x in (tmp, vieux): shutil.rmtree(x, ignore_errors=True)
                    r = subprocess.run([S.W, '-I', '-W', 'ignore', '-X', 'utf8', str(T / 'topologie.py'), str(R), t, str(tmp), json.dumps(o), *([] if k == 'mesh' else [str(splats_choix.source(R, k))])], capture_output=True, text=True, encoding='utf-8', errors='replace', env=S.ENV)
                    if r.returncode or not topologie.fichiers(tmp, t): shutil.rmtree(tmp, ignore_errors=True); erreurs.note('erreur', f'topologie {t} ({R.name})', f'calcul en échec (code {r.returncode})', r.stdout + r.stderr); raise ValueError(((r.stdout + r.stderr).strip().splitlines() or ['calcul en échec'])[-1][-300:])
                    i = tmp / 'infos.json'; st = {**json.loads(i.read_text(encoding='utf-8')), 'nuage': None if k == 'mesh' else k}; i.write_text(json.dumps(st, ensure_ascii=False), encoding='utf-8')
                    if D.exists(): os.replace(D, vieux)                 # l'ancien resultat ne part que si le nouveau est entier
                    os.replace(tmp, D); shutil.rmtree(vieux, ignore_errors=True)
                return self.envoie(200, decrit_topologie(R)[t])
            if s[:2] == ['api', 'fusion_masque'] and len(s) == 3:       # masque peint : une image grise, ou rien pour l'effacer
                R = S.SORTIE / nom_ok(s[2]); f = R / 'studio/fusion_masque.png'; d = lit().get('image')
                if not (R / 'studio').is_dir(): raise ValueError('personne inconnue')
                if not d: f.unlink(missing_ok=True); return self.envoie(200, {'ok': True})
                import base64
                if not isinstance(d, str) or not d.startswith('data:image/png;base64,') or len(d) > 20_000_000: raise ValueError('image attendue')
                with Image.open(io.BytesIO(base64.b64decode(d.split(',', 1)[1], validate=True))) as i:
                    if i.width * i.height > 40_000_000: raise ValueError('image trop grande')
                    i.convert('L').save(f)
                return self.envoie(200, {'ok': True})
            if s[:2] == ['api', 'ressemblance'] and len(s) == 3:  # chaque methode rendue a l'angle des photos, puis notee (visage ArcFace, ecart percu, contour)
                R = S.SORTIE / nom_ok(s[2])
                if not (R / 'reglages.json').exists(): raise ValueError('personne inconnue')
                if not TACHE['fini']: raise ValueError('un calcul est en cours, attends sa fin')
                with VC: r = subprocess.run([S.W, '-I', '-W', 'ignore', '-X', 'utf8', str(T / 'comparer_methodes.py'), R.name], capture_output=True, text=True, encoding='utf-8', errors='replace', env=S.ENV)
                return self.envoie(200, {'ok': not r.returncode, 'texte': (r.stdout + r.stderr).strip()[-300:], 'notes': splats_choix.notes(R)})
            if s[:2] == ['api', 'yeux'] and len(s) == 3:          # iris choisi : les yeux sont refaits, le reste ne bouge pas
                R = S.SORTIE / nom_ok(s[2]); v = yeux_choix.valide(lit())
                if not (R / 'reglages.json').exists(): raise ValueError('personne inconnue')
                if not TACHE['fini'] and TACHE['nom'] == R.name: raise ValueError('un calcul est en cours pour cette personne')
                with VC: r = subprocess.run([S.W, '-I', '-W', 'ignore', '-X', 'utf8', str(T / 'yeux_choix.py'), str(R), json.dumps(v)], capture_output=True, text=True, encoding='utf-8', errors='replace', env=S.ENV)
                return self.envoie(200, {'ok': not r.returncode, 'texte': (r.stdout + r.stderr).strip()[-300:]})
            if s[:2] == ['api', 'controle'] and len(s) == 3:
                nom = nom_ok(s[2]); p = une_photo(lit()['photo']); r = subprocess.run([S.W, '-I', '-X', 'utf8', str(T / 'controle_photo.py'), str(S.SORTIE / nom), nom, str(p)], capture_output=True, text=True, encoding='utf-8', errors='replace', env=S.ENV)
                return self.envoie(200, {'ok': not r.returncode, 'texte': (r.stdout if not r.returncode else r.stdout + r.stderr).strip()[-800:], 'image': f'/tetes/{nom}/controle/{p.stem}.jpg'})
            if s[:2] == ['api', 'juge_auto'] and len(s) == 3:     # meilleur reglage de forme selon les juges ; la page l'applique avec les curseurs
                nom = nom_ok(s[2]); R = S.SORTIE / nom; j = lit(); q = str(j.get('selon', 'deux')); _, raw, _, _ = S.dossiers(nom)
                if q not in ('deux', 'face-alignment', 'mediapipe'): raise ValueError('juge inconnu')
                for c in ([] if (raw / 'juge_points.json').exists() else [['juge.py', R]]) + [['juge_auto.py', R, q]]:
                    r = subprocess.run([S.W, '-I', '-W', 'ignore', '-X', 'utf8', str(T / c[0]), *map(str, c[1:])], capture_output=True, text=True, encoding='utf-8', errors='replace', env=S.ENV)
                    if r.returncode: raise ValueError('juge : ' + (r.stdout + r.stderr).strip()[-300:])
                return self.envoie(200, json.loads(r.stdout.strip().splitlines()[-1]))
            if s[:2] == ['api', 'juge'] and len(s) == 3:          # juge independant : valeurs par zone, sans rien changer
                nom = nom_ok(s[2]); r = subprocess.run([S.W, '-I', '-W', 'ignore', '-X', 'utf8', str(T / 'juge.py'), str(S.SORTIE / nom), json.dumps(lit().get('expression') or {})], capture_output=True, text=True, encoding='utf-8', errors='replace', env=S.ENV)
                if r.returncode: raise ValueError('juge : ' + (r.stdout + r.stderr).strip()[-300:])
                return self.envoie(200, json.loads(r.stdout.strip().splitlines()[-1]))
            if s[:2] == ['api', 'menton'] and len(s) == 3:         # hauteur du menton choisie au curseur (mm) ; null = valeur proposee par le juge
                nom = nom_ok(s[2]); R = S.SORTIE / nom; mm = lit().get('mm')
                if mm is not None: mm = float(mm)
                if not TACHE['fini'] and TACHE['nom'] == nom: raise ValueError('un calcul est en cours pour cette personne')
                _, raw, _, _ = S.dossiers(nom)
                with VC: r = subprocess.run([S.W, '-I', '-W', 'ignore', '-X', 'utf8', str(T / 'menton.py'), str(raw), str(R), json.dumps({'mm': mm})], capture_output=True, text=True, encoding='utf-8', errors='replace', env=S.ENV)
                return self.envoie(200, {'ok': not r.returncode, 'texte': (r.stdout + r.stderr).strip()[-300:]})
            if s[:2] == ['api', 'conversion'] and len(s) == 3: return self.envoie(200, convertit(s[2], lit()))
            if s[:2] == ['api', 'metahuman'] and len(s) == 3:
                nom = nom_ok(s[2]); r = subprocess.run([S.W, '-I', '-X', 'utf8', str(T / 'export_metahuman.py'), str(S.SORTIE / nom), nom, json.dumps(lit().get('expression') or {})], capture_output=True, text=True, encoding='utf-8', errors='replace', env=S.ENV); M = S.SORTIE / nom / 'metahuman'
                return self.envoie(200, {'ok': not r.returncode, 'sortie': (r.stdout + r.stderr).strip()[-400:], 'fichiers': [{'nom': f.name, 'mo': round(f.stat().st_size / 1e6, 1), 'url': f'/tetes/{nom}/metahuman/{f.name}'} for f in sorted(M.glob('*.glb'))] if M.exists() and not r.returncode else []})
            self.envoie(404, {'erreur': 'introuvable'})
        except ConnectionError: self.close_connection = True
        except Exception as e:
            if not isinstance(e, ValueError): erreurs.note('erreur', f'POST {unquote(self.path)[:100]}', f'{type(e).__name__}: {e}', e)     # la trace complete
            self.envoie(400 if isinstance(e, ValueError) else 500, {'erreur': str(e) or type(e).__name__})


if __name__ == '__main__':
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8780
    class Serveur(S.ThreadingHTTPServer): request_queue_size = 128; daemon_threads = True; allow_reuse_address = False
    srv = Serveur(('127.0.0.1', port), A); FILE['port'] = port; file_()      # la file ne part qu'une fois le port obtenu
    print(f'atelier : http://127.0.0.1:{port}/', flush=True); srv.serve_forever()
