"""Fenêtres des trois boutons « Orbit ± », « Generative orbit 360° » et « ArtiFixer » du menu Sharp2.

Chaque fenêtre ne fait que construire la ligne de commande de orbit_run.py ou artifixer_run.py ; le menu la lance
avec son journal et son bouton Cancel. Les derniers chemins saisis sont gardés à côté des réglages du menu.
"""
from __future__ import annotations

import json
import sys
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

ROOT = Path(__file__).resolve().parent
ANGLES = tuple(str(a) for a in range(15, 91, 15)) + ("360",)  # pas de 15°, puis le tour complet
END_ANGLES = ("end",) + tuple(str(a) for a in range(15, 361, 15))
TITLES = dict(orbit="Orbit ±15–90° / 360°", orbit360="Generative orbit 360°", artifixer="ArtiFixer")
# valeurs de départ des paramètres ; un champ laissé à cette valeur n'ajoute rien à la ligne de commande
DEFAULTS = dict(width="576", images="", seed="1", strength="1", guide_end="1", model="1.3b", every="6")
OPTIONS = dict(width="--largeur", images="--images", seed="--graine", strength="--force", guide_end="--fin")
CHOICES = dict(model=("1.3b", "14b"))
# un preset ne change que les réglages qu'il nomme, jamais les chemins
_QUALITY = dict(width="576", images="", turbo=False, latent=False, kandinsky=False)
_ORBIT = {"Default": _QUALITY, "Preview (turbo)": dict(_QUALITY, turbo=True),
          "High definition (latent + Kandinsky)": dict(_QUALITY, latent=True, kandinsky=True)}
PRESETS = dict(orbit=_ORBIT, orbit360=_ORBIT,
               artifixer={"Default (1.3B)": dict(model="1.3b", every="6"), "14B": dict(model="14b", every="6"),
                          "Every view as anchor": dict(model="1.3b", every="0")})
PARAMETERS = [("width", "Width (px)", "text"), ("images", "Frames 17n+5 (empty = auto)", "text"),
              ("seed", "Seed", "text"), ("strength", "ControlNet strength", "text"),
              ("guide_end", "Guided share of the steps (1 = all)", "text")]
# clé, libellé, genre : fichier, dossier, texte, liste ou case
FIELDS = dict(
    orbit=[("angle", "Angle (± degrees, or 360; splat: 45 max)", "angle"), ("photo", "Source photo", "file"),
           ("end_photo", "Final photo (optional)", "file"), ("end_angle", "Final photo azimuth", "end"), ("comfy_dir", "ComfyUI folder", "dir"), ("out", "Output root", "dir"),
             ("ply", "Splat PLY (or mesh below)", "file"), ("focal", "Photo focal (px)", "text"),
             ("mask", "Subject mask (optional)", "file"), ("mesh", "Mesh .npz / .glb", "file"),
             ("camera", "Camera .json (.glb)", "file"), ("faces", "Faces .npz (.npz mesh)", "file"),
             ("refmod", "RefMod name (optional)", "text"), ("crossview", "CrossView Warp", "check"),
             ("turbo", "Turbo (4 steps)", "check"), ("latent", "H3 latent upscale", "check"), ("kandinsky", "Kandinsky 2x", "check"),
             ("refine", "Refine the splat afterwards", "check")] + PARAMETERS,
    orbit360=[("photo", "Source photo", "file"), ("end_photo", "Final photo (optional)", "file"),
              ("end_angle", "Final photo azimuth (180 = back)", "end"), ("comfy_dir", "ComfyUI folder", "dir"), ("out", "Output root", "dir"),
              ("mesh", "Mesh .npz / .glb", "file"), ("camera", "Camera .json (.glb)", "file"),
              ("faces", "Faces .npz (.npz mesh)", "file"), ("prompt", "Prompt (hair, clothes…)", "text"),
              ("refmod", "RefMod name (optional)", "text"), ("turbo", "Turbo (4 steps)", "check"), ("latent", "H3 latent upscale", "check"),
              ("kandinsky", "Kandinsky 2x", "check")] + PARAMETERS,
    artifixer=[("scene", "COLMAP scene", "dir"), ("repo", "ArtiFixer clone", "dir"),
               ("data", "ArtiFixer data folder", "dir"), ("every", "Anchor every N views (0 = all)", "text"),
               ("model", "Model", "choice")])


