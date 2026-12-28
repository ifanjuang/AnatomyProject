"""La pile de calques d'une personne : ce qu'on a calcule, avec quoi, et ce qui depend de quoi. Voir docs/CALQUES.md.
<tete>/pile/pile.json      calques, reglages, resultats, annuler / refaire, versions
<tete>/pile/objets/        fichiers des resultats, nommes par leur contenu : dupliquer un calque ne copie rien, deux resultats identiques ne prennent qu'une place
Un resultat fait par l'ancien ecran est repris la ou il est, sans copie ; abrite() le met a l'abri avant tout calcul qui le remplacerait.
L'etat d'un calque n'est jamais enregistre : il se deduit de ce qu'il demande et de ce que son resultat a utilise."""
import contextlib, copy, hashlib, json, os, shutil, time, uuid
from pathlib import Path
import moteurs, nuage_libre, splats_choix, topologie
from generations import empreinte

# sorte de calque : roles des calques utilises. Les sortes sans calcul sont reprises de l'ancien ecran, leur calcul par calque viendra ensuite
SORTES = {'splats': (), 'fusion': ('base', 'visage'), 'net': ('source',), 'tete_corps': ('source',), 'splats_mesh': ('source',), 'topologie': ('source',), 'mesh': (), 'cheveux': (), 'corps': ()}
FIXES = ('mesh', 'cheveux', 'corps')
SOURCES = ('splats', 'fusion', 'net')                                  # un nuage pose sur la photo, utilisable par un autre calque
EDITION = ('nom', 'moteur', 'reglages', 'masque', 'utilise', 'montre', 'visible', 'verrou', 'corbeille')      # ce que « annuler » remet
PAS = 50


def moteurs_splats(): return [m for m in moteurs.MOTEURS if m not in splats_choix.MIX and (m in splats_choix.METHODES or m in nuage_libre.SORTIES)]


def options(sorte, m, o):
    if sorte in FIXES: return dict(o or {})
    if sorte == 'splats_mesh': return splats_choix.options_mesh(o)
    if sorte == 'topologie': return topologie.options(o)
    v = splats_choix.options(m, o); return {k: x for k, x in v.items() if k not in SORTES[sorte]}


