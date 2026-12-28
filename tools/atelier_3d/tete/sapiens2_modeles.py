"""Modeles Sapiens2 du projet, un seul endroit. Tout en 5B, sauf le detourage : aucune 5B publiee.
Corps du reseau en bf16, tetes de sortie en float32 : en bf16 la profondeur sort en marches de 2 a 4 mm (16 Go, ~1,5 s par photo).
Deux 5B ne tiennent pas ensemble sur 24 Go : charger, tout calculer, puis liberer()."""
MODELES = {'pointmap': ('facebook/sapiens2-pointmap-5b', '75ccdf5a89f5d7e75c498dfd08c4b333a56a11ec', 'AutoModelForPointmapEstimation'),
           'normales': ('facebook/sapiens2-normal-5b', '898f7c3a0273d3132028789d242257a0aa87314e', 'AutoModelForNormalEstimation'),
           'detourage': ('facebook/sapiens2-matting-1b', '88b79074a58a0e2bb5befc00a237488c43cd94da', 'AutoModelForImageMatting'),
           'seg': ('facebook/sapiens2-seg-5b', '47b971713694b520460b7afcec0f233ef696916f', 'AutoModelForSemanticSegmentation')}
SIGNATURE = ' '.join(f'{k}={v[0]}' for k, v in MODELES.items()) + ' tetes=float32'      # change de modele : l'atelier recalcule
class Tranche:
    """un tenseur d'un fichier safetensors, lu seulement quand on le demande"""
    def __init__(self, fichier, debut, infos): self.fichier, self.debut, self.infos = fichier, debut, infos
    def get_shape(self): return self.infos['shape']
    def get_dtype(self): return self.infos['dtype']
    def __getitem__(self, i):
        import torch
        t = {'F64': torch.float64, 'F32': torch.float32, 'F16': torch.float16, 'BF16': torch.bfloat16, 'I64': torch.int64, 'I32': torch.int32, 'U8': torch.uint8, 'BOOL': torch.bool}[self.infos['dtype']]
        a, z = self.infos['data_offsets']; b = bytearray(z - a)
        with open(self.fichier, 'rb') as f:
            f.seek(self.debut + a)
            if f.readinto(b) != z - a: raise OSError(f'modèle incomplet : {self.fichier}')
        return (torch.frombuffer(b, dtype=t) if b else torch.empty(0, dtype=t)).reshape(self.infos['shape'])[i]
class Lecteur:
    """remplace safetensors.safe_open : sous Windows il reserve en memoire la taille du fichier entier (20 Go pour une 5B), et echoue si d'autres logiciels sont ouverts"""
    def __init__(self, fichier, *_, **__):
        import json, struct
        with open(fichier, 'rb') as f: n = struct.unpack('<Q', f.read(8))[0]; self.t = json.loads(f.read(n))
        self.t.pop('__metadata__', None); self.fichier, self.debut = fichier, 8 + n
    def keys(self): return list(self.t)
    def get_slice(self, k): return Tranche(self.fichier, self.debut, self.t[k])
    def get_tensor(self, k): return self.get_slice(k)[...]
    def __enter__(self): return self
    def __exit__(self, *_): pass
def ouvre_par_morceaux():
    """chargement des modeles tenseur par tenseur, le temps d'un from_pretrained"""
    import contextlib, sys
    from unittest import mock
    from transformers import modeling_utils as mu
    return mock.patch.object(mu, 'safe_open', Lecteur) if sys.platform == 'win32' and hasattr(mu, 'safe_open') else contextlib.nullcontext()
def charge(quoi):
    """(processeur, reseau, type des nombres)"""
    import torch, transformers as T
    mid, rev, cls = MODELES[quoi]; dt = torch.bfloat16 if mid.endswith('-5b') else torch.float32
    with ouvre_par_morceaux(): net = getattr(T, cls).from_pretrained(mid, revision=rev, dtype=dt, device_map={'': 'cuda'}).eval()      # droit sur la carte : une copie en RAM coutait 10 Go de plus
    if dt != torch.float32:
        f32 = lambda x: x.float() if torch.is_tensor(x) and x.is_floating_point() else type(x)(map(f32, x)) if type(x) in (list, tuple) else x
        for n, c in net.named_children():
            if n != 'model': c.float().register_forward_pre_hook(lambda _, a, k: (f32(a), {q: f32(v) for q, v in k.items()}), with_kwargs=True)
    return T.AutoImageProcessor.from_pretrained(mid, revision=rev), net, dt
def points(m, im):
    """carte de points (h, w, 3) d'une image PIL"""
    import torch
    pp, net, dt = m; hw = (im.height, im.width)
    with torch.inference_mode():
        o = net(**pp(im, return_tensors='pt').to('cuda', dt))
        for k in list(o.keys()):
            if torch.is_tensor(o[k]): o[k] = o[k].float()
        P = pp.post_process_pointmap_estimation(o, source_sizes=[hw], target_sizes=[hw])[0]['pointmap']
    return P.float().cpu().numpy().transpose(1, 2, 0)
def normales(m, im):
    """normales (h, w, 3) d'une image PIL, repere camera (x a droite, y vers le bas, z vers l'avant), tournees vers la camera"""
    import torch
    pp, net, dt = m; hw = (im.height, im.width)
    with torch.inference_mode():
        o = net(**pp(im, return_tensors='pt').to('cuda', dt)); o['normals'] = o['normals'].float()
        N = pp.post_process_normal_estimation(o, source_sizes=[hw], target_sizes=[hw])[0]['normals']
    return N.float().cpu().numpy().transpose(1, 2, 0) * [1, -1, -1]      # axes verifies sur 18 photos
def zones(m, im):
    """etiquettes de segmentation (h, w) d'une image PIL"""
    import torch
    sp, net, dt = m
    with torch.inference_mode():
        o = net(**sp(im, return_tensors='pt').to('cuda', dt)); o['logits'] = o['logits'].float()
        s = sp.post_process_semantic_segmentation(o, target_sizes=[(im.height, im.width)])[0]
    return s.cpu().numpy().astype('uint8')
def liberer():
    import gc, torch
    gc.collect(); torch.cuda.empty_cache()