def arguments(kind, v):
    """ligne de commande (sans l'interpréteur) ; ValueError avec le champ manquant."""
    def need(*keys):
        for key in keys:
            if not v.get(key):
                raise ValueError("Missing: " + dict((k, label) for k, label, _ in FIELDS[kind])[key])

    if kind == "artifixer":
        need("scene", "repo", "data")
        args = [str(ROOT / "artifixer_run.py"), v["scene"], "--depot", v["repo"], "--donnees", v["data"],
                "--ancres-toutes-les", v.get("every") or "6"]
        return args + (["--modele", v["model"]] if v.get("model", "1.3b") != "1.3b" else [])
    need("photo", "comfy_dir", "out")
    out = Path(v["out"]) / f"{Path(v['photo']).stem}-{kind}-{time.strftime('%Y%m%d-%H%M%S')}"
    args = [str(ROOT / "orbit_run.py"), str(out), "--photo", v["photo"], "--comfy-dir", v["comfy_dir"],
            "--angle", "360" if kind == "orbit360" else v.get("angle") or "30"]
    if args[-1] == "360" or not v.get("ply"):
        need("mesh")
        args += ["--maillage", v["mesh"]]
        for key in ("camera", "faces"):
            if v.get(key):
                args += [f"--{key}", v[key]]
    else:
        need("focal")
        if float(v.get("angle") or 30) > 45:
            raise ValueError("A splat from one photo is limited to 45°: use a mesh for wider angles")
        args += ["--ply", v["ply"], "--focale", v["focal"]]
        if v.get("mask"):
            args += ["--masque", v["mask"]]
        if v.get("refine"):
            args.append("--optimiser")
    if v.get("end_photo"):
        args += ["--photo-finale", v["end_photo"]]
        if v.get("end_angle") and v["end_angle"] != "end":
            args += ["--angle-finale", v["end_angle"]]
    for key in ("refmod", "prompt"):
        if v.get(key):
            args += [f"--{key}", v[key]]
    for key, option in OPTIONS.items():
        if v.get(key) and v[key] != DEFAULTS[key]:
            args += [option, v[key]]
    args += [f"--{key}" for key in ("crossview", "turbo", "latent", "kandinsky") if v.get(key)]
    return args


def open_dialog(menu, kind, settings_path):
    try:
        saved = json.loads(settings_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    window = tk.Toplevel(menu.window)
    window.title(TITLES[kind])
    window.columnconfigure(1, weight=1)
    values = {}
    preset = tk.StringVar()
    ttk.Label(window, text="Preset").grid(row=0, column=0, sticky="w", padx=8, pady=4)
    presets = ttk.Combobox(window, textvariable=preset, values=list(PRESETS[kind]), state="readonly", width=38)
    presets.grid(row=0, column=1, sticky="w", pady=4)

    def apply_preset(_event=None):
        for key, value in PRESETS[kind].get(preset.get(), {}).items():
            if key in values:
                values[key].set(value)

    presets.bind("<<ComboboxSelected>>", apply_preset)
    for row, (key, label, what) in enumerate(FIELDS[kind], start=1):
        if what == "check":
            values[key] = tk.BooleanVar(value=False)
            ttk.Checkbutton(window, text=label, variable=values[key]).grid(row=row, column=1, sticky="w")
            continue
        values[key] = tk.StringVar(value=saved.get(key, DEFAULTS.get(key, "")))
        ttk.Label(window, text=label).grid(row=row, column=0, sticky="w", padx=8, pady=2)
        if what == "choice":
            ttk.Combobox(window, textvariable=values[key], values=CHOICES[key], state="readonly", width=8).grid(
                row=row, column=1, sticky="w", pady=2)
            continue
        if what in ("angle", "end"):
            values[key].set(values[key].get() or ("30" if what == "angle" else "end"))
            ttk.Combobox(window, textvariable=values[key], values=ANGLES if what == "angle" else END_ANGLES,
                         state="readonly", width=6).grid(
                row=row, column=1, sticky="w", pady=2)
            continue
        ttk.Entry(window, textvariable=values[key], width=58).grid(row=row, column=1, sticky="ew", pady=2)
        if what in ("file", "dir"):
            ask = filedialog.askdirectory if what == "dir" else filedialog.askopenfilename

            def browse(var=values[key], ask=ask):
                chosen = ask(parent=window)
                if chosen:
                    var.set(chosen)

            ttk.Button(window, text="Browse…", command=browse).grid(row=row, column=2, padx=6)
    if kind == "artifixer" and menu.last_orbit:
        values["scene"].set(str(Path(menu.last_orbit) / "colmap"))
    message = tk.StringVar()
    ttk.Label(window, textvariable=message, wraplength=520).grid(row=len(FIELDS[kind]) + 1, column=0, columnspan=3, padx=8)

    def start():
        v = {k: (var.get() if isinstance(var, tk.BooleanVar) else var.get().strip()) for k, var in values.items()}
        try:
            args = arguments(kind, v)
        except ValueError as e:
            message.set(str(e))
            return
        try:
            settings_path.parent.mkdir(parents=True, exist_ok=True)
            settings_path.write_text(json.dumps({**saved, **{k: x for k, x in v.items() if isinstance(x, str)}}),
                                     encoding="utf-8")
        except OSError:
            pass
        if menu.launch([sys.executable, "-u", *args]):
            window.destroy()
        else:
            message.set(menu.status.get())

    ttk.Button(window, text="Run", command=start).grid(row=len(FIELDS[kind]) + 2, column=1, sticky="w", pady=8)
    window.values, window.start, window.preset, window.apply_preset = values, start, preset, apply_preset
    return window
