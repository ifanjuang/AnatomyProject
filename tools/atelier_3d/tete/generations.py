"""Manifestes de résultats indépendants des moteurs et des formats."""
import hashlib, json, os, re, shutil, time
from pathlib import Path

GARDE = 3                      # générations réussies conservées par moteur ; les plus anciennes sont effacées


def purge(D, *, proteger=()):
    """Efface les anciennes générations d'un moteur : garde les GARDE dernières réussies (avec manifeste) et la dernière
    inachevée (pour son journal). Seuls les dossiers à identifiant de génération sont touchés."""
    D = Path(D)
    if not D.is_dir(): return []
    L = [d for d in D.iterdir() if d.is_dir() and not d.is_symlink() and re.fullmatch('[0-9a-f]{32}', d.name)]
    date = lambda d: ((d / 'generation.json').stat().st_mtime_ns if (d / 'generation.json').is_file() else d.stat().st_mtime_ns)
    L.sort(key=date, reverse=True)
    finies = [d for d in L if (d / 'generation.json').is_file()]
    garder = set(finies[:GARDE]) | set([d for d in L if d not in finies][:1])
    protections = set(proteger)
    # Un verrou explicite reste valable au-delà de la limite de rétention.
    protections.update(d.name for d in L if (d / 'protection.json').exists())
    # Ne jamais purger la génération publiée, même si sa date est ancienne.
    actif = D.parent.parent / 'externe' / D.name / 'run.json'
    if actif.exists():
        try:
            run = json.loads(actif.read_text(encoding='utf-8'))
            if run.get('generation'): protections.add(run['generation'])
        except (OSError, ValueError, TypeError):
            return []  # en cas de doute, aucune suppression
    # Les parents sont des références structurées {moteur, generation}.
    # Parcourir tous les moteurs du sujet, y compris les dérivations inter-moteurs.
    for manifeste_parent in D.parent.glob('*/*/generation.json'):
        try:
            j = json.loads(manifeste_parent.read_text(encoding='utf-8'))
            for parent in j.get('parents', []):
                if not isinstance(parent, dict):
                    return []  # ancien contrat ambigu : conserver plutôt que perdre
                moteur, identifiant = parent.get('moteur'), parent.get('generation')
                if not isinstance(moteur, str) or not isinstance(identifiant, str) or not re.fullmatch('[0-9a-f]{32}', identifiant):
                    return []
                if moteur == D.name: protections.add(identifiant)
        except (OSError, ValueError, TypeError, AttributeError):
            return []
    effaces = [d for d in L if d not in garder and d.name not in protections]
    for d in effaces: shutil.rmtree(d, ignore_errors=True)
    return [d.name for d in effaces]


def graphe(D):
    """Graphe du sujet : références (moteur, génération), parents avant enfants."""
    D = Path(D)
    noeuds = {}
    for p in sorted(D.glob('*/*/generation.json')):
        if p.is_symlink() or p.parent.is_symlink() or p.parent.parent.is_symlink():
            raise ValueError('lien symbolique dans le graphe')
        j = json.loads(p.read_text(encoding='utf-8'))
        cle = (p.parent.parent.name, p.parent.name)
        if j.get('moteur') != cle[0] or j.get('id') != cle[1] or not re.fullmatch('[0-9a-f]{32}', cle[1]):
            raise ValueError('identite de generation incoherente')
        parents = []
        for ref in j.get('parents', []):
            if not isinstance(ref, dict):
                raise ValueError('reference parente invalide')
            m, i = ref.get('moteur'), ref.get('generation')
            if not isinstance(m, str) or not isinstance(i, str) or not re.fullmatch('[0-9a-f]{32}', i):
                raise ValueError('reference parente invalide')
            parents.append((m, i))
        if len(set(parents)) != len(parents):
            raise ValueError('reference parente dupliquee')
        noeuds[cle] = parents
    ordre, visites, actifs = [], set(), set()
    def visite(cle):
        if cle in actifs: raise ValueError('cycle de generations')
        if cle in visites: return
        if cle not in noeuds: raise ValueError('generation parente absente')
        actifs.add(cle)
        for parent in noeuds[cle]: visite(parent)
        actifs.remove(cle)
        visites.add(cle)
        ordre.append(cle)
    for cle in noeuds: visite(cle)
    return {'parents': noeuds, 'ordre': ordre}