def cle(*x): return hashlib.sha256(json.dumps(x, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def repere(R):
    """ce qui, en changeant, met tous les calques en retard : la photo principale et sa camera"""
    R = Path(R)
    for raw in sorted(R.glob('travail/9F-bake-uv-*')):
        try: pr = json.loads((raw / 'forme.json').read_text(encoding='utf-8'))['principale']; return cle(pr, empreinte(raw / pr / 'cam_tete.npz')['sha256'])
        except (OSError, KeyError, ValueError): continue
    try: rg = json.loads((R / 'reglages.json').read_text(encoding='utf-8'))
    except (OSError, ValueError): return ''
    return cle(rg.get('principale'), rg.get('vues'))


# ---------- fichier de la pile
def vide(): return {'version': 1, 'calques': [], 'passe': [], 'futur': [], 'versions': [], 'oublies': []}


def lit(R):
    f = Path(R) / 'pile/pile.json'
    if not f.is_file(): return vide()
    P = json.loads(f.read_text(encoding='utf-8'))
    if P.get('version') != 1: raise ValueError('pile de calques faite par une version plus récente de l’atelier')
    return {**vide(), **P}


@contextlib.contextmanager
def ouverte(R):
    """la pile, relue puis ecrite d'un bloc ; le verrou vaut aussi entre le serveur et le calcul, qui sont deux programmes"""
    D = Path(R) / 'pile'; D.mkdir(exist_ok=True); v = D / 'verrou'; fin = time.time() + 20; jeton = f'{os.getpid()} {uuid.uuid4().hex}'
    while True:
        try:
            with open(v, 'x') as f: f.write(jeton)
            break
        except (FileExistsError, PermissionError):
            try:
                if time.time() - v.stat().st_mtime > 120: v.unlink(); continue      # laisse par un programme arrete
            except OSError: pass
            if time.time() > fin: raise ValueError('la pile est occupée, réessaie')
            time.sleep(.05)
    try:
        P = lit(R); avant = json.dumps(P, ensure_ascii=False); yield P; apres = json.dumps(P, indent=1, ensure_ascii=False)
        if json.dumps(P, ensure_ascii=False) != avant: t = D / 'pile.json.tmp'; t.write_text(apres, encoding='utf-8'); os.replace(t, D / 'pile.json')
    finally:
        with contextlib.suppress(OSError):
            if v.read_text() == jeton: v.unlink()


def deverrouille(R):
    """apres la fin d'un calcul : retire le verrou qu'il a pu laisser en etant arrete"""
    v = Path(R) / 'pile/verrou'
    with contextlib.suppress(OSError):
        if v.read_text().split()[0] != str(os.getpid()): v.unlink()


def trouve(P, i, poubelle=False):
    c = next((c for c in P['calques'] if c['id'] == i), None)
    if not c or c.get('corbeille') and not poubelle: raise ValueError('calque inconnu')
    return c


def resultat(c, i=None):
    i = i or c.get('montre'); return next((r for r in c['resultats'] if r['id'] == i), None)


# ---------- fichiers des resultats
def chemin(R, f):
    """fichier d'un resultat, ou None s'il a ete remplace par l'ancien ecran avant d'etre a l'abri"""
    R = Path(R); p = R / 'pile/objets' / (f['sha'] + Path(f['nom']).suffix)
    if p.is_file(): return p
    if not f.get('place'): return None
    p = R / f['place']
    try: s = p.stat()
    except OSError: return None
    return p if [s.st_size, s.st_mtime_ns] == [f['octets'], f['date']] else None


def range_(R, p, nom=None):
    """met un fichier dans pile/objets"""
    p = Path(p); e = empreinte(p); D = Path(R) / 'pile/objets'; D.mkdir(parents=True, exist_ok=True); nom = nom or p.name; q = D / (e['sha256'] + Path(nom).suffix)
    if not q.is_file():
        t = D / f'{uuid.uuid4().hex}.tmp'
        try:
            shutil.copy2(p, t)                                           # copie et non lien : l'ancien ecran recrit certains fichiers sur place
            if empreinte(t)['sha256'] != e['sha256']: raise ValueError(f'{nom} a changé pendant la copie')
            os.replace(t, q)
        finally: t.unlink(missing_ok=True)
    return {'nom': nom, 'sha': e['sha256'], 'octets': e['octets']}


def en_place(R, p):
    p = Path(p); s = p.stat(); return {'nom': p.name, 'sha': empreinte(p)['sha256'], 'octets': s.st_size, 'date': s.st_mtime_ns, 'place': p.relative_to(R).as_posix()}


def abrite(R):
    """copie les resultats encore a la place de l'ancien ecran, avant un calcul qui peut les remplacer"""
    if not (Path(R) / 'pile/pile.json').is_file(): return 0
    n = 0
    with ouverte(R) as P:
        for c in P['calques']:
            if c['sorte'] in FIXES: continue
            for r in c['resultats']:
                for k, f in r['fichiers'].items():
                    if f.get('place') and (p := chemin(R, f)): r['fichiers'][k] = range_(R, p, f['nom']); n += 1
    return n


def publies(R, m):
    """fichiers qu'un moteur laisse dans <tete>/splats, par role"""
    R = Path(R); F = {}
    if m in splats_choix.METHODES:
        for role, n in zip(('nuage', 'complement'), splats_choix.METHODES[m][1]):
            if (p := R / 'splats' / f'{n}.ply').is_file(): F[role] = p
    elif m in moteurs.POSES and (p := R / 'splats' / f'{moteurs.POSES[m][0]}.ply').is_file():
        F['nuage'] = p; q = R / 'splats/externe' / m / 'sortie' / f'{moteurs.POSES[m][0]}_camera.ply'
        if q.is_file() and q.stat().st_mtime >= p.stat().st_mtime: F['camera'] = q      # tete sans mesh : meme nuage, dans la camera de la photo
    elif p := nuage_libre.trouve(R, m): F['nuage'] = p
    return F if 'nuage' in F else {}


def pose(m): return m in splats_choix.METHODES or m in moteurs.POSES


# ---------- reprise des personnes existantes
def existants(R):
    """(sorte, moteur, fichiers, reglages, {role: moteur utilise}) de tout ce que l'ancien ecran a deja fait"""
    R = Path(R); j = R / 'splats/choix.json'
    try: ch = json.loads(j.read_text(encoding='utf-8'))
    except (OSError, ValueError): ch = {}
    L = []; sap = 'sapiens' if 'affiner' in (ch.get('sapiens') or {}) else 'sapiens1'
    for m in moteurs_splats():
        if m in ('sapiens', 'sapiens1') and m != sap: continue            # ils ecrivent le meme fichier : seul le dernier calcule est la
        if F := publies(R, m): L.append(('splats', m, F, ch.get(m) or (moteurs.dernier(R, m) or {}).get('valeurs') or {}, {}))
    for m in splats_choix.MIX:
        if F := publies(R, m): o = ch.get(m) or {}; L.append((m, m, F, o, {k: o.get(k) for k in SORTES[m]}))
    for k, n in splats_choix.SOURCES.items():
        if (p := R / 'conversion' / f'splats_{k}.glb').is_file():
            try: st = json.loads(p.with_suffix('.json').read_text(encoding='utf-8'))
            except (OSError, ValueError): st = {}
            L.append(('splats_mesh', 'splats_mesh', {'mesh': p}, {x: st[x] for x in ('texture',) if x in st}, {'source': k}))
    for s, p in (('mesh', R / 'textures/albedo.png'), ('cheveux', R / 'cheveux/meches.glb'), ('corps', R / 'corps/corps.glb')):
        if p.is_file(): L.append((s, s, {'temoin': p}, {}, {}))
    for t in topologie.NOMS:
        if F := topologie.fichiers(R / 'topologie' / t, t):
            try: st = json.loads(F['infos'].read_text(encoding='utf-8'))
            except (OSError, KeyError, ValueError): st = {}
            L.append(('topologie', t, F, st.get('options') or {}, {'source': st.get('nuage') or 'mesh'}))
    return L


NOMS = {'mesh': 'Head', 'cheveux': 'Hair strands', 'corps': 'Body', 'splats_mesh': 'Textured mesh', 'topologie': 'Clean topology', 'fusion': 'Head merge', 'net': 'Sharper splats', 'tete_corps': 'Head and body'}


def nom_libre(P, n):
    pris = {c['nom'] for c in P['calques'] if not c.get('corbeille')}; i = 2; b = n
    while n in pris: n = f'{b} {i}'; i += 1
    return n


def neuf(P, sorte, m, nom=None, **k):
    n = nom or NOMS.get(sorte) or moteurs.MOTEURS[m]['nom'].split(' (')[0]
    return {'id': uuid.uuid4().hex[:12], 'nom': nom_libre(P, n[:60]), 'sorte': sorte, 'moteur': m, 'reglages': {}, 'masque': None, 'utilise': [], 'resultats': [], 'montre': None, 'visible': False, 'verrou': False, 'corbeille': None, 'echec': None, **k}


def synchronise(R):
    """reprend ce que l'ancien ecran a fait ou refait depuis la derniere fois ; n'ecrit que dans pile/"""
    R = Path(R); E = existants(R)
    if not E and not (R / 'pile/pile.json').is_file(): return
    with ouverte(R) as P:
        rep = repere(R); cam = max((p.stat().st_mtime_ns for p in R.glob('travail/9F-bake-uv-*/*/cam_tete.npz')), default=0); vus = {}
        connus = {(f['sha'], c['moteur']): (c, r) for c in P['calques'] for r in c['resultats'] for f in r['fichiers'].values() if f['nom']}
        for sorte, m, F, o, U in E:
            role = next(iter(F)); p = F[role]; s = p.stat(); place = p.relative_to(R).as_posix(); marque = [s.st_size, s.st_mtime_ns]
            deja = next(((c, r) for c in P['calques'] for r in c['resultats'] if r.get('publie') == [place, *marque] and c['moteur'] == m), None)
            if deja: vus[m] = vus.get(m) or deja; continue
            if [place, *marque] in P['oublies']: continue
            if sorte in FIXES:                                             # un seul resultat, celui du disque
                c = next((c for c in P['calques'] if c['sorte'] == sorte), None)
                if not c: c = neuf(P, sorte, m, visible=sorte == 'mesh'); P['calques'].append(c)
                f = {'nom': p.name, 'sha': '', 'octets': s.st_size, 'date': s.st_mtime_ns, 'place': place}
                c['resultats'] = [{'id': uuid.uuid4().hex[:12], 'date': s.st_mtime, 'moteur': m, 'reglages': {}, 'masque': None, 'repere': rep, 'entrees': {}, 'fichiers': {role: f}, 'publie': [place, *marque]}]; c['montre'] = c['resultats'][0]['id']; vus[m] = (c, c['resultats'][0]); continue
            f = {k: en_place(R, q) for k, q in F.items()}
            if t := connus.get((f[role]['sha'], m)):      # deja connu : seulement redate
                t[1]['publie'] = [place, *marque]; vus[m] = t
                for k, x in f.items():
                    if (y := t[1]['fichiers'].get(k)) and y.get('place') and y['sha'] == x['sha']: y.update(x)
                continue
            try: v = options(sorte, m, o)
            except (ValueError, TypeError): v = options(sorte, m, {})
            c = next((c for c in P['calques'] if c.get('repris') and not c.get('corbeille') and c['moteur'] == m and (sorte != 'splats_mesh' or c.get('repris') == place)), None)
            if not c: c = neuf(P, sorte, m, repris=place); P['calques'].insert(0, c); c['visible'] = not any(x['visible'] for x in P['calques'] if x is not c and x['sorte'] != 'mesh')
            ent = {}
            for k, q in U.items():
                if x := vus.get(q) or (vus.get('sapiens1') if q == 'sapiens' else None):
                    d = (x[1].get('publie') or [0, 0, 0])[2]; ent[k] = x[1]['id'] if d <= s.st_mtime_ns else None      # source refaite depuis : en retard
                    if not any(y['role'] == k for y in c['utilise']): c['utilise'].append({'role': k, 'id': x[0]['id'], 'resultat': None})
            ms = R / 'studio/fusion_masque.png'; masque = range_(R, ms) if sorte == 'fusion' and ms.is_file() and ms.stat().st_mtime_ns <= s.st_mtime_ns else None
            r = {'id': uuid.uuid4().hex[:12], 'date': s.st_mtime, 'moteur': m, 'reglages': v, 'masque': masque, 'repere': rep if s.st_mtime_ns >= cam else '', 'entrees': ent, 'fichiers': f, 'pose': pose(m), 'publie': [place, *marque]}
            avant = resultat(c); touche = bool(c['resultats']) and (not avant or avant['reglages'] != c['reglages'] or c.get('verrou')); c['resultats'].append(r); vus[m] = (c, r)
            if not touche: c['montre'] = r['id']; c['reglages'] = copy.deepcopy(v); c['masque'] = copy.deepcopy(masque)      # un calque modifie ici garde ses reglages : le resultat est seulement ajoute


# ---------- etats
def disponible(c):
    """ce qui manque au moteur, ou une liste vide"""
    m = c['moteur']
    if c['sorte'] == 'topologie': return topologie.manque(m)
    return moteurs.manque(m) if m in moteurs.MOTEURS and moteurs.MOTEURS[m]['externe'] else []


def entree(P, u):
    """calque et resultat qu'une entree utilise maintenant ; (None, None) s'il a ete jete"""
    c = next((c for c in P['calques'] if c['id'] == u['id']), None); return (c, resultat(c, u.get('resultat'))) if c else (None, None)


def etat(R, P, c, travaux=(), rep=None):
    """(etat, cause)"""
    t = next((t for t in travaux if t['calque'] == c['id'] and t['etat'] in ('attente', 'cours')), None)
    if t: return ('running', '') if t['etat'] == 'cours' else ('queued', '')
    r = resultat(c); perdu = r and any(chemin(R, f) is None for f in r['fichiers'].values())
    if x := (c['sorte'] not in FIXES and disponible(c)): return 'unavailable', ' ; '.join(x)
    if c.get('echec'): return 'failed', c['echec']['texte']
    if not r: return 'draft', ''
    if perdu: return 'outdated', 'fichiers remplacés par l’ancien écran'
    if c['sorte'] in FIXES: return 'ready', ''
    if (r['moteur'], r['reglages'], (r.get('masque') or {}).get('sha')) != (c['moteur'], c['reglages'], (c.get('masque') or {}).get('sha')): return 'changed', ''
    if r['repere'] != (repere(R) if rep is None else rep): return 'outdated', 'photo principale ou caméra changée'
    for k in SORTES[c['sorte']]:
        u = next((u for u in c['utilise'] if u['role'] == k), None)
        if not u: return 'changed', f'il manque : {k}'
        a, q = entree(P, u)
        if not q or r['entrees'].get(k) != q['id']: return 'outdated', f'« {a["nom"]} » a changé' if a else 'calque utilisé supprimé'
    return 'ready', ''


def utilise_par(P, i): return [c for c in P['calques'] if not c.get('corbeille') and any(u['id'] == i for u in c['utilise'])]


def decrit(R, travaux=()):
    """tout ce qu'un ecran doit savoir"""
    P = lit(R); rep = repere(R); L = []
    for c in P['calques']:
        e, cause = etat(R, P, c, travaux, rep)
        L.append({**{k: c.get(k) for k in ('id', 'sorte', 'montre', *EDITION)}, 'etat': e, 'cause': cause, 'utilise_par': [x['id'] for x in utilise_par(P, c['id'])], 'calculable': c['sorte'] not in FIXES,
                  'resultats': [{**{k: r.get(k) for k in ('id', 'date', 'moteur', 'reglages', 'secondes', 'pose')}, 'octets': sum(f['octets'] for f in r['fichiers'].values()), 'fichiers': {k: f['nom'] for k, f in r['fichiers'].items()}, 'la': all(chemin(R, f) for f in r['fichiers'].values())} for r in c['resultats']]})
    return {'calques': [c for c in L if not c['corbeille']], 'corbeille': [c for c in L if c['corbeille']], 'annuler': len(P['passe']), 'refaire': len(P['futur']), 'versions': [{k: v[k] for k in ('id', 'nom', 'date')} for v in P['versions']], 'octets': sum(p.stat().st_size for p in (Path(R) / 'pile/objets').glob('*')) if (Path(R) / 'pile/objets').is_dir() else 0}


# ---------- annuler, refaire, versions
def photo(P): return copy.deepcopy([{'id': c['id'], **{k: c.get(k) for k in EDITION}} for c in P['calques']])


def remet(P, S):
    """remet la partie modifiable ; les resultats calcules entre-temps restent. Un calque ajoute depuis part dans la corbeille"""
    ici = {c['id']: c for c in P['calques']}; L = []
    for s in S:
        c = ici.pop(s['id'], None)
        if not c: continue                                                # corbeille videe depuis
        montre = c.get('montre'); c.update({k: copy.deepcopy(s[k]) for k in EDITION}); L.append(c); c['echec'] = None
        if not resultat(c): c['montre'] = montre
    for c in ici.values(): c['corbeille'] = c.get('corbeille') or time.time(); L.append(c)
    P['calques'] = L


# ---------- actions
def verifie_entree(P, c, k, i, r=None):
    if k not in SORTES[c['sorte']]: raise ValueError('entrée inconnue')
    a = trouve(P, i)
    if c['sorte'] == 'topologie' and a['sorte'] == 'mesh': pass            # la tete en mesh : deja un crane sans cheveux
    elif a['sorte'] not in SOURCES or not pose(a['moteur']): raise ValueError(f'« {a["nom"]} » ne peut pas servir ici : il faut des splats posés sur la photo')
    vus, L = set(), [i]
    while L:
        x = L.pop()
        if x == c['id']: raise ValueError('un calque ne peut pas dépendre de lui-même')
        if x not in vus: vus.add(x); L += [u['id'] for q in P['calques'] if q['id'] == x for u in q['utilise']]
    if r and not resultat(a, r): raise ValueError('résultat inconnu')
    return {'role': k, 'id': i, 'resultat': r}


def agir(R, j, occupes=()):
    """une action sur la pile ; occupes : calques en file ou en calcul. Rien ici ne lance un calcul ni n'efface un resultat, sauf « vider »"""
    a = j.get('action'); R = Path(R); dit = {}
    with ouverte(R) as P:
        avant = photo(P)
        if a in ('annuler', 'refaire'):
            de, vers = (P['passe'], P['futur']) if a == 'annuler' else (P['futur'], P['passe'])
            if not de: raise ValueError('rien à ' + a)
            vers.append(avant); remet(P, de.pop()); return dit
        if a == 'version_garder':
            v = {'id': uuid.uuid4().hex[:12], 'nom': str(j.get('nom') or 'Version')[:80], 'date': time.time(), 'pile': avant}; P['versions'].append(v); return {'id': v['id']}
        if a in ('version_remettre', 'version_supprimer'):
            v = next((v for v in P['versions'] if v['id'] == j.get('id')), None)
            if not v: raise ValueError('version inconnue')
            if a == 'version_supprimer': P['versions'].remove(v); return dit
            remet(P, v['pile'])
        elif a == 'ajouter':
            s, m = j.get('sorte'), j.get('moteur')
            if s not in SORTES or s in FIXES: raise ValueError('sorte de calque inconnue')
            m = m if s in ('splats', 'topologie') else s
            if s == 'topologie' and m not in topologie.NOMS: raise ValueError('topologie inconnue')
            if s == 'splats' and m not in moteurs_splats(): raise ValueError('moteur inconnu')
            c = neuf(P, s, m, str(j.get('nom') or '').strip() or None); c['reglages'] = options(s, m, j.get('reglages')); E = j.get('utilise') or {}
            c['utilise'] = [verifie_entree(P, c, k, E[k]) for k in SORTES[s] if E.get(k)]; c['visible'] = True; P['calques'].insert(0, c); dit = {'id': c['id']}
        elif a == 'vider':
            if j.get('confirme') is not True: raise ValueError('confirmation requise')
            if occupes: raise ValueError('un calcul est prévu ou en cours pour cette personne')      # ses fichiers ne sont encore cites par personne
            garde = {s['id'] for v in P['versions'] for s in v['pile'] if not s.get('corbeille')} | {u['id'] for c in P['calques'] if not c.get('corbeille') for u in c['utilise']}
            jete = [c for c in P['calques'] if c.get('corbeille') and c['id'] not in garde]; P['calques'] = [c for c in P['calques'] if c not in jete]
            P['oublies'] += [r['publie'] for c in jete for r in c['resultats'] if r.get('publie')]      # encore a la place de l'ancien ecran : ne pas les reprendre
            P['passe'], P['futur'] = [], []; dit = {'calques': len(jete), 'octets': nettoie(R, P)}; return dit
        else:
            c = trouve(P, j.get('id'), a == 'restaurer')
            if a in ('regler', 'entree', 'masque', 'supprimer') and c.get('verrou'): raise ValueError('calque verrouillé')
            if a in ('regler', 'entree', 'masque') and c['sorte'] in FIXES: raise ValueError('ce calque se règle encore dans l’ancien écran')
            if a == 'dupliquer':
                d = copy.deepcopy(c); d.update(id=uuid.uuid4().hex[:12], nom=nom_libre(P, c['nom'] + ' copy'), verrou=False, echec=None); d.pop('repris', None)
                if c['sorte'] in FIXES: raise ValueError('dupliquer ce calque viendra avec son propre dossier')
                for r in d['resultats']: r.pop('publie', None)
                P['calques'].insert(P['calques'].index(c), d); dit = {'id': d['id']}
            elif a == 'regler': c['reglages'] = options(c['sorte'], c['moteur'], {**c['reglages'], **(j.get('reglages') or {})}); c['echec'] = None
            elif a == 'renommer':
                n = ' '.join(str(j.get('nom') or '').split())[:60]
                if not n: raise ValueError('nom vide')
                c['nom'] = n
            elif a == 'visible': c['visible'] = bool(j.get('visible'))
            elif a == 'verrou': c['verrou'] = bool(j.get('verrou'))
            elif a == 'placer': P['calques'].remove(c); P['calques'].insert(min(max(int(j.get('place', 0)), 0), len(P['calques'])), c)
            elif a == 'choisir':                                             # un ancien resultat revient avec ses reglages, sans calcul
                r = resultat(c, j.get('resultat') or '-')
                if not r: raise ValueError('résultat inconnu')
                if any(chemin(R, f) is None for f in r['fichiers'].values()): raise ValueError('les fichiers de ce résultat ont été remplacés')
                c.update(montre=r['id'], moteur=r['moteur'], reglages=copy.deepcopy(r['reglages']), masque=copy.deepcopy(r.get('masque')), echec=None)
            elif a == 'entree':
                k = j.get('role'); u = verifie_entree(P, c, k, j.get('calque')); c['utilise'] = [x for x in c['utilise'] if x['role'] != k] + [u]
            elif a == 'garder_tel_quel':                                     # l'entree reste celle du resultat montre
                r = resultat(c)
                if not r: raise ValueError('pas encore de résultat')
                for u in c['utilise']:
                    q, i = next((x for x in P['calques'] if x['id'] == u['id']), None), r['entrees'].get(u['role'])
                    if not q or not i or not resultat(q, i): raise ValueError('l’entrée d’origine n’existe plus')
                    u['resultat'] = i
                r['repere'] = repere(R)
            elif a == 'suivre':
                for u in c['utilise']: u['resultat'] = None
            elif a == 'masque':
                if c['sorte'] != 'fusion': raise ValueError('ce calque n’a pas de masque')
                c['masque'] = j.get('fichier'); c['echec'] = None
            elif a == 'supprimer':
                if c['id'] in occupes: raise ValueError('un calcul est prévu ou en cours pour ce calque')
                L = utilise_par(P, c['id'])
                if L and j.get('confirme') is not True: return {'utilise_par': [x['nom'] for x in L]}
                c['corbeille'] = time.time(); c['visible'] = False
            elif a == 'restaurer': c['corbeille'] = None
            else: raise ValueError('action inconnue')
        if photo(P) != avant: P['passe'] = [*P['passe'], avant][-PAS:]; P['futur'] = []
    return dit


def nettoie(R, P):
    """efface les fichiers que plus aucun calque ne cite"""
    cites = {f['sha'] for c in P['calques'] for r in c['resultats'] for f in [*r['fichiers'].values(), r.get('masque') or {}, c.get('masque') or {}] if f} | {(s.get('masque') or {}).get('sha') for v in P['versions'] for s in v['pile']}; n = 0
    for p in (Path(R) / 'pile/objets').glob('*'):
        if p.stem not in cites and p.suffix != '.tmp': n += p.stat().st_size; p.unlink()
    return n


# ---------- calcul
def plan(R, ids, travaux=()):
    """calques a calculer pour mettre ceux-la a jour, dans l'ordre, sources d'abord"""
    P = lit(R); rep = repere(R); L, vus = [], set()
    def ajoute(c, voulu):
        if c['id'] in vus: return
        vus.add(c['id']); e, cause = etat(R, P, c, travaux, rep)
        for k in SORTES[c['sorte']]:
            u = next((u for u in c['utilise'] if u['role'] == k), None)
            if not u: raise ValueError(f'« {c["nom"]} » : choisis d’abord un calque pour « {k} »')
            if not u.get('resultat'): ajoute(trouve(P, u['id'], True), False)
        if c['sorte'] in FIXES or e in ('queued', 'running'):
            if voulu: raise ValueError(f'« {c["nom"]} » ' + ('se calcule encore dans l’ancien écran' if c['sorte'] in FIXES else 'est déjà dans la file'))
            return
        attend = [u['id'] for u in c['utilise'] if not u.get('resultat')]; prevus = {x['id'] for x in L} | {t['calque'] for t in travaux if t['etat'] in ('attente', 'cours')}; r = resultat(c); bon = bool(r) and all(chemin(R, f) for f in r['fichiers'].values())
        if not voulu and not prevus & set(attend) and (e == 'ready' or e == 'unavailable' and bon): return
        if e == 'unavailable': raise ValueError(f'« {c["nom"]} » : moteur pas installé, {cause}')
        L.append({'id': c['id'], 'nom': c['nom'], 'etat': e, 'attend': attend, 'secondes': next((r['secondes'] for r in reversed(c['resultats']) if r.get('secondes') and r['moteur'] == c['moteur']), None)})
    for i in dict.fromkeys(ids): ajoute(trouve(P, i), True)
    return L


def sources(R, P, c):
    """{role: (id du resultat, fichier)} du calque a calculer"""
    seul = moteurs.sans_maillage(R); S = {}
    for k in SORTES[c['sorte']]:
        u = next((u for u in c['utilise'] if u['role'] == k), None); a, r = entree(P, u) if u else (None, None)
        if not r: raise ValueError(f'« {a["nom"] if a else k} » n’a pas encore de résultat')
        if a['sorte'] == 'mesh': S[k] = (r['id'], None); continue
        f = r['fichiers'].get('camera') if seul and r['moteur'] in moteurs.POSES else r['fichiers'].get('nuage'); p = chemin(R, f) if f else None
        if not p: raise ValueError(f'les splats de « {a["nom"]} » manquent : relance ce calque')
        S[k] = (r['id'], p)
    return S


def ajoute_resultat(R, i, r):
    with ouverte(R) as P:
        c = trouve(P, i, True); c['resultats'].append(r); c['montre'] = r['id']; c['echec'] = None


def note_echec(R, i, texte):
    """texte None : arrete par l'utilisateur, ce n'est pas un echec et l'ancien n'a plus cours"""
    with ouverte(R) as P:
        c = next((c for c in P['calques'] if c['id'] == i), None)
        if c: c['echec'] = {'date': time.time(), 'texte': str(texte)[-400:]} if texte is not None else None
