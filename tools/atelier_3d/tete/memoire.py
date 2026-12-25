"""Etat de la memoire GPU et vive, et liberation : arret des calculs de l'atelier, dechargement des modeles de ComfyUI (ce
poste), arret des Python de l'atelier restes orphelins. Les autres programmes sont listes, jamais arretes."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); import chemins as _ch; import moteurs, diagnostic; _sys.path.pop()
import json, os, signal, subprocess, sys, urllib.request
from pathlib import Path
from urllib.parse import urlparse


def ram(reserve=False):
    """(total, libre) en Mo ; None si illisible. reserve : RAM et fichier d'echange, ce que Windows peut encore promettre aux programmes"""
    try:
        if sys.platform == 'win32':
            import ctypes

            class S(ctypes.Structure):
                _fields_ = [('l', ctypes.c_ulong), ('charge', ctypes.c_ulong), *((n, ctypes.c_ulonglong) for n in ('total', 'libre', 'ptotal', 'plibre', 'vtotal', 'vlibre', 'ext'))]
            s = S(); s.l = ctypes.sizeof(S); ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s)); return (s.ptotal // 2**20, s.plibre // 2**20) if reserve else (s.total // 2**20, s.libre // 2**20)
        d = {l.split(':')[0]: int(l.split()[1]) for l in Path('/proc/meminfo').read_text().splitlines()}
        return d['MemTotal'] // 1024, d['MemAvailable'] // 1024
    except (OSError, KeyError, AttributeError, ValueError): return None, None


def pythons_atelier():
    """executables Python configures pour l'atelier et ses moteurs"""
    L = {_ch.CH[k] for k in _ch.CH if k.endswith('PYTHON')}
    L |= {str(moteurs.installation(m)[1]) for m, M in moteurs.MOTEURS.items() if M['externe']}
    return {os.path.normcase(os.path.abspath(p)) for p in L}


def processus(lecture=None):
    """programmes qui occupent la carte : pid, nom, Mo, et s'il s'agit d'un Python de l'atelier (hors le serveur lui-meme)"""
    exe = diagnostic.shutil.which('nvidia-smi')
    if lecture is None:
        def lecture():
            if not exe: return []
            try: r = subprocess.run([exe, '--query-compute-apps=pid,process_name,used_memory', '--format=csv,noheader,nounits'], capture_output=True, text=True, timeout=30)
            except (OSError, subprocess.TimeoutExpired): return []
            return [[x.strip() for x in l.rsplit(',', 2)] for l in r.stdout.splitlines() if l.count(',') >= 2]
    nos = pythons_atelier(); moi = {os.getpid(), os.getppid()}; L = []
    for pid, nom, mo in lecture():
        if not pid.isdigit(): continue
        L.append(dict(pid=int(pid), nom=nom, mo=int(float(mo)) if mo.replace('.', '').isdigit() else None,
                      atelier=int(pid) not in moi and os.path.normcase(os.path.abspath(nom)) in nos))
    return L


def etat(lecture=None):
    G = diagnostic.smi('name,memory.total,memory.free'); t, l = ram()
    return dict(gpu=[dict(nom=g[0], total_mo=int(float(g[1])), libre_mo=int(float(g[2]))) for g in G], ram=dict(total_mo=t, libre_mo=l), processus=processus(lecture))


def comfy_libere(adresse):
    """demande a ComfyUI (ce poste seulement) de decharger ses modeles ; texte du resultat"""
    if urlparse(adresse).hostname not in ('127.0.0.1', 'localhost', '::1'): return 'ComfyUI distant : non touché.'
    try:
        r = urllib.request.Request(adresse.rstrip('/') + '/free', data=json.dumps({'unload_models': True, 'free_memory': True}).encode(), headers={'Content-Type': 'application/json'})
        urllib.request.build_opener(urllib.request.ProxyHandler({})).open(r, timeout=10).read()
        return 'ComfyUI : modèles déchargés.'
    except OSError: return 'ComfyUI : pas démarré (rien à décharger).'


def tue(pids, lecture=None):
    """arrete seulement des Python de l'atelier qui occupent la carte ; les autres pid sont refuses"""
    permis = {p['pid']: p for p in processus(lecture) if p['atelier']}; faits = []
    for pid in pids:
        if pid not in permis: faits.append(f'{pid} : refusé (pas un processus de l’atelier)'); continue
        try:
            if sys.platform == 'win32': subprocess.run(['taskkill', '/PID', str(pid), '/T', '/F'], capture_output=True, check=True)
            else: os.kill(pid, signal.SIGTERM)
            faits.append(f'{pid} : arrêté')
        except (OSError, subprocess.CalledProcessError) as e: faits.append(f'{pid} : arrêt impossible ({type(e).__name__})')
    return faits
