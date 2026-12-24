"""Manifestes de résultats indépendants des moteurs et des formats."""
import hashlib, json, os, time
from pathlib import Path

def empreinte(p):
    p = Path(p)
    h = hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda: f.read(1024 * 1024), b''): h.update(b)
    return {'sha256': h.hexdigest(), 'octets': p.stat().st_size}


def manifeste(D, m, o, sources, dependances, *, niveau='derive', repere=None, unite=None, parents=()):
    """Manifeste v1 : sorties dérivées, jamais présentées comme natives."""
    fichiers = sorted(p for p in D.iterdir() if p.is_file() and p.name != 'generation.json')
    j = {'schema': 1, 'id': D.name, 'moteur': m, 'date': time.time(),
         'valeurs': o, 'dependances': dependances, 'parents': list(parents),
         'niveau': niveau, 'repere': repere, 'unite': unite,
         'sources': sources, 'sorties': [p.name for p in fichiers],
         'integrite': {p.name: empreinte(p) for p in fichiers}}
    tmp = D / 'generation.json.tmp'
    tmp.write_text(json.dumps(j, indent=1, ensure_ascii=False), encoding='utf-8')
    os.replace(tmp, D / 'generation.json')
    return j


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
    erreurs = [n for n in sorties if not isinstance(n, str) or Path(n).name != n or not conforme(D / n, I.get(n, {}))]
    for n in sorties_requises:
        if n not in sorties: erreurs.append(n)
    S = j.get('sources', {})
    changements = [k for k, v in S.items() if not conforme(v.get('chemin', ''), v)]
    complet = bool(sources_requises) and all(k in S for k in sources_requises)
    return {'integrite': 'alteree' if erreurs else 'verifiee',
            'sources': 'modifiees' if changements else 'identiques' if complet else 'inconnues',
            'sorties_invalides': erreurs, 'sources_modifiees': changements,
            'activation': False}  # identité des fichiers != compatibilité spatiale démontrée


