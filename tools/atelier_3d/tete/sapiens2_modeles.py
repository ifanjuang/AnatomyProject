"""Modeles Sapiens2 du projet, un seul endroit. Tout en 5B, sauf le detourage : aucune 5B publiee.
Corps du reseau en bf16, tetes de sortie en float32 : en bf16 la profondeur sort en marches de 2 a 4 mm (16 Go, ~1,5 s par photo).
Deux 5B ne tiennent pas ensemble sur 24 Go : charger, tout calculer, puis liberer()."""
MODELES = {'pointmap': ('facebook/sapiens2-pointmap-5b', '75ccdf5a89f5d7e75c498dfd08c4b333a56a11ec', 'AutoModelForPointmapEstimation'),
           'normales': ('facebook/sapiens2-normal-5b', '898f7c3a0273d3132028789d242257a0aa87314e', 'AutoModelForNormalEstimation'),
           'detourage': ('facebook/sapiens2-matting-1b', '88b79074a58a0e2bb5befc00a237488c43cd94da', 'AutoModelForImageMatting'),
           'seg': ('facebook/sapiens2-seg-5b', '47b971713694b520460b7afcec0f233ef696916f', 'AutoModelForSemanticSegmentation')}
SIGNATURE = ' '.join(f'{k}={v[0]}' for k, v in MODELES.items()) + ' tetes=float32'      # change de modele : l'atelier recalcule
def charge(quoi):
    """(processeur, reseau, type des nombres)"""
    import torch, transformers as T
    mid, rev, cls = MODELES[quoi]; dt = torch.bfloat16 if mid.endswith('-5b') else torch.float32
    net = getattr(T, cls).from_pretrained(mid, revision=rev, dtype=dt, device_map={'': 'cuda'}).eval()      # droit sur la carte : une copie en RAM coutait 10 Go de plus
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
