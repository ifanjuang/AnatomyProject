"""A importer avant gsplat : compilateur MSVC 14.44 + CUDA 12.8 pour la compilation a la volee, cache sous la racine des outils.
La premiere compilation (~10 min) a deja ete faite dans <racine>/models/torch_extensions/gsplat_cuda."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); import chemins as _ch; RAC = _ch.RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import os, glob
VS = _ch.VCVARS.replace('\\', '/').split('/VC/Auxiliary')[0]
msvc = sorted(glob.glob(f'{VS}/VC/Tools/MSVC/14.44*'))
cuda = _ch.CUDA
if msvc:
    m = msvc[-1]; sdk = sorted(glob.glob('C:/Program Files (x86)/Windows Kits/10/Include/10.*'))
    os.environ['PATH'] = os.pathsep.join([f'{m}/bin/Hostx64/x64', f'{cuda}/bin', os.environ.get('PATH', '')])
    inc = [f'{m}/include']; lib = [f'{m}/lib/x64']
    if sdk:
        v = os.path.basename(sdk[-1]); k = 'C:/Program Files (x86)/Windows Kits/10'
        inc += [f'{k}/Include/{v}/{x}' for x in ('ucrt', 'shared', 'um', 'winrt')]; lib += [f'{k}/Lib/{v}/{x}/x64' for x in ('ucrt', 'um')]
    os.environ.setdefault('INCLUDE', os.pathsep.join(inc)); os.environ.setdefault('LIB', os.pathsep.join(lib))
os.environ.setdefault('CUDA_HOME', cuda); os.environ.setdefault('DISTUTILS_USE_SDK', '1')
_pret = RAC + '/models/torch_extensions'
if glob.glob(_pret + '/gsplat_cuda/gsplat_cuda.pyd'): os.environ['TORCH_EXTENSIONS_DIR'] = _pret      # deja compile : le lanceur peut donner un autre cache, vide
os.environ.setdefault('TORCH_EXTENSIONS_DIR', _pret); os.environ.setdefault('TORCH_CUDA_ARCH_LIST', '8.9')
