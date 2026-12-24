"""Orbite réparée de bout en bout : rendu du guide, workflow ComfyUI, images récupérées, scène COLMAP.

    orbit_run.py SORTIE --photo IMAGE --comfy-dir C:/ComfyUI  (--ply S --focale PX | --maillage M [--camera J|--faces N])
                 [--angle 30|360] [--crossview] [--refmod NOM] [--latent] [--kandinsky] [--turbo] [--optimiser] [--simuler]

Les options éteintes sont retirées du graphe envoyé : leurs modèles et extensions ne sont pas nécessaires.
"""
from __future__ import annotations

import argparse
import copy
import json
import shutil
import time
from pathlib import Path

from PIL import Image

WORKFLOW = Path(__file__).with_name("comfy") / "orbit_h3_union2.json"
OPTIONS = dict(crossview="1", refmod="2", latent="7", kandinsky="8", turbo="100")
FRAMES_NODE, VIDEO_NODE = "66", "68"
TURN_PROMPT = ("The same person standing still in soft even studio light. The camera makes one full 360 degree orbit "
               "around the subject, showing the side and the back. Consistent hair, skin, clothing and proportions.")


def prune(graph):
    """applique les interrupteurs puis retire tout nœud qui ne mène plus aux images ni à la vidéo."""
    g = copy.deepcopy(graph)

    def resolve(ref):
        while isinstance(ref, list) and g[ref[0]]["class_type"] == "ComfySwitchNode":
            switch = g[ref[0]]["inputs"]
            on = g[switch["switch"][0]]["inputs"]["value"]
            ref = switch["on_true" if on else "on_false"]
        return ref

    for node in g.values():
        if node["class_type"] != "ComfySwitchNode":
            node["inputs"] = {k: resolve(v) for k, v in node["inputs"].items()}
    keep, todo = set(), [FRAMES_NODE, VIDEO_NODE]
    while todo:
        key = todo.pop()
        if key in keep:
            continue
        keep.add(key)
        todo += [v[0] for v in g[key]["inputs"].values() if isinstance(v, list)]
    return {k: v for k, v in g.items() if k in keep}


def end_frame(views, angle=None):
    """image où poser la seconde photo : la dernière, ou la première dont l'azimut est le plus proche de `angle`."""
    if angle is None or (angle >= 360 and max(v["yaw"] for v in views) > 180):
        return len(views) - 1  # fin du tour
    gap = [abs((v["yaw"] - angle + 180) % 360 - 180) for v in views]
    best = min(gap)
    if best > 7.5:
        raise ValueError(f"--angle-finale {angle:g}° : hors de l'orbite demandée")
    return max(1, gap.index(best))  # l'image 0 est celle de la première photo


def add_end_photo(g, name, frame):
    """seconde photo en guide à l'image `frame`, dans la voie ControlNet (et sa passe d'agrandissement)."""
    for load, scale, guide, previous, switch, width, height in (
            ("110", "111", "112", "24", "41", ["4", 0], ["5", 0]),
            ("110", "113", "114", "74", "77", ["70", 1], ["71", 1])):
        latent = g[previous]["inputs"]["latent"]
        g[load] = dict(class_type="LoadImage", inputs=dict(image=name), _meta=dict(title="PHOTO finale"))
        g[scale] = dict(class_type="ImageScale", inputs=dict(image=[load, 0], upscale_method="lanczos", width=width,
                                                            height=height, crop="center"),
                        _meta=dict(title="Photo finale au format"))
        g[guide] = dict(class_type="MiniMaxH3AddGuide",
                        inputs=dict(positive=[previous, 0], vae=["12", 0], latent=latent, image=[scale, 0],
                                    frame_idx=frame), _meta=dict(title="Photo finale en guide"))
        g[switch]["inputs"]["on_false"] = [guide, 0]


