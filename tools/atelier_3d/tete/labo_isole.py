"""Fix ecrit a la demande, lance a part : il recoit des tableaux et rend des tableaux. Ni fichier, ni reseau, ni autre programme. worker, -I.
usage : labo_isole.py <entree.npz> <code.py> <reglages.json> <sortie.npz>
Trois barrieres : le texte est relu avant (imports permis, noms interdits), Windows limite memoire et programmes lances, et Python refuse fichiers et reseau pendant le calcul."""
import ast, json, sys
PERMIS = ('math', 'numpy', 'scipy.ndimage', 'scipy.spatial', 'scipy.interpolate', 'scipy.optimize', 'scipy.sparse', 'scipy.linalg', 'scipy.special')
INTERDITS = {'open', 'exec', 'eval', 'compile', 'input', 'breakpoint', 'globals', 'locals', 'vars', 'getattr', 'setattr', 'delattr', 'dir', 'type', 'super', 'object', 'memoryview', 'help', 'exit', 'quit'}
ATTRIBUTS = {'load', 'save', 'savez', 'savez_compressed', 'savetxt', 'loadtxt', 'genfromtxt', 'fromfile', 'tofile', 'fromregex', 'memmap', 'open_memmap', 'ctypeslib', 'ctypes', 'DataSource', 'dump', 'dumps', 'f2py', 'testing', 'lib', 'core', 'sys', 'os', 'show_config', 'show_runtime', 'format', 'format_map', 'load_library', 'LowLevelCallable', 'load_npz', 'save_npz', 'gi_frame', 'f_globals', 'f_builtins', 'f_back', 'tb_frame', 'cr_frame', 'ag_frame'}
GO = 16


def relit(code):
    """refuse un code qui sort de son role, avec la raison"""
    if not isinstance(code, str) or not 1 <= len(code) <= 20000: raise ValueError('code vide ou trop long (20 000 caractères au plus)')
    try: arbre = ast.parse(code)
    except (SyntaxError, ValueError, RecursionError) as e: raise ValueError(f'code illisible : {e}')
    permis = lambda n: n in PERMIS
    for x in ast.walk(arbre):
        if isinstance(x, ast.Match): raise ValueError('match non permis')      # lit des attributs sans passer par le controle
        if isinstance(x, ast.Import) and not all(permis(a.name) for a in x.names): raise ValueError('import non permis : ' + ', '.join(a.name for a in x.names))
        if isinstance(x, ast.ImportFrom):
            L = [f'{x.module}.{a.name}' for a in x.names]
            if x.level or not (permis(x.module) or x.module == 'scipy' and all(map(permis, L))): raise ValueError(f'import non permis : {x.module}')
            if any(a.name in ATTRIBUTS | {'*'} or a.name.startswith('_') for a in x.names): raise ValueError('import non permis : ' + ', '.join(L))
        if isinstance(x, ast.Name) and (x.id in INTERDITS or x.id.startswith('__')): raise ValueError(f'nom non permis : {x.id}')
        if isinstance(x, ast.Attribute) and (x.attr in ATTRIBUTS or x.attr.startswith('_')): raise ValueError(f'attribut non permis : {x.attr}')
    if not any(isinstance(x, ast.FunctionDef) and x.name == 'corrige' and len(x.args.args) == 3 for x in arbre.body): raise ValueError('il faut une fonction corrige(N, S, r)')
    return arbre


def borne():
    """Windows : memoire plafonnee, aucun autre programme"""
    if sys.platform != 'win32': return
    import ctypes as C; from ctypes import wintypes as W
    class Base(C.Structure): _fields_ = [('a', C.c_int64), ('b', C.c_int64), ('drapeaux', W.DWORD), ('c', C.c_size_t), ('d', C.c_size_t), ('actifs', W.DWORD), ('e', C.c_size_t), ('f', W.DWORD), ('g', W.DWORD)]
    class Etendu(C.Structure): _fields_ = [('base', Base), ('es', C.c_uint64 * 6), ('processus', C.c_size_t), ('travail', C.c_size_t), ('h', C.c_size_t), ('i', C.c_size_t)]
    k = C.WinDLL('kernel32', use_last_error=True); k.CreateJobObjectW.restype = W.HANDLE; k.CreateJobObjectW.argtypes = [C.c_void_p, W.LPCWSTR]; k.GetCurrentProcess.restype = W.HANDLE
    k.SetInformationJobObject.argtypes = [W.HANDLE, C.c_int, C.c_void_p, W.DWORD]; k.AssignProcessToJobObject.argtypes = [W.HANDLE, W.HANDLE]
    j = k.CreateJobObjectW(None, None); e = Etendu(); e.base.drapeaux = 0x8 | 0x100; e.base.actifs = 1; e.processus = GO << 30
    if not j or not k.SetInformationJobObject(j, 9, C.byref(e), C.sizeof(e)) or not k.AssignProcessToJobObject(j, k.GetCurrentProcess()): raise SystemExit('isolement impossible sur ce poste')


