"""Rendu d'orbite d'un splat, puis réoptimisation pondérée après réparation de la vidéo.

usage : orbit_refine.py rendu PLY SORTIE --focale PX --taille LxH [--angle 30] [--images 73] [--largeur 960]
        orbit_refine.py optimiser PLY ORBITE SORTIE --reparees DOSSIER --photo IMAGE
                        [--temoin IMAGE CAMERA.json] [--part-photos 0.5] [--pas 600] [--couleurs-seules]

1. rendu : images de l'orbite (la première est la vue source), leurs caméras et leur couverture ;
2. réparer ces images hors de cet outil (ComfyUI, par exemple) en gardant les noms de fichiers ;
3. optimiser : reprend les splats sur la photo d'origine et les images réparées.

La photo pèse --part-photos des pas à elle seule ; les images réparées se partagent le reste, avec leurs
caméras d'origine. Aucun splat n'est ajouté : un grand trou ne se comble pas. Les images réparées sont
générées, pas observées. Seul le témoin (vraie photo jamais utilisée) dit si le résultat est meilleur.
Repère de la caméra source (OpenCV), comme les PLY Sharp2.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import binary_dilation

from canonical_ply import write
from ply_audit import columns, read_vertices
from refine_direct import RGB_FIELDS, camera_for_resize, rgb_from_sh, sh_from_rgb

SCHEMA = "sharp2.orbit/1"
FIELDS = dict(means=("x", "y", "z"), quats=("rot_0", "rot_1", "rot_2", "rot_3"),
              scales=("scale_0", "scale_1", "scale_2"))
MAX_ANGLE = 45.0


def load(path, device):
    """paramètres du splat : couleurs en [0,1], opacité en logit, échelles en log."""
    import torch
    vertices, _ = read_vertices(path, mmap=False)
    tensor = lambda a: torch.tensor(np.asarray(a, np.float32), device=device)
    params = {k: tensor(columns(vertices, v)) for k, v in FIELDS.items()}
    params["opacities"] = tensor(vertices["opacity"])
    params["colors"] = tensor(rgb_from_sh(columns(vertices, RGB_FIELDS)))
    return vertices, params


def render(backend, p, world_to_camera, K, size):
    """image RVB sur fond noir et couverture."""
    w, h = size
    rgb, alpha, _ = backend(p["means"], p["quats"], p["scales"].exp(), p["opacities"].sigmoid(), p["colors"],
                            world_to_camera[None], K[None], w, h, packed=True)
    return rgb[0], alpha[0, ..., 0]


def path_angles(angle, pitch, images):
    """balayage continu : face, gauche, face, droite, face."""
    t = np.linspace(0, 2 * math.pi, images)
    return angle * np.sin(t), pitch * np.sin(2 * t)


def save(path, rgb):
    Image.fromarray(np.rint(np.clip(rgb, 0, 1) * 255).astype(np.uint8)).save(path)


def picture(path, size):
    """image RVB [0,1] à la taille voulue ; refuse d'autres proportions."""
    im = Image.open(path).convert("RGB")
    w, h = size
    if abs(im.height / im.width / (h / w) - 1) > .02:
        raise ValueError(f"{Path(path).name} : proportions {im.width}x{im.height}, attendu {w}x{h}")
    return np.asarray(im.resize(size, Image.Resampling.LANCZOS), np.float32) / 255


