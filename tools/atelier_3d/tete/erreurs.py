"""Journal des erreurs et avertissements de l'atelier, et conseils pour les pannes courantes. Ecrit <racine>/logs/atelier.log
(une ligne JSON par evenement, hors du depot). Aucune photo ni valeur saisie : seulement messages, chemins et traces."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC; _sys.path.pop()
import json, re, threading, time, traceback
from pathlib import Path

DOSSIER = Path(RAC) / 'logs'; TAILLE = 2_000_000; VERROU = threading.Lock()

# (motif, conseil) : le premier qui correspond ; ordre du plus precis au plus general
CONSEILS = [
    (r'/web3d/', 'Bibliothèque 3D locale absente : la vue 3D ne s’affichera pas. Vérifier le dossier des bibliothèques web du poste.'),
    (r'/web3d/', 'Bibliothèque 3D locale absente : la vue 3D ne s’affichera pas. Vérifier le dossier des bibliothèques web du poste.'),
    (r'CUDA out of memory|OutOfMemoryError|CUBLAS_STATUS_ALLOC_FAILED', 'Mémoire GPU insuffisante : « Libérer la mémoire », fermer les autres logiciels 3D, ou choisir un preset plus léger.'),
    (r'no CUDA-capable device|Torch not compiled with CUDA|CUDA is not available', 'Ce Python ne voit pas la carte : vérifier qu’il a un torch avec CUDA (diagnostic.py le dit).'),
    (r'ModuleNotFoundError: No module named [\'"]?([\w.]+)', 'Dépendance Python absente dans l’environnement de ce moteur : {0}.'),
    (r'DLL load failed|WinError 126', 'Bibliothèque Windows manquante ou incompatible (souvent la version de CUDA ou le compilateur Visual C++).'),
    (r'No space left|WinError 112|disque plein', 'Disque plein : libérer de la place sur le disque des sorties.'),
    (r'WinError 32|used by another process', 'Un fichier est ouvert par un autre programme : le fermer puis relancer.'),
    (r'PermissionError|WinError 5\b|Access is denied', 'Accès refusé : vérifier les droits du dossier et fermer les programmes qui l’utilisent.'),
    (r'Connection refused|ConnectionRefusedError|WinError 10061', 'Service local non démarré (ComfyUI, SIPP…) : le lancer puis recommencer.'),
    (r'FileNotFoundError.*?[\'"]([^\'"]+)[\'"]', 'Fichier ou dossier introuvable : {0}. Vérifier l’installation et les poids.'),
    (r'filename too long|WinError 206', 'Chemin trop long pour Windows : raccourcir le dossier racine ou activer les chemins longs.'),
    (r'CUDA error|device-side assert', 'Erreur de calcul GPU : redémarrer l’atelier ; si elle revient, garder ce journal.'),
    (r'Killed|MemoryError|paging file is too small|WinError 1455', 'Mémoire vive (RAM) insuffisante : fermer des programmes ou agrandir le fichier d’échange.'),
]


def conseil(texte):
    for motif, c in CONSEILS:
        m = re.search(motif, texte or '', re.I)
        if m: return c.format(*m.groups()) if m.groups() else c
    return None


def note(niveau, source, message, detail=None, dossier=None):
    """niveau : erreur ou avertissement. Ne leve jamais : un journal en panne ne doit pas casser l'atelier."""
    try:
        D = Path(dossier or DOSSIER); D.mkdir(parents=True, exist_ok=True); f = D / 'atelier.log'
        if isinstance(detail, BaseException): detail = ''.join(traceback.format_exception(detail))
        e = {'date': time.strftime('%Y-%m-%d %H:%M:%S'), 'niveau': niveau, 'source': str(source)[:120], 'message': str(message)[:2000],
             'detail': str(detail)[-6000:] if detail else None, 'conseil': conseil(f'{source}\n{message}\n{detail or ""}')}
        with VERROU:
            if f.exists() and f.stat().st_size > TAILLE: f.replace(D / 'atelier.1.log')
            with f.open('a', encoding='utf-8') as o: o.write(json.dumps(e, ensure_ascii=False) + '\n')
        return e
    except OSError: return None


def recents(n=100, dossier=None):
    """les n derniers evenements, le plus recent d'abord"""
    try: L = (Path(dossier or DOSSIER) / 'atelier.log').read_text(encoding='utf-8', errors='replace').splitlines()[-n:]
    except OSError: return []
    out = []
    for l in reversed(L):
        try: out.append(json.loads(l))
        except ValueError: pass
    return out
