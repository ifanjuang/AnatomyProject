"""Reglage « hauteurs » du moteur Orbite 360 : vues d'en haut et d'en bas ajoutees a une sortie d'Orbite 360. worker, -I.
usage : tours_hauteur.py guides <sortie> <splats.ply> <degres...>     rend chaque tour incline ; magenta : ce que les tours deja faits n'ont jamais bien vu -> guide_<degres>.mp4
        tours_hauteur.py redessine <sortie> <degres> [reference] [--consigne TEXTE] [--graine N]      CrossView Warp (MiniMax H3) -> cv_<degres>/*.png ; reference : dossier d'images, le tour a 0 par defaut
        tours_hauteur.py entraine <sortie> <nom> <pas> [degres...] [--depuis-brut] [--remplace]    splats sur le tour a 0 et ces tours -> gaussians_<nom>.ply
<sortie> : gaussians.ply, cameras.json et tour/ (entraine_tour.py --garde-tour). degres > 0 : camera plus haute.
Dessus du crane et dessous du menton sont inventes : coherents, pas mesures."""
import json, shutil, sys
from pathlib import Path
import numpy as np
T = Path(__file__).parent; sys.path.insert(0, str(T))
import entraine_tour as E, orbite360 as O
from entraine_tour import centre, leve
N, GRIS, MAGENTA = 640, 128, (255, 0, 255)
LORA, TURBO = 'MiniMax-H3_Ref2VA-LoRA-CrossView-Warp_v1_3500.safetensors', 'minimax_h3_dmd_ref2va_8step_turbo_pruned.safetensors'
CONSIGNE = 'crossview'                                                    # seule legende de l'entrainement du LoRA


def cams(S, n=O.IMAGES - 1):
    C = O.cameras(json.loads((S / 'cameras.json').read_text(encoding='utf-8'))); return E.chemin(C, n), np.median([k for _, k in C.values()], 0)


def rendu(ply, V, K, n=N):
    """[(image, profondeur, opacite)] ; profondeur et opacite restent sur la carte"""
    import gsplat_env, torch; from gsplat import rasterization; from plyfile import PlyData
    v = PlyData.read(str(ply), mmap=False)['vertex'].data; t = lambda x: torch.tensor(np.asarray(x, np.float32), device='cuda'); q = lambda *L: t(np.stack([v[x] for x in L], -1)); k = np.array(K, float); k[:2] *= n / O.CADRE; R = []
    p = q('x', 'y', 'z'), q(*[f'rot_{i}' for i in range(4)]), q(*[f'scale_{i}' for i in range(3)]).exp(), q('opacity')[:, 0].sigmoid(), (q(*[f'f_dc_{i}' for i in range(3)]) * E.C0 + .5).clamp(0, 1)
    for w in V:
        with torch.no_grad(): a, al, _ = rasterization(*p, t(w)[None], t(k)[None], n, n, packed=True, render_mode='RGB+ED')
        R.append((((a[0, ..., :3] + (1 - al[0]) * GRIS / 255).clamp(0, 1) * 255).byte().cpu().numpy(), a[0, ..., 3], al[0, ..., 0]))
    return R, k


def bien_vu(A, Vh, B, Vb, k, cos=.35, tol=.012):
    """par pixel des vues inclinees A : une camera deja faite voit ce point, a la meme profondeur et pas de biais"""
    import torch, torch.nn.functional as F
    t = lambda x: torch.tensor(np.asarray(x, np.float32), device='cuda'); k = t(k); n_ = A[0][1].shape[0]; g = torch.arange(n_, device='cuda') + .5; y, x = torch.meshgrid(g, g, indexing='ij'); r = torch.stack([(x - k[0, 2]) / k[0, 0], (y - k[1, 2]) / k[1, 1], torch.ones_like(x)], -1); C = [(z, t(w), t(np.linalg.inv(w))) for (_, z, _), w in zip(B, Vb)]; R = []
    for (_, z, _), w in zip(A, Vh):
        W = t(np.linalg.inv(w)); P, Q = ((r * d[..., None]) @ W[:3, :3].T + W[:3, 3] for d in (z, F.avg_pool2d(z[None, None], 7, 1, 3)[0, 0]))
        n = torch.cross(Q.roll(-3, 1) - Q.roll(3, 1), Q.roll(-3, 0) - Q.roll(3, 0), dim=-1); n = n / n.norm(dim=-1, keepdim=True).clamp_min(1e-9); n = n * -torch.sign((n * (P - W[:3, 3])).sum(-1, keepdim=True)); ok = torch.zeros_like(z, dtype=torch.bool)
        for zb, V, Wb in C:
            q = P @ V[:3, :3].T + V[:3, 3]; u = (q[..., :2] / q[..., 2:].clamp_min(1e-6) * k[[0, 1], [0, 1]] + k[:2, 2]) / n_ * 2 - 1; s = F.grid_sample(zb[None, None], u[None], align_corners=False)[0, 0]; d = Wb[:3, 3] - P; d = d / d.norm(dim=-1, keepdim=True)
            ok |= ((s - q[..., 2]).abs() < tol * q[..., 2]) & ((n * d).sum(-1) > cos) & (u.abs().amax(-1) < 1)
        R.append(ok.cpu().numpy())
    return R


