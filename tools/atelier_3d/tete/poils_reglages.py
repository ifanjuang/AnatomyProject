"""Contrat densité des vrais poils : même sous-ensemble déterministe pour aperçu et Groom."""
import math
import numpy as np


def valide(o):
    o=o if isinstance(o,dict) else {}
    def borne(k, defaut, maximum):
        try: v=float(o.get(k,defaut))
        except (ValueError,TypeError): v=defaut
        return min(maximum,max(0.,v)) if math.isfinite(v) else defaut
    return {**{k:borne(k,0.,1.) for k in ('visage','bras','jambes')},'densite':borne('densite',1.,2.)}


def selection(a,o):
    r=valide(o); q=np.minimum(1,np.array([r['visage'],r['bras'],r['jambes'],r['bras']],np.float32)*np.float32(r['densite']))[a[:,12].astype(int)]
    h=np.mod(a[:,11].astype(np.float32)*np.float32(91.7),np.float32(1))
    return (q>0)&(h<=q)