def build_graph(cams, guide, photo_name, *, options, refmod=None, prompt=None, seed=1, strength=1.0, end=1.0,
                prefix="orbite_reparee", end_photo=None, end_angle=None):
    g = json.loads(WORKFLOW.read_text(encoding="utf-8"))
    frames = len(cams["views"])
    if (frames - 5) % 17:
        raise ValueError(f"{frames} images : H3 attend 17n+5 (22, 39, 56, 73, 90…)")
    turn = any(v["yaw"] > 90 for v in cams["views"])
    if turn and options.get("crossview"):
        raise ValueError("CrossView est entraîné jusqu'à ±90° : pas pour une 360°")
    for name, node in OPTIONS.items():
        g[node]["inputs"]["value"] = bool(options.get(name))
    g["4"]["inputs"]["value"], g["5"]["inputs"]["value"] = cams["size"]
    g["6"]["inputs"]["value"] = frames
    if prompt or turn:
        g["3"]["inputs"]["value"] = prompt or TURN_PROMPT
    g["13"]["inputs"]["image"] = photo_name
    g["20"]["inputs"]["directory"] = str(guide)
    g["22"]["inputs"].update(strength=strength, end_percent=end)
    g["60"]["inputs"]["noise_seed"] = seed
    if options.get("crossview"):
        from orbit_refine import crossview_path
        path = crossview_path(cams["views"], cams["size"][0], cams["K"][0][0])
        g["34"]["inputs"]["keyframes"] = json.dumps(path["keyframes"], separators=(",", ":"))
        g["34"]["inputs"]["hfov"] = round(path["hfov"], 2)
    if options.get("refmod"):
        if not refmod:
            raise ValueError("RefMod : donner le nom du fichier (--refmod)")
        g["50"]["inputs"]["mod_1"] = refmod
    if end_photo:
        if options.get("crossview"):
            raise ValueError("photo finale : non gérée avec CrossView")
        add_end_photo(g, end_photo, end_frame(cams["views"], end_angle))
    g[FRAMES_NODE]["inputs"]["filename_prefix"] = f"{prefix}/frame"
    g[VIDEO_NODE]["inputs"]["filename_prefix"] = f"{prefix}/apercu"
    return prune(g)


def local_names(graph, transport, url):
    """sous Windows, ComfyUI liste « dossier\\fichier » : reprendre son écriture pour les chemins du graphe."""
    cache = {}
    for node in graph.values():
        for key, value in node["inputs"].items():
            if not isinstance(value, str) or "/" not in value or key in ("directory", "filename_prefix"):
                continue
            kind = node["class_type"]
            if kind not in cache:
                cache[kind] = transport.request_json("GET", f"{url}/object_info/{kind}").get(kind, {}).get("input", {})
            spec = {**cache[kind].get("required", {}), **cache[kind].get("optional", {})}.get(key)
            if not spec:
                continue
            choices = spec[0] if isinstance(spec[0], list) else spec[1].get("options", []) if len(spec) > 1 else []
            match = next((c for c in choices if str(c).replace("\\", "/") == value), None)
            if match is not None:
                node["inputs"][key] = match
    return graph


def run(a, provider=None, log=print):
    out = Path(a.sortie)
    if out.exists() and any(out.iterdir()):
        raise ValueError(f"dossier non vide : {out}")
    if bool(a.ply) == bool(a.maillage):
        raise ValueError("donner soit un splat (--ply), soit un maillage (--maillage)")
    if a.optimiser and not a.ply:
        raise ValueError("--optimiser demande un splat : les caméras d'un maillage ne sont pas les siennes")
    if not a.simuler and not (Path(a.comfy_dir or "") / "input").is_dir():
        raise ValueError("--comfy-dir : dossier de ComfyUI contenant input/")
    orbit = out / "orbite"
    out.mkdir(parents=True, exist_ok=True)
    log("Rendu du guide…")
    if a.maillage:
        from orbit_mesh import render_mesh_orbit
        cams = render_mesh_orbit(a.maillage, orbit, a.photo, camera=a.camera, faces=a.faces, angle=a.angle,
                                 images=a.images, width=a.largeur, log=log)
    else:
        if a.angle == 360:
            raise ValueError("360° : un splat tiré d'une photo n'a pas de dos ; utiliser un maillage (--maillage)")
        if not a.focale:
            raise ValueError("--focale : focale en pixels de la photo source")
        from orbit_refine import render_orbit
        with Image.open(a.photo) as im:
            size = im.size
        cams = render_orbit(a.ply, orbit, a.focale, size, angle=a.angle, images=a.images, width=a.largeur,
                            mask=a.masque)
    stamp = f"sharp2_orbite_{time.strftime('%Y%m%d-%H%M%S')}"
    target = Path(a.comfy_dir) / "input" / stamp if a.comfy_dir else out / "comfy_input"
    shutil.copytree(orbit / "gris", target / "gris")
    Image.open(a.photo).convert("RGB").save(target / "photo.png")
    if a.photo_finale:
        Image.open(a.photo_finale).convert("RGB").save(target / "photo_finale.png")
    options = dict(crossview=a.crossview, refmod=bool(a.refmod), latent=a.latent, kandinsky=a.kandinsky, turbo=a.turbo)
    graph = build_graph(cams, (target / "gris").resolve().as_posix(), f"{stamp}/photo.png", options=options,
                        refmod=a.refmod, prompt=a.prompt, seed=a.graine, strength=a.force, end=a.fin, prefix=stamp,
                        end_photo=f"{stamp}/photo_finale.png" if a.photo_finale else None, end_angle=a.angle_finale)
    if a.simuler:
        (out / "workflow.json").write_text(json.dumps(graph, indent=1), encoding="utf-8")
        log(f"Simulation : guide et workflow écrits dans {out}")
        return out
    if provider is None:
        from comfy_provider import ComfyProvider
        provider = ComfyProvider(a.comfy, timeout=a.delai)
    provider.health()
    graph = local_names(graph, provider.transport, provider.base_url)
    (out / "workflow.json").write_text(json.dumps(graph, indent=1), encoding="utf-8")
    log("Génération dans ComfyUI (long)…")
    try:
        result = provider.generate(workflow=graph, bindings={}, values={}, output_dir=out / "comfy")
    finally:
        try:
            provider.transport.request_json("POST", provider.base_url + "/free",
                                            {"unload_models": True, "free_memory": True})
        except Exception as e:  # la libération de mémoire ne doit pas masquer le résultat
            log(f"Mémoire non libérée : {e}")
    produced = sorted((x for x in result.artifacts if x.node_id == FRAMES_NODE), key=lambda x: x.filename)
    if len(produced) != len(cams["views"]):
        raise ValueError(f"{len(produced)} image(s) reçue(s) pour {len(cams['views'])} vues")
    frames = out / "images"
    frames.mkdir()
    for art, view in zip(produced, cams["views"]):
        shutil.copy(art.local_path, frames / view["name"])
    video = next((x.local_path for x in result.artifacts if x.node_id == VIDEO_NODE), None)
    log("Scène COLMAP…")
    from colmap_export import export
    export(orbit, frames, out / "colmap", a.photo, ply=(orbit / "sujet.ply" if cams.get("sujet") else a.ply))
    if a.optimiser:
        log("Réoptimisation du splat…")
        from orbit_refine import refine
        refine(a.ply, orbit, out / "splat", frames, a.photo, log=log)
    if video:
        log(f"ORBIT_VIDEO={video}")
    log(f"ORBIT_DONE={out}")
    return out