def peint(im, vu, opacite):
    """(image, part de la personne en magenta) ; les miettes sont laissees"""
    import cv2
    m = (~vu & (opacite > .5)).astype(np.uint8); m = cv2.morphologyEx(cv2.medianBlur(m, 9), cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8)); _, l, s, _ = cv2.connectedComponentsWithStats(m); m = np.isin(l, 1 + np.flatnonzero(s[1:, 4] > 250)); im = im.copy(); im[m] = MAGENTA
    return im, float(m.sum() / max((opacite > .5).sum(), 1))


def film(p, I):
    import imageio_ffmpeg
    h, l = I[0].shape[:2]; w = imageio_ffmpeg.write_frames(str(p), (l, h), fps=24, codec='libx264', quality=9, macro_block_size=2); w.send(None); [w.send(np.ascontiguousarray(i).tobytes()) for i in I]; w.close()


def faits(S): return sorted(int(p.name[3:]) for p in S.glob('cv_*') if p.is_dir())


def guides(S, ply, D):
    V, K = cams(S); L = [0] + [d for d in faits(S) if d not in D]; Vb = np.concatenate([leve(V, d)[::6 * len(L)] for d in L]); B, k = rendu(ply, Vb, K)
    for d in D:
        Vh = leve(V, d); A, _ = rendu(ply, Vh, K); R = [peint(a[0], vu, a[2].cpu().numpy()) for a, vu in zip(A, bien_vu(A, Vh, B, Vb, k))]; film(S / f'guide_{d}.mp4', [i for i, _ in R] + [R[0][0]]); print(f'OK {d:+d} degres : {100 * np.mean([p for _, p in R]):.0f} % de la personne en magenta', flush=True)


def graphe(noms, graine=4, force=.8, consigne=CONSIGNE):
    X = lambda c, **i: {'class_type': c, 'inputs': i}
    return {'1': X('UNETLoader', unet_name=noms['diffusion_models'], weight_dtype='default'), '2': X('CLIPLoader', clip_name=noms['text_encoders'], type='minimax', device='default'), '3': X('VAELoader', vae_name=noms['vae']),
            '20': X('LoadVideo', file='reference.mp4'), '21': X('GetVideoComponents', video=['20', 0]), '22': X('LoadVideo', file='guide.mp4'), '23': X('GetVideoComponents', video=['22', 0]),
            '5': X('MiniMaxH3ReferenceToVideo', **{'clip': ['2', 0], 'vae': ['3', 0], 'prompt': consigne, 'width': N, 'height': N, 'length': O.IMAGES, 'ref_image_size': 'match', 'ref_videos.ref_video_0': ['21', 0]}),
            '15': X('MiniMaxH3AddGuide', positive=['5', 0], vae=['3', 0], latent=['5', 1], image=['23', 0], frame_idx=0), '6': X('LoraLoaderModelOnly', model=['1', 0], lora_name=noms['crossview'], strength_model=force),
            '16': X('LoraLoaderModelOnly', model=['6', 0], lora_name=noms['turbo'], strength_model=1.), '17': X('MiniMaxH3SigmaShift', model=['16', 0], shift_video=12., shift_audio=3.), '7': X('RandomNoise', noise_seed=graine), '8': X('BasicGuider', model=['17', 0], conditioning=['15', 0]),
            '9': X('KSamplerSelect', sampler_name='res_multistep'), '10': X('BasicScheduler', model=['17', 0], scheduler='simple', steps=8, denoise=1.), '11': X('SamplerCustomAdvanced', noise=['7', 0], guider=['8', 0], sampler=['9', 0], sigmas=['10', 0], latent_image=['5', 1]),
            '12': X('VAEDecode', samples=['11', 0], vae=['3', 0]), '13': X('SaveImage', images=['12', 0], filename_prefix='cv')}


