"""Splat 3D (3DGS) d'un sujet fixe à partir d'une vidéo ou de photos prises tout autour, avec Nerfstudio.

usage : gs_multivues.py <vidéo | dossier de photos> <dossier de sortie> [--360] [--images 300]
        [--iterations 30000] [--simuler]

1. ns-process-data : extrait les images, calcule les points de vue avec COLMAP ;
2. ns-train splatfacto : entraîne les splats (GPU) ;
3. ns-export gaussian-splat : écrit <sortie>/splat/splat.ply.

--360 : la vidéo ou les photos sont équirectangulaires (caméra 360) ; elles sont découpées en vues planes.
Nerfstudio et COLMAP s'installent dans leur propre environnement ; NERFSTUDIO_BIN désigne le dossier de ses
commandes s'il n'est pas dans le PATH. Le repère et l'échelle du splat sont arbitraires : rien n'est métrique.
La sortie contient des images du sujet : la garder hors du dépôt.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path

VIDEOS = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"}
PHOTOS = {".jpg", ".jpeg", ".png"}
MINIMUM = 20  # vues placées en dessous desquelles l'entraînement n'a pas de sens


def plan(source, out, *, equirect=False, images=300):
    """type d'entrée et commande de préparation."""
    source, out = Path(source), Path(out)
    if source.is_file() and source.suffix.lower() in VIDEOS:
        command = ["ns-process-data", "video", "--data", str(source), "--output-dir", str(out / "donnees"),
                   "--num-frames-target", str(images)]
        kind = "video"
    elif source.is_dir():
        found = [p for p in source.iterdir() if p.suffix.lower() in PHOTOS]
        if len(found) < (2 if equirect else MINIMUM):
            raise ValueError(f"{len(found)} photo(s) : en prendre au moins {MINIMUM}, avec un fort recouvrement")
        command = ["ns-process-data", "images", "--data", str(source), "--output-dir", str(out / "donnees"),
                   "--matching-method", "exhaustive"]
        kind = "photos"
    else:
        raise ValueError(f"ni vidéo ni dossier de photos : {source}")
    if equirect:
        command += ["--camera-type", "equirectangular", "--images-per-equirect", "14"]
    return kind, command


def placed_views(data):
    """nombre d'images dont COLMAP a trouvé le point de vue."""
    path = Path(data) / "transforms.json"
    return len(json.loads(path.read_text(encoding="utf-8")).get("frames", [])) if path.is_file() else 0


def run(command):
    tool = shutil.which(command[0], path=os.environ.get("NERFSTUDIO_BIN"))
    if not tool:
        raise SystemExit(f"{command[0]} introuvable : installer Nerfstudio ou renseigner NERFSTUDIO_BIN")
    if subprocess.run([tool, *command[1:]], env={**os.environ, "PYTHONIOENCODING": "utf-8"}).returncode:
        raise SystemExit(f"{command[0]} a échoué : voir les messages ci-dessus")


def main(argv=None, runner=run):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source")
    ap.add_argument("sortie")
    ap.add_argument("--360", dest="equirect", action="store_true", help="entrée équirectangulaire")
    ap.add_argument("--images", type=int, default=300, help="images extraites d'une vidéo")
    ap.add_argument("--iterations", type=int, default=30000)
    ap.add_argument("--simuler", action="store_true", help="affiche les commandes sans rien lancer")
    a = ap.parse_args(argv)
    out = Path(a.sortie)
    try:
        kind, prepare = plan(a.source, out, equirect=a.equirect, images=a.images)
    except ValueError as e:
        raise SystemExit(str(e))
    train = ["ns-train", "splatfacto", "--data", str(out / "donnees"), "--output-dir", str(out / "entrainement"),
             "--max-num-iterations", str(a.iterations), "--viewer.quit-on-train-completion", "True"]
    export = ["ns-export", "gaussian-splat", "--load-config", "<config.yml>", "--output-dir", str(out / "splat")]
    if a.simuler:
        for command in (prepare, train, export):
            print(subprocess.list2cmdline(command))
        return None
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"{out} n'est pas vide : choisir un nouveau dossier")
    out.mkdir(parents=True, exist_ok=True)
    runner(prepare)
    views = placed_views(out / "donnees")
    if views < MINIMUM:
        raise SystemExit(f"COLMAP n'a placé que {views} image(s) : reprendre la prise de vue "
                         "(plus de recouvrement, lumière constante, sujet immobile, fond texturé)")
    runner(train)
    configs = sorted((out / "entrainement").glob("**/config.yml"), key=lambda p: p.stat().st_mtime)
    if not configs:
        raise SystemExit("entraînement sans config.yml : voir les messages ci-dessus")
    export[export.index("<config.yml>")] = str(configs[-1])
    runner(export)
    ply = out / "splat" / "splat.ply"
    if not ply.is_file():
        raise SystemExit("export sans splat.ply : voir les messages ci-dessus")
    report = dict(schema="anatomy.splats_multivues/1", entree=kind, equirectangulaire=a.equirect,
                  vues_placees=views, iterations=a.iterations, ply=str(ply), metric_validated=False)
    (out / "rapport.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report))
    print(f"SHARP2_RESULT={ply.resolve()}")  # ligne lue par le menu de génération
    return report


if __name__ == "__main__":
    main()
