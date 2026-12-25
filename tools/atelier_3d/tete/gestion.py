"""Tous les moteurs externes de l'atelier au meme endroit : etat, taille, version, retrait et retour.
usage : gestion.py <moteur> <retirer|restaurer|vider>
Retirer DEPLACE le dossier du moteur dans <racine>/_moteurs_retires : rien n'est efface, « restaurer » le remet, y compris une installation faite a la main. Seul « vider » efface, et seulement ce qui a ete retire ici.
Un dossier qui sert aussi a l'atelier ou a un autre moteur n'est jamais deplace."""
import json, os, re, subprocess, sys, time
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent)); import chemins, installe, moteurs
MANIFESTE = 'retire.json'


def corbeille(): return Path(chemins.RAC) / '_moteurs_retires'


def net(p): return Path(os.path.normcase(os.path.abspath(p)))


def dans(a, b): a, b = net(a), net(b); return a == b or b in a.parents


def cibles(m):
    """dossiers propres au moteur : son depot, et son environnement s'il est ailleurs"""
    d, py = moteurs.installation(m)
    if not d.is_dir() and not py.is_file(): return []                      # pas installe : un dossier voisin du meme nom n'est pas a lui
    if m in installe.DEPOTS: d = installe.dossiers(m)[3]
    v = py.parent.parent; return [x for x in (d, None if dans(v, d) else v) if x and x.is_dir()]


def raison(m):
    """pourquoi ce moteur ne peut pas etre retire, ou ''"""
    if m not in moteurs.MOTEURS or not moteurs.MOTEURS[m]['externe']: return 'moteur inconnu'
    if m not in installe.DEPOTS: return 'fait partie de l’atelier'
    L = cibles(m); depot = Path(__file__).resolve().parents[3]; a_nous = {m.upper(), m.upper() + '_PYTHON'}
    for x in L:
        if net(x) == net(chemins.RAC) or not dans(x, chemins.RAC): return 'installé hors du dossier des outils : à retirer à la main'
        if dans(x, depot) or dans(depot, x): return 'fait partie de l’atelier'
        for k, v in chemins.CH.items():
            if k not in a_nous and isinstance(v, (str, Path)) and str(v) and os.path.isabs(str(v)) and dans(v, x): return f'sert aussi à l’atelier ({k})'
        for n, M in moteurs.MOTEURS.items():
            if n != m and M['externe'] and any(dans(y, x) for y in moteurs.installation(n)): return f'sert aussi à {M["nom"]}'
        if dans(sys.executable, x): return 'sert aux calculs de l’atelier'
    return ''


def retires(m):
    L = []
    for f in corbeille().glob(f'{m}/*/{MANIFESTE}'):
        try: L.append((f.parent, json.loads(f.read_text(encoding='utf-8'))))
        except (OSError, ValueError): continue
    return sorted(L, key=lambda x: x[0].name, reverse=True)


def etat(m):
    M = moteurs.MOTEURS[m]; X = moteurs.manque(m); L = cibles(m); r = raison(m); d = moteurs.installation(m)[0]; dep = m in installe.DEPOTS; geree = dep and (installe.dossiers(m)[3] / '.git' / installe.MARQUE).is_file()
    c = installe.commit_de(installe.dossiers(m)[3]) if dep and L else None; attendu = installe.DEPOTS[m][1] if dep else None; R = retires(m)
    return {'cle': m, 'nom': M['nom'], 'texte': M['texte'], 'categorie': M['categorie'], 'etat': 'atelier' if not dep else 'absent' if not d.is_dir() else 'incomplet' if X else 'pret', 'manque': X, 'dossier': d.as_posix(), 'main': bool(dep and L and not geree),
            'version': c and c[:7], 'attendue': attendu and attendu[:7], 'a_jour': not c or c == attendu, 'gere': geree, 'depot': dep, 'retirable': bool(L) and not r, 'raison': r if L else '', 'retire': bool(R), 'linux': 'linux' in installe.BESOINS.get(m, {})}