def keep_subject(means, mask, focal, source_size):
    """splats du sujet : centre dans le masque, à une profondeur proche de la sienne.

    mask : masque de la photo source (0 = fond ; incertain et sujet gardés). Le décor situé juste derrière
    le sujet est écarté par la profondeur : profondeur de la surface visible ± la plus petite dimension apparente du sujet.
    """
    w, h = source_size
    m = Image.open(mask)
    if m.mode not in ("1", "L") or abs(m.height / m.width / (h / w) - 1) > .02:
        raise ValueError("masque attendu : image en niveaux de gris aux proportions de la photo source")
    m = np.asarray(m.convert("L").resize(source_size, Image.Resampling.NEAREST)) > 0
    if not m.any() or m.all():
        raise ValueError("masque entièrement vide ou plein")
    m = binary_dilation(m, iterations=max(1, w // 200))  # cheveux et bords
    z = means[:, 2]
    front = z > 1e-6
    u = np.where(front, means[:, 0] / np.where(front, z, 1) * focal + w / 2, -1)
    v = np.where(front, means[:, 1] / np.where(front, z, 1) * focal + h / 2, -1)
    inside = front & (u >= 0) & (u < w) & (v >= 0) & (v < h)
    inside[inside] = m[v[inside].astype(int), u[inside].astype(int)]
    if not inside.any():
        raise ValueError("aucun splat dans le masque : vérifier la focale et la taille")
    # profondeur du sujet : la surface la plus proche, case par case, et non tous les splats (le décor pèserait)
    cell = max(1, w // 64)
    keys = (v[inside].astype(int) // cell) * (w // cell + 1) + u[inside].astype(int) // cell
    _, slot = np.unique(keys, return_inverse=True)
    nearest = np.full(slot.max() + 1, np.inf)
    np.minimum.at(nearest, slot.ravel(), z[inside])
    middle = float(np.median(nearest))
    rows, cols = np.nonzero(m)
    extent = min(np.ptp(rows) + 1, np.ptp(cols) + 1) * middle / focal
    return inside & (np.abs(z - middle) <= extent)


def new_folder(path):
    path = Path(path)
    if path.exists() and any(path.iterdir()):
        raise ValueError(f"{path} n'est pas vide")
    path.mkdir(parents=True, exist_ok=True)
    return path


def crossview_path(views, width, focal_at_width):
    """réglages du nœud ComfyUI CrossViewWarp pour la même trajectoire.

    Même convention que le nœud : az positif = caméra à droite, el positif = caméra qui monte, autour d'un pivot
    visé. Le nœud estime sa propre géométrie (MoGe) : lui donner le masque du sujet comme pivot_mask.
    """
    return dict(use_keyframes=True, hfov=math.degrees(2 * math.atan(width / 2 / focal_at_width)),
                keyframes=[dict(f=i + 1, az=round(v["yaw"], 3), el=round(v["pitch"], 3), dist=1.0)
                           for i, v in enumerate(views)])


def render_orbit(ply, out, focal, source_size, *, angle=30.0, pitch=0.0, images=73, width=960,
                 mask=None, crossview=False, backend=None, device="cuda"):
    import torch
    from perspective_audit import camera
    if not (0 < angle <= MAX_ANGLE and 0 <= pitch <= MAX_ANGLE and images >= 5 and focal > 0):
        raise ValueError(f"angle dans ]0, {MAX_ANGLE:g}], au moins 5 images, focale positive")
    if backend is None:
        from raster_backend import RasterBackend
        backend = RasterBackend()
    sw, sh = source_size
    wide = max(32, width // 32 * 32)  # multiples de 32 : exigés par LTX, acceptés par Wan et MiniMax
    size = (wide, max(32, round(wide * sh / sw / 32) * 32))
    K = camera_for_resize(focal, sw, sh, *size)
    vertices, params = load(ply, device)
    subject = None
    if mask:
        keep = keep_subject(params["means"].cpu().numpy(), mask, focal, source_size)
        subject = vertices[keep]
        params = {k: v[torch.tensor(keep, device=device)] for k, v in params.items()}
    Kt = torch.tensor(K, device=device)
    with torch.no_grad():
        # pivot : sur l'axe, à la profondeur médiane de ce que voit la caméra source
        z = params["means"][:, 2]
        xy = params["means"] @ Kt.T
        xy = xy[:, :2] / xy[:, 2:].clamp_min(1e-6)
        seen = (z > 1e-6) & (xy[:, 0] >= 0) & (xy[:, 0] < size[0]) & (xy[:, 1] >= 0) & (xy[:, 1] < size[1])
        if not bool(seen.any()):
            raise ValueError("aucun splat devant la caméra source : vérifier la focale et le PLY")
        pivot = params["means"].new_tensor([0.0, 0.0, 0.0])
        pivot[2] = z[seen].median()
        out = new_folder(out)
        if subject is not None:
            write(out / "sujet.ply", subject)
        (out / "frames").mkdir()
        (out / "alpha").mkdir()
        (out / "gris").mkdir()  # guide « Gray » de ControlNet Union 2.0
        views = []
        for i, (yaw, up) in enumerate(zip(*path_angles(angle, pitch, images))):
            V = camera(pivot, float(yaw), float(up))
            rgb, alpha = render(backend, params, V, Kt, size)
            save(out / "frames" / f"{i:04d}.png", rgb.cpu().numpy())
            save(out / "alpha" / f"{i:04d}.png", alpha.cpu().numpy())
            Image.open(out / "frames" / f"{i:04d}.png").convert("L").convert("RGB").save(out / "gris" / f"{i:04d}.png")
            views.append(dict(name=f"{i:04d}.png", yaw=float(yaw), pitch=float(up), world_to_camera=V.tolist()))
    data = dict(schema=SCHEMA, size=list(size), source_size=[sw, sh], focal_px=focal, K=K.tolist(),
                pivot=pivot.tolist(), views=views, provenance="rendered",
                sujet=None if subject is None else dict(splats=len(subject), sur=len(vertices)))
    (out / "cameras.json").write_text(json.dumps(data, indent=1), encoding="utf-8")
    if crossview:
        (out / "crossview.json").write_text(json.dumps(crossview_path(views, size[0], float(K[0, 0])), indent=1),
                                            encoding="utf-8")
    return data


def repaired_files(folder, views):
    """images réparées : mêmes noms que les vues, sinon autant de PNG, pris dans l'ordre (SaveImage de ComfyUI)."""
    folder = Path(folder)
    named = [folder / v["name"] for v in views]
    if all(p.is_file() for p in named):
        return named
    found = sorted(folder.glob("*.png"))
    if len(found) != len(views):
        raise ValueError(f"{len(found)} image(s) réparée(s) pour {len(views)} vues")
    return found


def psnr(a, b, mask):
    mse = float(((a - b)[mask] ** 2).mean())
    return -10 * math.log10(max(mse, 1e-12))


def fitted_size(path, wide, high, long_side=None):
    """taille propre de l'image (proportions attendues wide x high), bornée si demandé, jamais agrandie."""
    with Image.open(path) as im:
        w, h = im.size
    if abs(h / w / (high / wide) - 1) > .02:
        raise ValueError(f"{Path(path).name} : proportions {w}x{h}, attendu {wide}x{high}")
    scale = min(1.0, long_side / max(w, h)) if long_side else 1.0
    return max(16, round(w * scale)), max(16, round(h * scale))


def refine(ply, orbit, out, repaired, photo, *, witness=None, photo_share=0.5, steps=600, colors_only=False,
           photo_max=2048, backend=None, device="cuda", seed=0, log=print):
    import torch
    if not 0 < photo_share <= 1 or not 1 <= steps <= 20000:
        raise ValueError("--part-photos dans ]0, 1], --pas entre 1 et 20000")
    orbit = Path(orbit)
    cams = json.loads((orbit / "cameras.json").read_text(encoding="utf-8"))
    if cams.get("schema") != SCHEMA:
        raise ValueError("cameras.json inattendu")
    if cams.get("maillage"):
        raise ValueError("orbite de maillage : caméras hors du repère du splat ; reconstruire depuis colmap_export.py")
    files = repaired_files(repaired, cams["views"])
    if backend is None:
        from raster_backend import RasterBackend
        backend = RasterBackend()
    size = tuple(cams["size"])
    if cams.get("sujet"):  # orbite faite sur le sujet seul : on optimise les mêmes splats
        ply = orbit / "sujet.ply"
        log(f"sujet seul : {ply}")
    vertices, params = load(ply, device)
    initial = {k: v.clone() for k, v in params.items()}
    tensor = lambda a: torch.tensor(np.asarray(a, np.float32), device=device)

    source = cams["source_size"]

    def scaled_K(wh):  # même focale que la photo source, ramenée à la taille de cette image
        return tensor(camera_for_resize(cams["focal_px"], *source, *wh))

    def view(image, V, Kv, wh, dilate, alpha_min):
        with torch.no_grad():
            alpha = render(backend, initial, V, Kv, wh)[1].cpu().numpy()
        mask = alpha >= alpha_min
        if dilate:
            mask = binary_dilation(mask, iterations=max(1, round(wh[0] * dilate)))
        if mask.mean() < .01:
            raise ValueError("couverture insuffisante : caméra ou PLY incorrects")
        return dict(target=tensor(picture(image, wh)), V=V, K=Kv, size=wh, mask=torch.tensor(mask, device=device))

    identity = torch.eye(4, device=device)
    wh = fitted_size(photo, *source, photo_max)
    real = view(photo, identity, scaled_K(wh), wh, 0, .5)
    # images réparées : un peu au-delà de la silhouette, pour que le modèle puisse compléter les bords
    fake = []
    for f, v in zip(files, cams["views"]):  # chaque image générée à sa propre taille (agrandie ou non)
        wh = fitted_size(f, *size)
        fake.append(view(f, tensor(v["world_to_camera"]), scaled_K(wh), wh, .01, .05))
    check = None
    if witness:
        camera_file = json.loads(Path(witness[1]).read_text(encoding="utf-8"))
        check = view(witness[0], tensor(camera_file["world_to_camera"]), tensor(camera_file["K"]),
                     tuple(camera_file.get("size", size)), 0, .5)

    def score(p):
        with torch.no_grad():
            values = {}
            for name, v in (("photo", real), ("temoin", check)):
                if v is not None:
                    values[name] = psnr(render(backend, p, v["V"], v["K"], v["size"])[0].clamp(0, 1), v["target"], v["mask"])
        return values

    before = score(params)
    depth = float(initial["means"][:, 2].abs().median())
    rates = dict(colors=5e-3, opacities=2e-2, scales=2e-3, quats=1e-3, means=2e-4 * depth)
    names = ["colors"] if colors_only else list(rates)
    for k in names:
        params[k].requires_grad_(True)
    optimizer = torch.optim.Adam([dict(params=[params[k]], lr=rates[k]) for k in names])
    pick = np.random.default_rng(seed)
    for step in range(1, steps + 1):
        v = real if pick.random() < photo_share else fake[pick.integers(len(fake))]
        optimizer.zero_grad(set_to_none=True)
        rgb = render(backend, params, v["V"], v["K"], v["size"])[0]
        loss = (rgb - v["target"])[v["mask"]].abs().mean()
        # rappel léger vers le splat d'origine
        loss = loss + sum(.01 * ((params[k] - initial[k]) / (depth if k == "means" else 1)).square().mean() for k in names)
        if not torch.isfinite(loss):
            raise RuntimeError("erreur non finie pendant l'optimisation")
        loss.backward()
        optimizer.step()
        with torch.no_grad():
            params["colors"].clamp_(0, 1)
        if step % 100 == 0 or step == steps:
            log(f"pas {step}/{steps} : erreur {float(loss.detach()):.4f}")
    after = score(params)

    out = new_folder(out)
    result = vertices.copy()
    values = {k: v.detach().cpu().numpy() for k, v in params.items()}
    for k in names:
        if k == "colors":
            sh = sh_from_rgb(values[k])
            for i, n in enumerate(RGB_FIELDS):
                result[n] = sh[:, i]
        elif k == "opacities":
            result["opacity"] = values[k]
        else:
            for i, n in enumerate(FIELDS[k]):
                result[n] = values[k][:, i]
    write(out / "refined.ply", result)
    with torch.no_grad():
        for name, v in (("photo", real), ("temoin", check)):
            if v is not None:
                save(out / f"{name}_avant.png", render(backend, initial, v["V"], v["K"], v["size"])[0].cpu().numpy())
                save(out / f"{name}_apres.png", render(backend, params, v["V"], v["K"], v["size"])[0].cpu().numpy())
    status = "non_verifie" if check is None else "meilleur" if after["temoin"] > before["temoin"] else "pas_meilleur"
    report = dict(schema="sharp2.orbit_refine/1", status=status, psnr_avant=before, psnr_apres=after, pas=steps,
                  part_photos=photo_share, images_generees=len(fake),
                  taille_photo=list(real["size"]), tailles_images=sorted({v["size"] for v in fake}), parametres=names, input=str(ply),
                  output=str(out / "refined.ply"), provenance_orbite="generated", metric_validated=False)
    (out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    log(json.dumps(report))
    return report


def main(argv=None, **injected):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    r = sub.add_parser("rendu")
    r.add_argument("ply")
    r.add_argument("sortie")
    r.add_argument("--focale", type=float, required=True, help="focale en pixels de la photo source")
    r.add_argument("--taille", required=True, help="taille de la photo source, LxH")
    r.add_argument("--angle", type=float, default=30.0)
    r.add_argument("--hauteur", type=float, default=0.0, help="angle vertical")
    r.add_argument("--images", type=int, default=73, help="73 convient à MiniMax H3, LTX et Wan")
    r.add_argument("--largeur", type=int, default=960)
    r.add_argument("--crossview", action="store_true", help="écrit crossview.json pour le nœud CrossViewWarp")
    r.add_argument("--masque", help="masque de la photo source (mask.png de subject_mask.py) : retire le décor")
    o = sub.add_parser("optimiser")
    o.add_argument("ply")
    o.add_argument("orbite")
    o.add_argument("sortie")
    o.add_argument("--reparees", required=True)
    o.add_argument("--photo", required=True)
    o.add_argument("--temoin", nargs=2, metavar=("IMAGE", "CAMERA"))
    o.add_argument("--part-photos", type=float, default=.5)
    o.add_argument("--pas", type=int, default=600)
    o.add_argument("--couleurs-seules", action="store_true")
    o.add_argument("--photo-max", type=int, default=2048, help="grand côté maximal de la photo pendant l'optimisation")
    a = ap.parse_args(argv)
    try:
        if a.command == "rendu":
            w, h = (int(x) for x in a.taille.lower().split("x"))
            render_orbit(a.ply, a.sortie, a.focale, (w, h), angle=a.angle, pitch=a.hauteur, images=a.images,
                         width=a.largeur, mask=a.masque, crossview=a.crossview, **injected)
        else:
            return refine(a.ply, a.orbite, a.sortie, a.reparees, a.photo, witness=a.temoin, photo_share=a.part_photos,
                          steps=a.pas, colors_only=a.couleurs_seules,
                          photo_max=a.photo_max, **injected)
    except ValueError as e:
        raise SystemExit(str(e))


if __name__ == "__main__":
    main()
