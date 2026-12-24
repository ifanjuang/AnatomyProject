"""Etat du poste avant de lancer les moteurs, et essai mesure d'un moteur. worker (ou tout python), -I -X utf8.
usage : diagnostic.py                                   carte, disque, pythons, et chaque moteur externe (sans rien lancer)
        diagnostic.py --essai <dossier tete> <moteur>[,<moteur>]   lance ces moteurs : duree, memoire GPU, fichiers produits
Rapport : <racine>/diagnostic/rapport.md et .json, hors du depot (il contient des chemins de ce poste). Un moteur « pret » a ses
dossiers et son python ; cela ne prouve ni que ses poids sont la ni qu'il tourne : seul l'essai le dit."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); import chemins as _ch; _sys.path.pop()
import argparse, json, shutil, subprocess, sys, threading, time
from pathlib import Path

T = Path(__file__).resolve().parent
SONDE = ("import json,sys\nr={'python':sys.version.split()[0]}\n"
         "try:\n import torch\n r['torch']=torch.__version__; r['cuda']=bool(torch.cuda.is_available())\n"
         "except Exception as e: r['torch_erreur']=type(e).__name__+': '+str(e)[:200]\n"
         "print(json.dumps(r))")
ATELIER = {'Worker (calculs de l’atelier)': 'WORKER_PYTHON', 'MediaPipe': 'MP_PYTHON', 'face-alignment': 'FA_PYTHON', 'Pixel3DMM': 'P3D_PYTHON'}


def sorte(argv, dossier):
    """le script lance existe-t-il ? (les modules « -m » ne sont pas verifies)"""
    for a in argv[1:]:
        if a == '-m': return []
        if a.endswith(('.py', '.sh')):
            p = Path(a) if Path(a).is_absolute() else Path(dossier) / a
            return [] if p.is_file() else [f'script absent : {p.as_posix()}']
    return []


def sonde_python(py, delai=180):
    """version de Python et de torch, CUDA vu ou non ; la sonde est lancee isolee (-I)"""
    if not Path(py).is_file(): return {'absent': Path(py).as_posix()}
    try: r = subprocess.run([str(py), '-I', '-c', SONDE], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=delai)
    except (OSError, subprocess.TimeoutExpired) as e: return {'erreur': f'{type(e).__name__}'}
    try: return json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError): return {'erreur': (r.stderr or r.stdout).strip()[-300:] or f'code {r.returncode}'}


def smi(champs):
    """[[valeurs]] de nvidia-smi, [] si absent"""
    exe = shutil.which('nvidia-smi')
    if not exe: return []
    try: r = subprocess.run([exe, f'--query-gpu={champs}', '--format=csv,noheader,nounits'], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired): return []
    return [[x.strip() for x in l.split(',')] for l in r.stdout.strip().splitlines()] if not r.returncode else []


def depot(d):
    """version du depot d'un moteur, si c'est un clone git"""
    if not (Path(d) / '.git').exists() or not shutil.which('git'): return None
    r = subprocess.run(['git', '-C', str(d), '-c', 'safe.directory=*', 'log', '-1', '--format=%h %cs'], capture_output=True, text=True, timeout=30)
    return r.stdout.strip() or None


def moteur(m, moteurs):
    d, py = moteurs.installation(m); manque = moteurs.manque(m); r = dict(cle=m, nom=moteurs.MOTEURS[m]['nom'], dossier=d.as_posix(), manque=list(manque), a_regler=None)
    if not manque:
        r['depot'] = depot(d); r.update(sonde_python(py))
        try:
            for _, argv, dossier, _env in moteurs.commandes(m, moteurs.valeurs(m), 'entrees', 'sortie', Path('tete')): r['manque'] += sorte(argv, dossier)
        except ValueError as e: r['a_regler'] = str(e)
        r['poids'] = moteurs.poids(m, moteurs.valeurs(m)); r['manque'] += [f'poids absents : {x["fichier"]}' for x in r['poids'] if not x['present']]
    r['etat'] = 'non installé' if manque else 'incomplet' if r['manque'] or r.get('erreur') or r.get('torch_erreur') else 'à régler' if r['a_regler'] else 'prêt à essayer'
    return r


def poste(moteurs):
    G = smi('name,memory.total,memory.free,driver_version')
    base = Path(_ch.SORTIE)
    while not base.exists() and base != base.parent: base = base.parent
    return dict(date=time.strftime('%Y-%m-%d %H:%M'), racine=_ch.RAC,
                gpu=[dict(nom=g[0], total_mo=g[1], libre_mo=g[2], pilote=g[3]) for g in G],
                disque_libre_go=round(shutil.disk_usage(base).free / 1e9, 1),
                atelier={n: sonde_python(_ch.CH[k]) for n, k in ATELIER.items()},
                moteurs=[moteur(m, moteurs) for m, M in moteurs.MOTEURS.items() if M['externe']])


def fichiers(D):
    """nombre et taille par extension"""
    r = {}
    for p in Path(D).rglob('*') if Path(D).is_dir() else []:
        if p.is_file(): x = r.setdefault(p.suffix.lower() or '(sans)', [0, 0]); x[0] += 1; x[1] += p.stat().st_size
    return {k: {'nombre': n, 'mo': round(o / 1e6, 1)} for k, (n, o) in sorted(r.items())}


def mesure(argv, pas=1.0, lecture=lambda: smi('memory.used')):
    """lance argv en relevant la memoire GPU : pic moins valeur de depart (tout le poste compte : fermer les autres logiciels)"""
    utilise = lambda: max((int(float(l[0])) for l in lecture()), default=None)
    depart = utilise(); pic = [depart]; fin = threading.Event()

    def suit():
        while not fin.wait(pas):
            v = utilise()
            if v is not None and (pic[0] is None or v > pic[0]): pic[0] = v
    t = threading.Thread(target=suit, daemon=True); t.start(); t0 = time.time(); queue = []
    p = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace')
    for l in p.stdout: print(l, end='', flush=True); queue = [*queue[-14:], l.rstrip()]
    code = p.wait(); fin.set(); t.join()
    return dict(code=code, secondes=round(time.time() - t0, 1), pic_gpu_mo=None if depart is None or pic[0] is None else pic[0] - depart, fin_du_journal=queue)


def essai(R, m, moteurs, **k):
    v = moteurs.gardes(R).get(m, {})
    r = dict(cle=m, date=time.strftime('%Y-%m-%d %H:%M'), valeurs=moteurs.valeurs(m, v))
    r.update(mesure([sys.executable, '-I', '-u', '-X', 'utf8', str(T / 'moteurs.py'), str(R), m, json.dumps(v)], **k))
    r['fichiers'] = fichiers(Path(R) / 'splats/externe' / m / 'sortie') if r['code'] == 0 else {}
    if r['code'] == 0: r['fin_du_journal'] = []
    return r


def rapport(P, essais):
    L = [f"# Diagnostic du {P['date']}", '', 'Contient des chemins de ce poste : ne pas publier tel quel.', '',
         '- GPU : ' + ('; '.join(f"{g['nom']}, {g['libre_mo']} Mo libres sur {g['total_mo']}, pilote {g['pilote']}" for g in P['gpu']) or 'aucun vu par nvidia-smi'),
         f"- Disque libre pour les sorties : {P['disque_libre_go']} Go", '', '## Pythons de l’atelier', '']
    dit = lambda x: f"absent ({x['absent']})" if 'absent' in x else x.get('erreur') or x.get('torch_erreur') or f"Python {x.get('python')}, torch {x.get('torch')}, CUDA {'oui' if x.get('cuda') else 'NON'}"
    L += [f'- {n} : {dit(x)}' for n, x in P['atelier'].items()]
    L += ['', '## Moteurs externes', '', '| Moteur | État | Python, torch, CUDA | À faire |', '|---|---|---|---|']
    for x in P['moteurs']:
        faire = ' ; '.join(x['manque']) or x.get('a_regler') or x.get('erreur') or x.get('torch_erreur') or ''
        L.append(f"| {x['nom']} | {x['etat']} | {dit(x) if 'python' in x else '–'} | {faire.replace('|', '/')} |")
    if essais:
        L += ['', '## Essais', '', '| Moteur | Résultat | Durée | Pic GPU (Mo, tout le poste) | Fichiers |', '|---|---|---|---|---|']
        for e in essais:
            f = ', '.join(f"{v['nombre']} {k} ({v['mo']} Mo)" for k, v in e['fichiers'].items()) or '–'
            L.append(f"| {e['cle']} | {'réussi' if e['code'] == 0 else 'échec (code %s)' % e['code']} | {e['secondes']} s | {e['pic_gpu_mo'] if e['pic_gpu_mo'] is not None else 'non mesuré'} | {f} |")
        for e in essais:
            if e['code']: L += ['', f"### Fin du journal : {e['cle']}", '', '```', *e['fin_du_journal'], '```']
    return '\n'.join(L) + '\n'


def main(argv=None):
    import moteurs
    a = argparse.ArgumentParser(description=__doc__); a.add_argument('--essai', nargs=2, metavar=('TETE', 'MOTEURS'))
    a.add_argument('--sortie', type=Path, default=Path(_ch.RAC) / 'diagnostic'); a = a.parse_args(argv)
    essais = []
    if a.essai:
        R = Path(a.essai[0]).resolve(); L = a.essai[1].split(',')
        if not (R / 'reglages.json').is_file(): sys.exit('tête inconnue : ' + str(R))
        inconnus = [m for m in L if m not in moteurs.MOTEURS or not moteurs.MOTEURS[m]['externe']]
        if inconnus: sys.exit('moteur externe inconnu : ' + ', '.join(inconnus))
        essais = [essai(R, m, moteurs) for m in L]
    P = poste(moteurs); a.sortie.mkdir(parents=True, exist_ok=True)
    ancien = a.sortie / 'rapport.json'                                   # les essais precedents restent dans le rapport
    try: avant = [e for e in json.loads(ancien.read_text(encoding='utf-8'))['essais'] if e['cle'] not in {x['cle'] for x in essais}]
    except (OSError, ValueError, KeyError): avant = []
    essais = avant + essais
    ancien.write_text(json.dumps({'poste': P, 'essais': essais}, indent=1, ensure_ascii=False), encoding='utf-8')
    (a.sortie / 'rapport.md').write_text(rapport(P, essais), encoding='utf-8')
    print(rapport(P, essais)); print(f'Rapport : {(a.sortie / "rapport.md").as_posix()}')


if __name__ == '__main__':
    sys.path.insert(0, str(T)); main()
