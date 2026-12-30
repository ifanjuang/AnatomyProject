"""Plot material sections of the paired_press CPU benchmark at fixed scale."""
import argparse
import json
from pathlib import Path

import matplotlib.pyplot as plt

import numpy as np

from paired_press import REGIONS


def strip(folder, region):
    report = json.loads((folder / f"{region}.json").read_text())
    with np.load(folder / f"{region}.npz") as data:
        frames, grid, depth, t = (data[k] for k in ("frames", "grid", "depth", "tets"))
    mid = grid[len(grid)//2].ravel()
    mask = np.isin(t, mid)
    cut = mask.sum(1) == 3
    faces = np.unique(np.sort(t[cut][mask[cut]].reshape(-1, 3)), axis=0)
    p = report["profile"]
    levels = [0, 1-p["skin"]-p["fat"], 1-p["skin"], 1.01]
    colors = ["#b94b52", "#efb94e", "#8c522d"]
    fig, axes = plt.subplots(1, 6, figsize=(16, 3.9), facecolor="#f6f7fa")
    fig.subplots_adjust(left=.01, right=.99, top=.74, bottom=.22, wspace=.04)
    title = REGIONS[region][0]
    fig.text(.018, .89, title + "   /   Contact symétrique", fontsize=17, weight="bold", color="#163447")
    for j, (label, color) in enumerate(zip(("Muscle", "Graisse", "Peau"), colors)):
        fig.text(.71+j*.095, .89, "● "+label, fontsize=12, color=color if j != 1 else "#ad7102")
    fig.text(.018, .81, f"Coupe matérielle • FEM quasi statique • {len(t)} tétraèdres par côté • "
             f"graisse {p['fat']:.0%} de la profondeur • gravité ↓ après le repos • échelle fixe", fontsize=11)
    span = 1000*np.max(np.abs(frames[:, mid, 1:]))*1.07
    for ax, x, r in zip(axes, frames, report["results"]):
        ax.set_aspect("equal")
        ax.set_xlim(-span, span)
        ax.set_ylim(-span, span)
        ax.axis("off")
        for sign in (-1, 1):
            u, v = sign*x[:, 2]*1000, x[:, 1]*1000
            ax.tricontourf(u, v, faces, depth, levels=levels, colors=colors)
            ax.triplot(u, v, faces, lw=.3, color="#ffffff", alpha=.32)
        ax.axvline(0, color="#163447", lw=.9, ls=":")
        ax.set_title(r["stage"], fontsize=12, weight="bold", color="#163447")
        ax.text(.5, -.08, f"{abs(r['force_n']):.2f} N   ·   λ max {r['max_stretch']:.3f}",
                transform=ax.transAxes, ha="center", fontsize=10)
    fig.text(.018, .045, "Volumes synthétiques • Traction des attaches +6 % • Approche de 2 puis 6 mm par côté au-delà du premier toucher théorique • λ = étirement principal", fontsize=10)
    fig.savefig(folder / f"{region}.png", dpi=110)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    folder = parser.parse_args().folder
    for key in REGIONS:
        strip(folder, key)