def redessine(S, d, reference=None, *, consigne=CONSIGNE, graine=4):
    import comfy_local as C; from PIL import Image
    noms = {k: C.cherche(k, O.MODELES[k]) for k in ('diffusion_models', 'text_encoders', 'vae')} | {'crossview': C.cherche('loras', LORA), 'turbo': C.cherche('loras', TURBO)}
    if C.absents() or not all(noms.values()): raise ValueError('modèle absent : ' + ', '.join(k for k, x in noms.items() if not x))
    ref = Path(reference or S / 'tour')
    F = sorted(ref.glob('*.png'))[:O.IMAGES]
    if len(F) < O.IMAGES - 1: raise ValueError('tour de référence incomplet')
    with C.Comfy(options=('--cache-none',)) as c:
        film(c.D / 'entree/reference.mp4', [np.asarray(Image.open(f).convert('RGB').resize((N, N), Image.LANCZOS)) for f in F + F[:O.IMAGES - len(F)]]); shutil.copy2(S / f'guide_{d}.mp4', c.D / 'entree/guide.mp4')
        g = graphe(noms, graine=graine, consigne=consigne)
        L = c.execute(c.complete(g), '13')
        if len(L) not in (O.IMAGES - 1, O.IMAGES):
            raise ValueError('tour CrossView incomplet')
        D = S / f'cv_{d}'; shutil.rmtree(D, ignore_errors=True); D.mkdir(); [shutil.move(x, D / f'{i:03d}.png') for i, x in enumerate(L)]
    (D / 'crossview.json').write_text(json.dumps({
        'degres': d, 'consigne': consigne, 'graine': graine, 'images': len(L),
        'reference': ref.name if ref.name == 'tour' or (ref.name.startswith('cv_') and ref.name[3:].removeprefix('-').isdigit()) else 'autre dossier',
        'force': g['6']['inputs']['strength_model'], 'etapes': g['10']['inputs']['steps'],
    }, ensure_ascii=False), encoding='utf-8')
    print(f'OK {d:+d} degres : {len(L)} images', flush=True)


def entraine(S, nom, pas, D, *, depuis_brut=False, remplace=False):
    E.principal(S, pas, nom=nom, degres=D, depuis_brut=depuis_brut)
    if remplace:                                       # la suite de la chaine lit gaussians.ply
        shutil.copy2(S / 'gaussians.ply', S / 'gaussians_un_tour.ply'); shutil.copy2(S / f'gaussians_{nom}.ply', S / 'gaussians.ply')


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commandes = parser.add_subparsers(dest='commande', required=True)
    guide = commandes.add_parser('guides')
    dessin = commandes.add_parser('redessine')
    essai = commandes.add_parser('entraine')
    for p in (guide, dessin, essai):
        p.add_argument('sortie', type=Path)
    guide.add_argument('ply', type=Path)
    guide.add_argument('degres', type=int, nargs='+')
    dessin.add_argument('degres', type=int)
    dessin.add_argument('reference', nargs='?', type=Path)
    dessin.add_argument('--consigne', default=CONSIGNE)
    dessin.add_argument('--graine', type=int, default=4)
    essai.add_argument('nom')
    essai.add_argument('pas', type=int)
    essai.add_argument('degres', type=int, nargs='*')
    essai.add_argument('--depuis-brut', action='store_true')
    essai.add_argument('--remplace', action='store_true')
    a = parser.parse_args(argv)
    if a.commande == 'guides':
        guides(a.sortie, a.ply, a.degres)
    elif a.commande == 'redessine':
        redessine(a.sortie, a.degres, a.reference, consigne=a.consigne, graine=a.graine)
    else:
        entraine(a.sortie, a.nom, a.pas, a.degres, depuis_brut=a.depuis_brut, remplace=a.remplace)


if __name__ == '__main__':
    try: main()
    except ValueError as e: sys.exit(f'Tours en hauteur : {e}')