def empreinte(p):
    p = Path(p)
    h = hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda: f.read(1024 * 1024), b''): h.update(b)
    return {'sha256': h.hexdigest(), 'octets': p.stat().st_size}


def decrire_sortie(p):
    """Identification prudente du format, sans déduire la sémantique du PLY."""
    p = Path(p)
    ext = p.suffix.lower()
    format_ = ext.lstrip('.') or None
    type_ = {'.png': 'image', '.jpg': 'image', '.jpeg': 'image',
             '.mp4': 'video', '.json': 'metadata', '.npy': 'tableau',
             '.npz': 'tableaux', '.obj': 'geometrie', '.ply': 'geometrie'}.get(ext)
    if ext == '.ply':
        with p.open('rb') as f:
            lignes = []
            for _ in range(4096):
                ligne = f.readline(4096)
                if not ligne: break
                lignes.append(ligne.strip())
                if ligne.strip() == b'end_header': break
        if lignes and lignes[0] == b'ply' and lignes[-1] == b'end_header':
            props = {l.split()[-1] for l in lignes if l.startswith(b'property ')}
            if {b'x', b'y', b'z', b'opacity', b'scale_0', b'scale_1', b'scale_2',
                b'rot_0', b'rot_1', b'rot_2', b'rot_3', b'f_dc_0'} <= props:
                type_ = 'gs'
            elif any(l.startswith(b'element face ') and l != b'element face 0' for l in lignes):
                type_ = 'maillage'
            elif {b'x', b'y', b'z'} <= props:
                type_ = 'nuage_points'
    return {'nom': p.name, 'format': format_, 'type_detecte': type_,
            'import_v3': 'non_evalue', 'octets': p.stat().st_size}


def ressources_de(artefacts, declarations=()):
    """Groupements explicites par adaptateur; aucun regroupement temporel deviné."""
    index = {a['nom']: a for a in artefacts}
    ids, utilises, resultat = set(), set(), []
    for d in declarations:
        identifiant, type_ = d['id'], d['type']
        fichiers = list(d['artefacts'])
        if not identifiant or identifiant in ids or not type_ or not fichiers:
            raise ValueError('ressource invalide ou dupliquee')
        if len(set(fichiers)) != len(fichiers) or any(n not in index for n in fichiers):
            raise ValueError('artefact absent ou duplique')
        ids.add(identifiant)
        utilises.update(fichiers)
        resultat.append({'id': identifiant, 'type': type_, 'artefacts': fichiers,
                         'repere': d.get('repere'), 'unite': d.get('unite'),
                         'temporalite': d.get('temporalite'),
                         'import_v3': 'non_evalue'})
    for n, a in index.items():
        if n in utilises: continue
        identifiant = 'fichier:' + n
        if identifiant in ids: raise ValueError('identifiant reserve')
        resultat.append({'id': identifiant, 'type': a['type_detecte'] or 'inconnu',
                         'artefacts': [n], 'repere': None, 'unite': None,
                         'temporalite': None, 'import_v3': 'non_evalue'})
    return resultat


def manifeste(D, m, o, sources, dependances, *, niveau='derive', repere=None, unite=None, parents=(), recursif=False, ressources=()):
    """Manifeste v1 : sorties dérivées, jamais présentées comme natives."""
    D = Path(D)
    candidats = D.rglob('*') if recursif else D.iterdir()
    fichiers = sorted(p for p in candidats if p.is_file() and not p.is_symlink()
                      and p not in (D / 'generation.json', D / 'generation.json.tmp')
                      and chemin_sortie_valide(D, p.relative_to(D).as_posix()))
    nom = lambda p: p.relative_to(D).as_posix()
    j = {'schema': 1, 'id': D.name, 'moteur': m, 'date': time.time(),
         'valeurs': o, 'dependances': dependances, 'parents': list(parents),
         'niveau': niveau, 'repere': repere, 'unite': unite,
         'sources': sources, 'sorties': [nom(p) for p in fichiers],
         'integrite': {nom(p): empreinte(p) for p in fichiers},
         'artefacts': [decrire_sortie(p) | {'nom': nom(p)} for p in fichiers]}
    j['ressources'] = ressources_de(j['artefacts'], ressources)
    tmp = D / 'generation.json.tmp'
    tmp.write_text(json.dumps(j, indent=1, ensure_ascii=False), encoding='utf-8')
    os.replace(tmp, D / 'generation.json')
    return j


