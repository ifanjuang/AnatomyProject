"""Agrandir une photo ou une video generee, au choix de la methode. Tout passe par le ComfyUI a part de comfy_local.py, demarre puis arrete ici.
Trois familles : modeles d'agrandissement (comfy_local.MODELES), modeles qui redessinent la photo par tuiles (REDESSINE), suite d'images traitee ensemble (VIDEO).
Le detail ajoute est devine. Les couleurs et les formes larges restent celles de l'entree : seul le detail plus fin que `cale()` vient du modele.
usage : agrandir.py <travail.json>
travail.json : {"methode", "images": [chemins], "sortie": dossier, "facteur": 2, "cote_max": 4096, "detail": 0..1, "graine": 4, "video": false, "buts": ["couleur", "lumiere", "detail"], "texte": ""}
Ecrit <sortie>/images/000.jpg..., agrandi.json, et agrandi.mp4 pour une video."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import CH; _sys.path.pop()
import json, math, sys, time, uuid
from pathlib import Path
import numpy as np
T = Path(__file__).parent; sys.path.insert(0, str(T))
import comfy_local as C
CONSIGNE = 'Restore the photo: remove blur, noise and compression artifacts and recover sharp, natural detail, keeping the same composition, people and colors.'
GARDE = 'Keep the same person, face shape, expression, hair, clothes, framing and background.'
# corrections au choix : couleur et lumiere se font d'abord sur la photo entiere (voir corrige), detail pendant le redessin
BUTS = {'couleur': 'Correct the white balance and remove the color cast so that skin, whites and greys look natural.',
        'lumiere': 'Fix the lighting: soften harsh shadows and burnt highlights, bring back detail in dark areas, soft even natural light on the face.',
        'detail': 'Recover fine natural detail: skin texture and pores, eyelashes, eyebrows and single hair strands. Do not add spots, wrinkles or make-up.'}
# poids par dossier de modeles ; pas : etapes ; mp : taille d'une tuile, en millions de pixels
REDESSINE = {
    'klein3': dict(nom='FLUX 3 Klein', pas=8, mp=1.5, clip='flux3', consigne=CONSIGNE, poids={'diffusion_models': 'flux3_image_klein_int8_convrot.safetensors', 'text_encoders': 'qwen3vl_4b_int8_convrot.safetensors|qwen3vl_4b_fp8_scaled.safetensors', 'vae': 'flux2-vae.safetensors', 'loras': 'flux-3-image-klein-restore.safetensors'}),
    'fibo2': dict(nom='FIBO 2', pas=4, mp=1., clip='fibo2', consigne=CONSIGNE, poids={'diffusion_models': 'fibo2_edit_turbo_int8_convrot.safetensors', 'text_encoders': 'qwen3vl_4b_bf16.safetensors|qwen3vl_4b_fp8_scaled.safetensors', 'vae': 'flux2-vae.safetensors'}),
    'ideogram': dict(nom='Ideogram 4.6', pas=12, mp=2., clip='ideogram4', consigne='RSTRX. Restore this image to high quality: make it sharp, remove blur, noise and compression artifacts, and bring back natural fine detail and texture. Keep the content and colors unchanged.',
                     poids={'diffusion_models': 'ideogram_4.6_int8_convrot.safetensors', 'text_encoders': 'qwen3vl_8b_int8_convrot.safetensors', 'vae': 'flux2-vae.safetensors', 'loras': 'ID4.6_Up_lora.safetensors'})}
VIDEO = ('seedvr2', 'seedvr2_7b')                                         # traitent une suite d'images ensemble : pas de scintillement
LOT, RECOUVRE = 13, 3                                                     # images traitees ensemble, images communes a deux lots


def poids(m):
    """{dossier: nom pour ComfyUI} ; le premier fichier present de chaque liste, None s'il manque"""
    def trouve(d, f): return next((n for x in f.split('|') for y in ((d, 'clip') if d == 'text_encoders' else (d,)) if (n := C.cherche(y, x))), None)
    return {d: trouve(d, f) for d, f in REDESSINE[m]['poids'].items()}


def etat():
    """toutes les methodes : cle, nom, ce qui manque, et si elles savent traiter une video"""
    a = C.absents(); L = [{'cle': x['cle'], 'nom': x['nom'], 'manque': x['manque'], 'video': x['cle'] in VIDEO, 'redessine': False} for x in C.etat()]
    return L + [{'cle': k, 'nom': m['nom'], 'manque': a or [f"{d}/{m['poids'][d].split('|')[0]}" for d, n in poids(k).items() if not n], 'video': False, 'redessine': True} for k, m in REDESSINE.items()]


