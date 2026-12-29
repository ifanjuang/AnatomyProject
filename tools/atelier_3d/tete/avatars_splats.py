"""LAM, UIKA et GAGAvatar : leur tete en splats au repos, dans un .ply ordinaire. Lance par le python du moteur, depuis son depot.
usage : avatars_splats.py <lam|uika|gagavatar> <dossier du depot> <dossier de photos> <dossier de sortie>   -> <sortie>/<moteur>.ply
Ces depots ecrivent des videos pilotees par le visage d'une autre personne ; ici rien n'est anime : seules la ou les photos servent.
LAM et GAGAvatar lisent une photo, UIKA toutes. GAGAvatar peint 32 canaux qu'un second reseau finit a l'ecran : seules ses 3 premieres couleurs vont dans le .ply."""
import os, sys
from pathlib import Path
import numpy as np


def ecrit(f, xyz, rvb, opacite, echelle, rot):
    """gaussiennes du .ply habituel ; rvb et opacite de 0 a 1, echelle en unites du nuage, rot = (w, x, y, z)"""
    from plyfile import PlyData, PlyElement
    a = [np.asarray(x.detach().float().cpu() if hasattr(x, 'detach') else x, np.float32).reshape(len(xyz), -1) for x in (xyz, rvb, opacite, echelle, rot)]
    a[1] = (a[1] - .5) / .28209479177387814; o = np.clip(a[2], 1e-4, 1 - 1e-4); a[2] = np.log(o / (1 - o)); a[3] = np.log(np.maximum(a[3], 1e-8))
    noms = ['x', 'y', 'z', *(f'f_dc_{i}' for i in range(3)), 'opacity', *(f'scale_{i}' for i in range(3)), *(f'rot_{i}' for i in range(4))]; M = np.concatenate(a, 1); M = M[np.isfinite(M).all(1)]
    if not len(M): raise ValueError('aucune gaussienne valide')
    v = np.empty(len(M), [(n, 'f4') for n in noms])
    for i, n in enumerate(noms): v[n] = M[:, i]
    Path(f).parent.mkdir(parents=True, exist_ok=True); PlyData([PlyElement.describe(v, 'vertex')]).write(str(f)); print(f'OK {Path(f).name} : {len(v)} splats', flush=True)


def anciens_noms(d):
    """ces depots visent d'anciennes versions : noms retires de NumPy, SciPy et Python, et DINOv2 lu sur ce poste au lieu de GitHub"""
    import inspect, scipy.integrate, torch
    for n, t in (('bool', bool), ('int', int), ('float', float), ('complex', complex), ('object', object), ('str', str), ('unicode', str)):
        if n not in np.__dict__: setattr(np, n, t)
    if not hasattr(inspect, 'getargspec'): inspect.getargspec = inspect.getfullargspec
    if not hasattr(scipy.integrate, 'simps'): scipy.integrate.simps = scipy.integrate.simpson
    import zipfile
    lit = torch.load      # un reseau TorchScript n'est pas un fichier de poids : PyTorch 2.6 refuse de le lire par torch.load
    def lit_poids(f, *a, map_location=None, **k):
        if isinstance(f, (str, os.PathLike)) and zipfile.is_zipfile(f) and any(n.endswith('/constants.pkl') for n in zipfile.ZipFile(f).namelist()): return torch.jit.load(str(f), map_location=map_location)
        return lit(f, *a, map_location=map_location, **k)
    torch.load = lit_poids
    try: import onnx, onnx2torch.converter as conv; conv.safe_shape_inference = lambda f, **k: onnx.shape_inference.infer_shapes(f if isinstance(f, onnx.ModelProto) else onnx.load(str(f)), **k)      # son fichier temporaire reste verrouille sous Windows
    except ImportError: pass
    try:                                                                 # le suivi de l'iris de LAM ne prend a TensorFlow que son lecteur de petits modeles
        import types; from ai_edge_litert.interpreter import Interpreter
        sys.modules['tensorflow'] = types.SimpleNamespace(lite=types.SimpleNamespace(Interpreter=Interpreter)); import fdlite; del sys.modules['tensorflow']
    except ImportError: pass
    charge = torch.hub.load; local = Path(torch.hub.get_dir()) / 'facebookresearch_dinov2_main'
    torch.hub.load = lambda depot, *a, **k: charge(str(local), *a, **{**k, 'source': 'local'}) if depot == 'facebookresearch/dinov2' and local.is_dir() else charge(depot, *a, **k)


def photos(E): return sorted(p for p in Path(E).iterdir() if p.suffix.lower() in ('.png', '.jpg', '.jpeg', '.webp'))


