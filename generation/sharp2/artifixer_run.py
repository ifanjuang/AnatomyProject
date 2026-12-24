"""Lance ArtiFixer (Docker, GPU NVIDIA) sur une scène COLMAP : préparation puis correction des vues.

    artifixer_run.py SCENE_COLMAP --depot ArtiFixer --donnees DOSSIER [--ancres-toutes-les 6] [--simuler]

Commandes du « quick start » officiel (https://github.com/nv-tlabs/ArtiFixer), modèle 1.3B. La scène est copiée
dans DOSSIER/scenes. ArtiFixer traite les **ancres** comme de vraies observations : sur une scène issue d'une
orbite, hormis photo.png elles sont générées, et il reprendra leurs inventions.
"""
from __future__ import annotations

import argparse
import shlex
import shutil
import subprocess
import time
from pathlib import Path

IMAGE = "ghcr.io/nv-tlabs/artifixer:cuda12-ffmpeg-free-20261021-5b1bb939"
MODELS = {"1.3b": ("artifixer-1.3b.pt", "Wan-AI/Wan2.1-T2V-1.3B-Diffusers"),
          "14b": ("artifixer-14b.pt", "Wan-AI/Wan2.1-T2V-14B-Diffusers")}


def anchors(names, every):
    """la photo réelle et une image sur `every` ; les autres sont les vues à corriger."""
    others = sorted(n for n in names if n != "photo.png")
    real = [n for n in names if n == "photo.png"]
    return real + others[::every]


def command(repo, data, name, *, model="1.3b", subset=False, image=IMAGE):
    checkpoint, base = MODELS[model]
    scene, root = f"/data/scenes/{name}", f"/data/artifixer-prep/{name}"
    prepare = ["python", "-m", "data_processing.prepare_colmap_artifixer_inputs", "--colmap_dir", scene,
               "--output_root", root, "--captioning_model_id", "Qwen/Qwen3-VL-4B-Instruct"]
    if subset:
        prepare += ["--selected_image_names_file", f"{scene}/ancres.txt"]
    infer = ["python", "-m", "model_eval.run_inference", "--evalset", "reconstructed_colmap", "--checkpoint",
             f"/data/artifixer-checkpoints/{checkpoint}", "--model_id", base, "--save_dir", "/data/artifixer-corrected",
             "--render_name", name, "--split_path", f"{root}/split.json", "--render_trajectory", "all_frames"]
    script = " && ".join([
        "apt-get update && apt-get install -y ffmpeg",
        f"(test -f /data/artifixer-checkpoints/{checkpoint} || hf download nvidia/ArtiFixer {checkpoint} "
        "--local-dir /data/artifixer-checkpoints)",
        shlex.join(prepare), shlex.join(infer)])
    return ["docker", "run", "--gpus", "all", "--ipc=host", "--rm", "-v", f"{Path(repo).resolve()}:/workspace/artifixer",
            "-v", f"{Path(data).resolve()}:/data", "-e", "HF_HOME=/data/.cache/huggingface", "-w",
            "/workspace/artifixer", image, "bash", "-lc", script]


def stage(scene, data, name, every):
    scene = Path(scene)
    if not (scene / "sparse" / "0" / "images.bin").is_file() and not (scene / "colmap" / "sparse" / "0").is_dir():
        raise ValueError("scène COLMAP attendue : images/ et sparse/0/ (ou colmap/sparse/0/)")
    target = Path(data) / "scenes" / name
    shutil.copytree(scene, target)
    if every:
        names = sorted(p.name for p in (target / "images").iterdir() if p.is_file())
        kept = anchors(names, every)
        if len(kept) >= len(names):
            raise ValueError("aucune vue à corriger : augmenter --ancres-toutes-les")
        (target / "ancres.txt").write_text("\n".join(kept) + "\n", encoding="utf-8")
    return target


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("scene")
    ap.add_argument("--depot", required=True, help="clone d'ArtiFixer (avec ses sous-modules)")
    ap.add_argument("--donnees", required=True, help="dossier des modèles et résultats (monté sur /data)")
    ap.add_argument("--modele", choices=sorted(MODELS), default="1.3b")
    ap.add_argument("--ancres-toutes-les", type=int, default=6, help="0 : toutes les images sont des ancres")
    ap.add_argument("--image", default=IMAGE)
    ap.add_argument("--simuler", action="store_true", help="copie la scène et affiche la commande, sans Docker")
    a = ap.parse_args(argv)
    try:
        if not (Path(a.depot) / "data_processing" / "prepare_colmap_artifixer_inputs.py").is_file():
            raise ValueError("--depot : clone d'ArtiFixer introuvable (git clone --recurse-submodules)")
        if not a.simuler and not shutil.which("docker"):
            raise ValueError("Docker introuvable")
        name = f"{Path(a.scene).resolve().parent.name}-{time.strftime('%Y%m%d-%H%M%S')}".replace(" ", "_")
        stage(a.scene, a.donnees, name, a.ancres_toutes_les)
        cmd = command(a.depot, a.donnees, name, model=a.modele, subset=bool(a.ancres_toutes_les), image=a.image)
        print(subprocess.list2cmdline(cmd), flush=True)
        if not a.simuler and subprocess.call(cmd):
            raise ValueError("ArtiFixer a échoué : voir le journal ci-dessus")
        print(f"ARTIFIXER_DONE={Path(a.donnees) / 'artifixer-corrected'}", flush=True)
    except (ValueError, OSError) as e:
        raise SystemExit(str(e))


if __name__ == "__main__":
    main()
