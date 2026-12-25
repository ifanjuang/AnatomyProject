"""Toutes les sorties de Face Anything, sans rien telecharger : l'architecture vient du code installe, tous les poids du checkpoint. usage (python de Face Anything) : faceanything_complet.py <dossier du depot> <arguments de run_inference.py>"""
import runpy, sys
from pathlib import Path
D = Path(sys.argv[1]).resolve(); sys.path[:0] = [str(D), str(D / 'src')]
import torch
from depth_anything_3.api import DepthAnything3
DepthAnything3.from_pretrained = classmethod(lambda c, *a, **k: c(model_name='da3-giant'))
_lit = DepthAnything3.load_state_dict
def charge(self, *a, **k):
    r = _lit(self, *a, **k)
    if r.missing_keys: sys.exit(f'poids Face Anything incomplets : {len(r.missing_keys)} couches absentes, dont {r.missing_keys[0]}')      # sinon elles resteraient au hasard
    return r
DepthAnything3.load_state_dict = charge
sys.argv = [str(D / 'run_inference.py'), *sys.argv[2:]]; runpy.run_path(sys.argv[0], run_name='__main__')