def lam(E, S):
    import torch
    from einops import rearrange
    sys.argv = ['lam', '--config', 'configs/inference/lam-20k-8gpu.yaml', 'model_name=model_zoo/lam_models/releases/lam/lam-20k/step_045500/', f'image_input={E.as_posix()}', 'export_video=true', 'export_mesh=false']
    from lam.runners.infer import lam as L
    from importlib import import_module
    if os.name == 'nt': import pathlib; pathlib.PosixPath = pathlib.WindowsPath      # ses reglages de suivi contiennent des chemins ecrits sous Linux
    for n, mod in list(sys.modules.items()):                                 # tri des visages : la version Python du depot, l'autre n'accepte pas les entiers de Windows
        if n.endswith('.nms_wrapper'): mod.cpu_nms = import_module(n.rsplit('.', 1)[0] + '.nms.py_cpu_nms').py_cpu_nms
    inf = L.LAMInferrer(); suivi = inf.flametracking; src = photos(E)[0]
    for n in ('preprocess', 'tracking', 'export'): setattr(suivi, f'output_{n}', (S / 'suivi' / n).as_posix())
    for nom, f in (('decoupe', lambda: suivi.preprocess(src.as_posix())), ('suivi FLAME', suivi.optimize)):
        if f() != 0: raise ValueError(f'LAM : {nom} impossible sur cette photo')
        suivi.sub_output_dir = Path(suivi.sub_output_dir).as_posix()                  # il coupe ses chemins au « / »
    code, d = suivi.export()
    if code != 0: raise ValueError('LAM : export du suivi impossible')
    im = Path(d) / 'images/00000_00.png'; masque = Path(d) / 'fg_masks/00000_00.png'
    x, _, _, betas = L.preprocess_image(im.as_posix(), mask_path=masque.as_posix() if masque.is_file() else None, intr=None, pad_ratio=0, bg_color=1., max_tgt_size=None, aspect_standard=1., enlarge_ratio=[1., 1.], render_tgt_size=inf.cfg.source_size, multiply=14, need_mask=True, get_shape_param=True)
    m = inf.model.float().eval().cuda(); x = x.cuda().float(); fl = {'betas': betas[None].cuda(), **{k: torch.zeros(1, 1, n, device='cuda') for k, n in (('expr', 100), ('rotation', 3), ('neck_pose', 3), ('jaw_pose', 3), ('eyes_pose', 6), ('translation', 3))}}
    with torch.no_grad():
        q, fl = m.renderer.get_query_points(fl, device=x.device); p, t = m.forward_latent_points(x, camera=None, query_points=q); h = int(t.shape[1] ** .5)
        g = m.renderer.forward_gs(gs_hidden_features=p, query_points=q, flame_data=fl, additional_features={'image_feats': t, 'image': x, 'image_feats_bchw': rearrange(t, 'b (h w) c -> b c h w', h=h)})[0][0]
    ecrit(S / 'lam.ply', g.xyz, g.shs[:, :1].reshape(len(g.xyz), -1)[:, :3], g.opacity, g.scaling, g.rotation)


def uika(E, S):
    import torch
    sys.argv = ['uika', '--config', 'configs/infer_uika.yaml', f'inference.image_input={E.as_posix()}', 'inference.motion_dir=assets/motion/0000', f'inference.output_dir={S.as_posix()}']
    from uika.runners.infer import uika as U
    inf = next(c for c in vars(U).values() if isinstance(c, type) and hasattr(c, '_render_model'))(); c = inf.inf_cfg
    r = U.load_references(c.image_input, source_size=int(c.source_size), patch_size=U.infer_encoder_patch_size(str(inf.cfg.model.encoder_type)), matting_weights=c.matting.weights, head_detection_weights=c.head_detection.weights,
                          head_expand_scale=float(c.head_detection.expand_scale), head_confidence_threshold=float(c.head_detection.confidence_threshold), device=inf.device, background_color=1.)
    m = inf.model; im, ma = (x[None].to(inf.device, inf.dtype) for x in (r.images, r.masks))
    with torch.no_grad():
        uv, tout = m.forward_uv_projection(im, ma); g = m.gs_decoder(m.forward_uv_token(im, uv), m.renderer.get_shaped_cano_verts(torch.zeros(1, int(inf.cfg.model.shape_param_dim), device=im.device), im.device), tout)[0]
    ecrit(S / 'uika.ply', g.xyz, g.shs.reshape(len(g.xyz), -1)[:, :3], g.opacity, g.scaling, g.rotation)


def gagavatar(E, S):
    import torch, torchvision, inference as I
    moteur = I.TrackEngine(focal_length=12., device='cuda'); src = str(photos(E)[0]); s = moteur.track_image([torchvision.io.read_image(src, mode=torchvision.io.ImageReadMode.RGB).float()], [src])
    if not s: raise ValueError('GAGAvatar : aucun visage trouve sur cette photo')
    f = {k: torch.tensor(x) if isinstance(x, np.ndarray) else x for k, x in s[src].items()}; r = I.load_runtime('./assets/GAGAvatar.pt', 'cuda')
    b = I.move_to_device(torch.utils.data.default_collate([I.DriverData({'photo': f}, f, r.config.point_plane_size)[0]]), 'cuda')
    g = {k: x[0] for k, x in r.model.forward_gaussians(b).items()}
    ecrit(S / 'gagavatar.ply', g['xyz'], g['colors'][:, :3], g['opacities'], g['scales'], g['rotations'])


if __name__ == '__main__':
    m, d, E, S = sys.argv[1], *(Path(x).resolve() for x in sys.argv[2:5]); os.chdir(d); sys.path[:0] = [str(d)]
    anciens_noms(d)
    try: {'lam': lam, 'uika': uika, 'gagavatar': gagavatar}[m](E, S)
    except ValueError as x: sys.exit(str(x))