def chemin_sortie_valide(D, n):
    """Refuse les chemins absolus, traversées et liens symboliques."""
    p = Path(n)
    if not n or p.is_absolute() or p.drive or '\\' in n or ':' in n or '..' in p.parts:
        return False
    cible = D / p
    return (cible.resolve().is_relative_to(D.resolve())
            and not any((D.joinpath(*p.parts[:i])).is_symlink()
                        for i in range(1, len(p.parts) + 1)))


def chemin_artefact(D, m, n):
    """Résout une sortie déplacée uniquement si le pointeur publié désigne cette génération."""
    D = Path(D)
    if not isinstance(n, str) or not chemin_sortie_valide(D, n):
        raise ValueError('chemin artefact invalide')
    local = D / n
    if local.is_file() or not n.startswith('sortie/'):
        return local
    if D.parent.name != m or D.parent.parent.name != 'generations':
        return local
    actif = D.parent.parent.parent / 'externe' / m
    try:
        run = json.loads((actif / 'run.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return local
    if run.get('generation') == D.name and run.get('moteur') == m and chemin_sortie_valide(actif, n):
        return actif / n
    return local


def verifier_generation(D, m, identifiant, *, sorties_requises=(), sources_requises=()):
    """Contrôle explicite, sans écriture ni activation. Les anciens manifestes restent inconnus."""
    if len(identifiant) != 32 or any(x not in '0123456789abcdef' for x in identifiant):
        raise ValueError('generation inconnue')
    D = Path(D)
    j = json.loads((D / 'generation.json').read_text(encoding='utf-8'))
    if j.get('schema') != 1:
        return {'integrite': 'inconnue', 'sources': 'inconnues', 'activation': False}
    if j.get('id') != identifiant or j.get('moteur') != m:
        raise ValueError('manifeste incoherent')
    def conforme(p, attendu):
        try:
            return empreinte(p) == {k: attendu[k] for k in ('sha256', 'octets')}
        except (OSError, KeyError, TypeError):
            return False
    sorties = j.get('sorties', [])
    I = j.get('integrite', {})
    erreurs = [n for n in sorties if not isinstance(n, str) or not chemin_sortie_valide(D, n) or not conforme(chemin_artefact(D, m, n), I.get(n, {}))]
    for n in sorties_requises:
        if n not in sorties: erreurs.append(n)
    S = j.get('sources', {})
    changements = [k for k, v in S.items() if not conforme(v.get('chemin', ''), v)]
    complet = bool(sources_requises) and all(k in S for k in sources_requises)
    return {'integrite': 'alteree' if erreurs else 'verifiee',
            'sources': 'modifiees' if changements else 'identiques' if complet else 'inconnues',
            'sorties_invalides': erreurs, 'sources_modifiees': changements,
            'activation': False}  # identité des fichiers != compatibilité spatiale démontrée




def reprenable(D, m, identifiant, depuis=None):
    """Une ancienne génération peut redevenir le résultat affiché : fichiers intacts, et tête (caméra, forme) inchangée depuis.
    depuis : date de la tête, pour les moteurs qui ne notent pas leurs sources. Lève ValueError avec la raison."""
    r = verifier_generation(D, m, identifiant)
    if r['integrite'] != 'verifiee': raise ValueError('Fichiers de cette génération absents ou modifiés : elle ne peut pas être remise.')
    if {'camera', 'forme'} & set(r['sources_modifiees']): raise ValueError('La tête a été recalculée depuis : cette génération ne serait plus calée dessus.')
    j = json.loads((Path(D) / 'generation.json').read_text(encoding='utf-8'))
    if depuis and j.get('date', 0) < depuis: raise ValueError('La tête a été recalculée depuis : cette génération ne serait plus calée dessus.')
    return j