def tous(): return [etat(m) for m, M in moteurs.MOTEURS.items() if M['externe']]


def taille(m, delai=40):
    """(octets, complet) des dossiers du moteur, ou de ce qui est retire"""
    fin = time.time() + delai; t = 0
    for x in cibles(m) or [p for p, _ in retires(m)]:
        for r, D, F in os.walk(x):
            for f in F:
                try: t += os.lstat(os.path.join(r, f)).st_size
                except OSError: pass
            if time.time() > fin: return t, False
    return t, True


def en_ligne(m, lance=subprocess.run):
    """derniere version publiee par le depot ; seul son nom part sur le reseau"""
    if m not in installe.DEPOTS: raise ValueError('ce moteur n’a pas de dépôt')
    r = lance(['git', 'ls-remote', f'https://github.com/{installe.DEPOTS[m][0]}.git', 'HEAD'], capture_output=True, text=True, timeout=30, env={**os.environ, 'GIT_TERMINAL_PROMPT': '0'}); c = (r.stdout or '').split()
    if r.returncode or not c or not re.fullmatch('[0-9a-f]{40}', c[0]): raise ValueError('dépôt injoignable')
    return {'derniere': c[0][:7], 'attendue': installe.DEPOTS[m][1][:7], 'plus_recente': c[0] != installe.DEPOTS[m][1]}


def retirer(m):
    r = raison(m); L = cibles(m)
    if r: raise ValueError(f'retrait impossible : {r}')
    if not L: raise ValueError('ce moteur n’est pas installé')
    D = corbeille() / m / time.strftime('%Y%m%d-%H%M%S'); D.mkdir(parents=True); J = {'moteur': m, 'date': time.time(), 'dossiers': [{'de': x.as_posix(), 'vers': f'{i}-{x.name}'} for i, x in enumerate(L)]}; (D / MANIFESTE).write_text(json.dumps(J, indent=1, ensure_ascii=False), encoding='utf-8'); faits = []
    try:
        for x in J['dossiers']: os.rename(x['de'], D / x['vers']); faits.append(x)
    except OSError as e:                                                   # fichier ouvert ailleurs : tout revient en place
        for x in reversed(faits): os.rename(D / x['vers'], x['de'])
        (D / MANIFESTE).unlink(); D.rmdir(); raise ValueError(f'un fichier du moteur est utilisé par un autre programme ({e.strerror})')
    return f'{moteurs.MOTEURS[m]["nom"]} retiré, restauration possible'


def restaurer(m):
    R = retires(m)
    if not R: raise ValueError('rien à restaurer')
    D, J = R[0]; pris = [x['de'] for x in J['dossiers'] if Path(x['de']).exists()]
    if pris: raise ValueError('une autre installation occupe la place : ' + ', '.join(pris))
    for x in J['dossiers']: Path(x['de']).parent.mkdir(parents=True, exist_ok=True); os.rename(D / x['vers'], x['de'])
    (D / MANIFESTE).unlink(); D.rmdir(); return f'{moteurs.MOTEURS[m]["nom"]} remis en place'


def vider(m):
    R = retires(m)
    if not R: raise ValueError('rien à effacer')
    for D, _ in R:
        if not dans(D, corbeille()): raise ValueError('dossier inattendu')
        installe.supprime(D)
    return f'{moteurs.MOTEURS[m]["nom"]} effacé du disque'


ACTIONS = {'retirer': retirer, 'restaurer': restaurer, 'vider': vider}

if __name__ == '__main__':
    if len(sys.argv) != 3 or sys.argv[1] not in moteurs.MOTEURS or sys.argv[2] not in ACTIONS: sys.exit(__doc__)
    try: print(ACTIONS[sys.argv[2]](sys.argv[1]))
    except ValueError as e: sys.exit(str(e))