def ferme():
    """apres cet appel, Python refuse fichiers, reseau, programmes et bibliotheques natives"""
    refuse = ('open', 'socket.', 'subprocess.', 'os.', 'shutil.', 'tempfile.', 'winreg.', 'ctypes.', 'glob.', 'pathlib.', 'urllib.', 'http.', 'ftplib.', 'smtplib.', 'mmap.', 'import', 'compile', 'exec', 'pickle.', 'marshal.', 'code.', 'sys._getframe', 'sys.addaudithook', 'gc.', 'msvcrt.', '_winapi.')
    def garde(nom, args, refuse=refuse):
        if nom.startswith(refuse): raise PermissionError(f'non permis pendant un fix : {nom}')
    sys.addaudithook(garde)


def controle(N, M):
    """le resultat est-il un nuage utilisable ?"""
    import numpy as np
    formes = {'P': 3, 'c': 3, 'o': 0, 's': 3, 'q': 4}
    if not isinstance(M, dict) or set(M) != set(formes): raise ValueError('corrige doit rendre {P, c, o, s, q}')
    M = {k: np.asarray(M[k], np.float64) for k in formes}; n = len(M['P'])
    if not .3 * len(N['P']) <= n <= min(4_000_000, 3 * len(N['P'])): raise ValueError(f'nombre de points anormal : {n}')
    for k, d in formes.items():
        if M[k].shape != ((n, d) if d else (n,)): raise ValueError(f'{k} : forme inattendue {M[k].shape}')
        if not np.isfinite(M[k]).all(): raise ValueError(f'{k} : valeurs invalides')
    M['c'], M['o'], M['s'] = M['c'].clip(0, 1), M['o'].clip(1e-4, 1 - 1e-4), M['s'].clip(1e-6, .1); l = np.linalg.norm(M['q'], axis=1, keepdims=True)
    if (l < 1e-6).any(): raise ValueError('q : rotation nulle')
    M['q'] /= l; return M


def principal(entree, code, reglages, sortie):
    import builtins, math, numpy as np
    import scipy.interpolate, scipy.linalg, scipy.ndimage, scipy.optimize, scipy.sparse.linalg, scipy.spatial, scipy.special
    arbre = relit(open(code, encoding='utf-8').read()); r = json.loads(open(reglages, encoding='utf-8').read()); Z = np.load(entree); N = {k: Z['N_' + k] for k in 'Pcosq'}; S = {k[2:]: Z[k] for k in Z.files if k.startswith('S_')}; avant = {k: v.copy() for k, v in N.items()}
    np.linalg.svd(np.eye(3)); scipy.spatial.cKDTree(np.eye(3)).query(np.eye(3), workers=-1); scipy.ndimage.gaussian_filter(np.eye(3), 1); prog = compile(arbre, 'fix', 'exec'); f = open(sortie, 'wb')
    noms = ('abs', 'all', 'any', 'bool', 'dict', 'divmod', 'enumerate', 'filter', 'float', 'frozenset', 'int', 'isinstance', 'iter', 'len', 'list', 'map', 'max', 'min', 'next', 'pow', 'range', 'reversed', 'round', 'set', 'slice', 'sorted', 'str', 'sum', 'tuple', 'zip', 'ValueError', 'True', 'False', 'None')
    faits = {'math': math, 'numpy': np, 'scipy': scipy, **{'scipy.' + k: getattr(scipy, k) for k in ('ndimage', 'spatial', 'interpolate', 'optimize', 'sparse', 'linalg', 'special')}}
    def importe(nom, g=None, l=None, liste=(), niveau=0):
        if nom not in faits:                                              # numpy se rappelle lui-meme ; le texte du fix, lui, est deja relu
            if nom.split('.')[0] in ('numpy', 'scipy') and nom in sys.modules: return sys.modules[nom] if liste else sys.modules[nom.split('.')[0]]
            raise ImportError(nom)
        return faits[nom] if liste or '.' not in nom else faits[nom.split('.')[0]]
    B = {k: getattr(builtins, k) for k in noms if hasattr(builtins, k)} | {'__import__': importe, 'print': lambda *a, **k: None}; G = {'__builtins__': B, '__name__': 'fix'}; erreurs = (ArithmeticError, LookupError, TypeError, ValueError, NameError, AttributeError, ImportError, MemoryError, PermissionError, RuntimeError, AssertionError)
    borne(); faux = compile('exec(p, G)', 'lance', 'exec'); import types; lance = types.FunctionType(prog, G)      # sans exec : rien a ouvrir dans la garde
    del faux; ferme()
    try: lance(); M = controle(avant, G['corrige'](N, S, r))
    except erreurs as e:
        t, n = e.__traceback__, None
        while t: n = t.tb_lineno if t.tb_frame.f_code.co_filename == 'fix' else n; t = t.tb_next
        if isinstance(e, ValueError) and n in {x.lineno for x in ast.walk(arbre) if isinstance(x, ast.Raise)}: print(str(e)[:200], file=sys.stderr); return 3      # le fix dit lui-meme qu'il ne s'applique pas
        print(f'{type(e).__name__}{f" ligne {n}" if n else ""} : {str(e)[:200]}', file=sys.stderr); return 1
    for k in ('P', 'c', 'o', 's', 'q'): np.lib.format.write_array(f, M[k].astype(np.float32), allow_pickle=False)
    f.close(); return 0


if __name__ == '__main__':
    if len(sys.argv) != 5: sys.exit(__doc__)
    try: sys.exit(principal(*sys.argv[1:]))
    except ValueError as e: sys.exit(str(e))