def coupes(n, t, commun):
    """debuts de tuiles de cote t couvrant n pixels, avec au moins `commun` pixels partages"""
    if n <= t: return [0]
    k = math.ceil((n - commun) / (t - commun)); return [round(i * (n - t) / (k - 1)) for i in range(k)]


def tuiles(l, h, mp, commun=128, multiple=32):
    """(tuile l, tuile h, [(x, y)]) ; une seule tuile si l'image tient dans mp"""
    rond = lambda v: max(multiple, math.ceil(v / multiple) * multiple)
    if l * h <= mp * 1e6: return rond(l), rond(h), [(0, 0)]
    c = math.sqrt(mp * 1e6); tl = min(rond(l), int(c) // multiple * multiple); th = min(rond(h), int(mp * 1e6 / tl) // multiple * multiple); tl = min(rond(l), int(mp * 1e6 / th) // multiple * multiple)
    return tl, th, [(x, y) for y in coupes(h, th, commun) for x in coupes(l, tl, commun)]


def rampe(n, avant, apres, commun):
    """poids d'une tuile le long d'un cote : fondu seulement la ou une autre tuile prend le relais"""
    w = np.ones(n, np.float32); r = (np.arange(commun, dtype=np.float32) + .5) / commun
    if avant: w[:commun] = r
    if apres: w[-commun:] = np.minimum(w[-commun:], r[::-1])
    return w


def cale(neuf, base, rayon):
    """couleurs et formes plus larges que `rayon` px reprises de l'entree ; le modele ne garde que le detail fin"""
    import cv2
    b = lambda x: cv2.GaussianBlur(x, (0, 0), rayon); return neuf + b(base) - b(neuf)


def graphe(m, tuile, l, h, noms, graine, texte='', consigne=None):
    """une tuile redessinee d'apres elle-meme ; nœuds de base de ComfyUI seulement"""
    N = lambda c, **i: {'class_type': c, 'inputs': i}; d = REDESSINE[m]; t = ' '.join(x for x in (consigne or d['consigne'], texte.strip()) if x)
    g = {'1': N('UNETLoader', unet_name=noms['diffusion_models'], weight_dtype='default'), '2': N('CLIPLoader', clip_name=noms['text_encoders'], type=d['clip'], device='default'), '3': N('VAELoader', vae_name=noms['vae']), '4': N('LoadImage', image=tuile)}
    if 'loras' in d['poids'] and not consigne: g['5'] = N('LoraLoaderModelOnly', model=['1', 0], lora_name=noms['loras'], strength_model=1.)
    M = ['5', 0] if '5' in g else ['1', 0]
    if m == 'fibo2':
        g |= {'6': N('TextEncodeFibo2', **{'clip': ['2', 0], 'prompt': t, 'negative_prompt': '', 'vae': ['3', 0], 'images.image_1': ['4', 0], 'width': l, 'height': h, 'batch_size': 1}),
              '10': N('KSampler', model=M, positive=['6', 0], negative=['6', 1], latent_image=['6', 2], seed=graine, steps=d['pas'], cfg=1., sampler_name='lcm', scheduler='sgm_uniform', denoise=1.)}
    else:
        g |= {'6': N('CLIPTextEncode', clip=['2', 0], text=t), '7': N('ConditioningZeroOut', conditioning=['6', 0]), '8': N('ReferenceMultiLatent', **{'positive': ['6', 0], 'negative': ['7', 0], 'vae': ['3', 0], 'resolution': 'keep resolution', 'images.image0': ['4', 0]})}
        if m == 'ideogram':
            g |= {'9': N('Ideogram4Scheduler', steps=d['pas'], width=l, height=h, mu=1.25, std=2.25, alpha=.25), '11': N('RandomNoise', noise_seed=graine), '12': N('BasicGuider', model=M, conditioning=['8', 0]), '13': N('KSamplerSelect', sampler_name='euler'),
                  '14': N('EmptyFlux2LatentImage', width=l, height=h, batch_size=1), '10': N('SamplerCustomAdvanced', noise=['11', 0], guider=['12', 0], sampler=['13', 0], sigmas=['9', 0], latent_image=['14', 0])}
        else: g['10'] = N('KSampler', model=M, positive=['8', 0], negative=['8', 1], latent_image=['8', 2], seed=graine, steps=d['pas'], cfg=1., sampler_name='euler', scheduler='simple', denoise=1.)
    return g | {'20': N('VAEDecode', samples=['10', 0], vae=['3', 0]), '21': N('SaveImage', images=['20', 0], filename_prefix='sortie')}


def corrige(c, im, m, buts, noms, graine, texte=''):
    """couleur et lumiere corrigees sur la photo entiere, reduite a une seule tuile : pas d'ecart d'une tuile a l'autre.
    Seules les formes larges de la correction sont reprises ; le dessin du visage reste celui de la photo"""
    import cv2; from PIL import Image
    k = min(1., math.sqrt(REDESSINE[m]['mp'] * 1e6 / (im.width * im.height))); l, h = (max(256, round(x * k / 32) * 32) for x in im.size); p = im.convert('RGB').resize((l, h), Image.LANCZOS); f = c.D / 'entree' / f'{uuid.uuid4().hex}.png'; p.save(f)
    s = c.execute(c.complete(graphe(m, f.name, l, h, noms, graine, texte, ' '.join([BUTS[b] for b in buts] + [GARDE]))), '21')[0]
    with Image.open(s) as o: a = np.asarray(o.convert('RGB').resize((l, h), Image.LANCZOS), np.float32)
    s.unlink(); f.unlink(); r = max(l, h) / 64; d = cv2.GaussianBlur(a - np.asarray(p, np.float32), (0, 0), r); print('  couleur et lumiere : photo entiere', flush=True)
    return Image.fromarray((np.asarray(im.convert('RGB'), np.float32) + cv2.resize(d, im.size, interpolation=cv2.INTER_CUBIC)).round().clip(0, 255).astype(np.uint8))


def redessine(c, im, m, facteur, cote_max, graine=4, detail=1., texte='', buts=()):
    """photo agrandie puis redessinee par tuiles ; detail : part du dessin neuf gardee"""
    from PIL import Image
    noms = poids(m); commun = 128
    if large := [b for b in ('couleur', 'lumiere') if b in buts]: im = corrige(c, im, m, large, noms, graine, texte)
    if 'detail' in buts: texte = ' '.join(x for x in (BUTS['detail'], texte.strip()) if x)
    l, h = C.taille(*im.size, facteur, cote_max); base = np.asarray(im.convert('RGB').resize((l, h), Image.LANCZOS), np.float32)
    tl, th, L = tuiles(l, h, REDESSINE[m]['mp'], commun); B = np.pad(base, ((0, max(0, th - h)), (0, max(0, tl - l)), (0, 0)), 'edge'); S, W = np.zeros_like(B), np.zeros(B.shape[:2], np.float32); X, Y = sorted({x for x, _ in L}), sorted({y for _, y in L})
    for n, (x, y) in enumerate(L):
        f = c.D / 'entree' / f'{uuid.uuid4().hex}.png'; b = B[y:y + th, x:x + tl]; Image.fromarray(b.round().clip(0, 255).astype(np.uint8)).save(f)
        s = c.execute(c.complete(graphe(m, f.name, tl, th, noms, graine, texte)), '21')[0]
        with Image.open(s) as o: a = np.asarray(o.convert('RGB').resize((tl, th), Image.LANCZOS), np.float32)
        s.unlink(); f.unlink(); w = rampe(th, y > Y[0], y < Y[-1], commun)[:, None] * rampe(tl, x > X[0], x < X[-1], commun)[None]
        S[y:y + th, x:x + tl] += cale(a, b, max(tl, th) / 48) * w[..., None]; W[y:y + th, x:x + tl] += w; print(f'  tuile {n + 1} / {len(L)}', flush=True)
    a = (S / np.maximum(W, 1e-6)[..., None])[:h, :l]; return Image.fromarray((base + (a - base) * detail).round().clip(0, 255).astype(np.uint8))


def mp4(f, L, ips=24):
    """images PIL de meme taille -> video H.264"""
    import imageio_ffmpeg
    l, h = (x // 2 * 2 for x in L[0].size); w = imageio_ffmpeg.write_frames(str(f), (l, h), fps=ips, codec='libx264', quality=8, macro_block_size=2, output_params=['-movflags', '+faststart']); w.send(None)
    for im in L: w.send(im.crop((0, 0, l, h)).tobytes())
    w.close()


def suite(c, L, m, facteur, cote_max, graine=42, detail=.5):
    """images d'une video agrandies ensemble par SeedVR2, par lots qui se recouvrent ; couleurs tenues image par image.
    A pleine force, cils et taches sont exageres et suivent mal le mouvement : la moitie du detail est gardee au depart"""
    import cv2; from PIL import Image
    l, h = (x // 2 * 2 for x in C.taille(*L[0].size, facteur, cote_max)); f = c.D / 'entree/suite.mp4'; import imageio_ffmpeg
    w = imageio_ffmpeg.write_frames(str(f), L[0].size, fps=24, codec='libx264', quality=None, macro_block_size=1, pix_fmt_out='yuv444p', output_params=['-crf', '4']); w.send(None)
    for im in L: w.send(im.convert('RGB').tobytes())
    w.close(); N = lambda k, **i: {'class_type': k, 'inputs': i}
    g = {'1': N('LoadVideo', file=f.name), '7': N('GetVideoComponents', video=['1', 0]), '2': N('SeedVR2LoadDiTModel', model=C.MODELES[m][3], device='cuda:0'), '3': N('SeedVR2LoadVAEModel', model=C.VAE, device='cuda:0', encode_tiled=True, decode_tiled=True),
         '4': N('SeedVR2VideoUpscaler', image=['7', 0], dit=['2', 0], vae=['3', 0], seed=graine, resolution=min(l, h), max_resolution=max(l, h), batch_size=LOT, uniform_batch_size=True, temporal_overlap=RECOUVRE, color_correction='lab'), '6': N('SaveImage', images=['4', 0], filename_prefix='suite')}
    S = c.execute(c.complete(g), '6'); R = []
    if len(S) != len(L): raise ValueError(f'agrandissement incomplet : {len(S)} images sur {len(L)}')
    for s, im in zip(S, L):
        with Image.open(s) as o: a = np.asarray(o.convert('RGB').resize((l, h), Image.LANCZOS), np.float32)
        s.unlink(); b = cv2.resize(np.asarray(im.convert('RGB'), np.float32), (l, h), interpolation=cv2.INTER_CUBIC); R.append(Image.fromarray((b + (cale(a, b, max(l, h) / 48) - b) * detail).round().clip(0, 255).astype(np.uint8)))
    return R


def images(L, m, facteur=2, cote_max=4096, detail=1., graine=4, video=False, texte='', buts=()):
    """rend les images PIL agrandies, dans l'ordre"""
    from PIL import Image, ImageChops
    if m not in REDESSINE and m not in C.MODELES: raise ValueError('méthode inconnue')
    if set(buts) - set(BUTS) or buts and m not in REDESSINE: raise ValueError('cette méthode ne suit pas de consigne')
    if video and m not in VIDEO: raise ValueError('cette méthode ne traite pas une vidéo')
    if a := next(x['manque'] for x in etat() if x['cle'] == m): raise ValueError('Agrandissement pas disponible : il manque ' + ', '.join(a))
    with C.Comfy(*([m] if m in C.MODELES else ['seedvr2'])) as c:
        if video: return suite(c, L, m, facteur, cote_max, graine, detail)
        R = []
        for im in L:
            if m in REDESSINE: R.append(redessine(c, im, m, facteur, cote_max, graine, detail, texte, buts)); continue
            o = c.agrandit(im, m, facteur, cote_max); R.append(o if detail >= 1 else Image.blend(im.convert('RGB').resize(o.size, Image.LANCZOS), o, detail))
        return R


def principal(j):
    from photos_outils import droite
    t = time.time(); S = Path(j['sortie']); L = [droite(p) for p in j['images']]; v = bool(j.get('video'))
    if not L or v and len({x.size for x in L}) > 1: raise ValueError('images absentes ou de tailles différentes')
    R = images(L, j['methode'], float(j.get('facteur', 2)), int(j.get('cote_max', 4096)), float(j.get('detail', 1)), int(j.get('graine', 4)), v, str(j.get('texte') or '')[:500], [str(b) for b in j.get('buts') or []]); (S / 'images').mkdir(parents=True)
    for i, im in enumerate(R): im.save(S / f'images/{i:03d}.jpg', quality=95, subsampling=0)
    if v: mp4(S / 'agrandi.mp4', R)
    (S / 'agrandi.json').write_text(json.dumps({'images': len(R), 'avant': L[0].size, 'apres': R[0].size, 'methode': j['methode'], 'secondes': round(time.time() - t)}), encoding='utf-8'); print(f'OK agrandi : {len(R)} image(s), {L[0].size} -> {R[0].size}, {time.time() - t:.0f} s', flush=True)


if __name__ == '__main__':
    try: principal(json.loads(Path(sys.argv[1]).read_text(encoding='utf-8')))
    except ValueError as e: sys.exit(str(e))