def parser():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("sortie")
    ap.add_argument("--photo", required=True)
    ap.add_argument("--photo-finale", help="seconde photo, au même cadrage que le guide à son angle")
    ap.add_argument("--angle-finale", type=float, help="azimut de la seconde photo (180 = dos ; défaut : fin)")
    ap.add_argument("--comfy", default="http://127.0.0.1:8188")
    ap.add_argument("--comfy-dir", help="dossier de ComfyUI (le guide est copié dans input/)")
    ap.add_argument("--ply")
    ap.add_argument("--focale", type=float)
    ap.add_argument("--masque", help="mask.png de subject_mask.py (splat seulement)")
    ap.add_argument("--maillage", help="corps SAM 3D (.npz) ou export atelier (.glb)")
    ap.add_argument("--camera")
    ap.add_argument("--faces")
    ap.add_argument("--angle", type=float, default=30)
    ap.add_argument("--images", type=int, help="17n+5 ; 39 jusqu'à ±45°, 73 au-delà")
    ap.add_argument("--largeur", type=int, default=576)
    ap.add_argument("--crossview", action="store_true")
    ap.add_argument("--refmod", help="nom du fichier RefMod dans ComfyUI")
    ap.add_argument("--latent", action="store_true", help="agrandissement latent H3")
    ap.add_argument("--kandinsky", action="store_true")
    ap.add_argument("--turbo", action="store_true", help="LoRA turbo ref2v : 4 étapes au lieu de 20")
    ap.add_argument("--prompt")
    ap.add_argument("--graine", type=int, default=1)
    ap.add_argument("--force", type=float, default=1.0, help="force du ControlNet")
    ap.add_argument("--fin", type=float, default=1.0, help="part des étapes guidées (1 = toutes)")
    ap.add_argument("--delai", type=float, default=4 * 3600, help="attente maximale en secondes")
    ap.add_argument("--optimiser", action="store_true", help="réoptimiser ensuite le splat (±45° au plus)")
    ap.add_argument("--simuler", action="store_true", help="guide et workflow seulement, sans ComfyUI")
    return ap


def main(argv=None, provider=None):
    a = parser().parse_args(argv)
    a.images = a.images or (73 if a.angle > 45 else 39)
    try:
        run(a, provider)
    except (ValueError, RuntimeError, OSError) as e:
        raise SystemExit(str(e))


if __name__ == "__main__":
    main()
