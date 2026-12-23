"""Reporte des morphs Daz (Genesis) sur un autre maillage, sans changer sa topologie ni ses UV.

usage : daz_morph.py <base.obj> <cible.obj> <sortie.obj> --morph <morph.dsf | morphe.obj>[=dosage] [--morph ...]
        [--paires paires.txt] [--distance 0.02] [--unites 1.0]

base.obj : la figure Daz d'origine, résolution de base, sans morph. Un morph est un fichier .dsf de cette figure,
ou un OBJ de la même base exporté morphé. paires.txt : une ligne « sommet_base sommet_cible » (indices à partir
de 0), au moins quatre, pour poser la base sur la cible ; sans lui les deux maillages sont supposés superposés.

1. similitude puis déformation douce de la base vers la cible sur les paires ;
2. pour chaque sommet de la cible, point le plus proche sur la base, côté de même orientation ;
3. déplacement interpolé, qui s'éteint au-delà de --distance (fraction de la diagonale de la cible).

Les formules et dépendances d'un .dsf (articulations, autres morphs) ne sont pas évaluées. Les fichiers Daz
restent sur le poste : ne rien en ajouter au dépôt.
"""
from __future__ import annotations

import argparse
import gzip
import json
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from neck_join import similarity, unit, vertex_normals


def read_mesh(path):
    """sommets (n, 3) et triangles (m, 3) d'un OBJ ; les polygones sont découpés en éventail."""
    v, f = [], []
    for line in Path(path).read_text(encoding="utf-8-sig", errors="replace").splitlines():
        t = line.split()
        if not t:
            continue
        if t[0] == "v":
            v.append([float(x) for x in t[1:4]])
        elif t[0] == "f":
            i = [int(x.split("/")[0]) for x in t[1:]]
            i = [k - 1 if k > 0 else len(v) + k for k in i]
            f += [[i[0], i[k], i[k + 1]] for k in range(1, len(i) - 1)]
    V, F = np.array(v, float), np.array(f, int)
    if V.ndim != 2 or F.ndim != 2 or F.min() < 0 or F.max() >= len(V) or not np.isfinite(V).all():
        raise ValueError(f"OBJ illisible : {path}")
    return V, F


def read_morph(path, base, units=1.0):
    """déplacements (n, 3) du morph, dans les unités de la base."""
    path = Path(path)
    if path.suffix.lower() == ".obj":
        V, _ = read_mesh(path)
        if V.shape != base.shape:
            raise ValueError(f"{path.name} : {len(V)} sommets, la base en a {len(base)}")
        return V - base
    raw = path.read_bytes()
    data = json.loads((gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw).decode("utf-8-sig"))
    morphs = [m["morph"] for m in data.get("modifier_library", []) if m.get("morph", {}).get("deltas", {}).get("values")]
    if not morphs:
        raise ValueError(f"{path.name} : aucun déplacement de sommet (morph fait de formules seulement ?)")
    D = np.zeros_like(base)
    for m in morphs:
        if m.get("vertex_count", -1) not in (-1, len(base)):
            raise ValueError(f"{path.name} : morph prévu pour {m['vertex_count']} sommets, la base en a {len(base)}")
        values = np.array(m["deltas"]["values"], float)
        index = values[:, 0].astype(int)
        if index.min() < 0 or index.max() >= len(base):
            raise ValueError(f"{path.name} : sommet hors de la base")
        np.add.at(D, index, values[:, 1:4] * units)
    return D


def warp(points, source, target):
    """déformation douce (noyau linéaire et partie affine) qui amène `source` sur `target`."""
    def kernel(a):
        return np.linalg.norm(a[:, None] - source[None], axis=2)

    n = len(source)
    P = np.c_[np.ones(n), source]
    A = np.block([[kernel(source), P], [P.T, np.zeros((4, 4))]])
    w = np.linalg.lstsq(A, np.r_[target - source, np.zeros((4, 3))], rcond=None)[0]
    return points + kernel(points) @ w[:n] + np.c_[np.ones(len(points)), points] @ w[n:]


def closest_on_triangles(p, t):
    """point le plus proche de p (..., 3) sur les triangles t (..., 3, 3) : coordonnées barycentriques et distance."""
    a, b, c = t[..., 0, :], t[..., 1, :], t[..., 2, :]
    u, v, w = b - a, c - a, p - a
    uu, uv, vv = (u * u).sum(-1), (u * v).sum(-1), (v * v).sum(-1)
    wu, wv = (w * u).sum(-1), (w * v).sum(-1)
    d = np.maximum(uu * vv - uv * uv, 1e-30)
    s, r = (vv * wu - uv * wv) / d, (uu * wv - uv * wu) / d
    bary = np.stack([1 - s - r, s, r], -1)
    dist = np.linalg.norm(p - (bary[..., None] * t).sum(-2), axis=-1)
    dist = np.where((bary >= 0).all(-1), dist, np.inf)
    for i, j in ((0, 1), (1, 2), (2, 0)):
        e = t[..., j, :] - t[..., i, :]
        k = np.clip(((p - t[..., i, :]) * e).sum(-1) / np.maximum((e * e).sum(-1), 1e-30), 0, 1)
        q = np.linalg.norm(p - t[..., i, :] - k[..., None] * e, axis=-1)
        edge = np.zeros_like(bary)
        edge[..., i], edge[..., j] = 1 - k, k
        bary, dist = np.where((q < dist)[..., None], edge, bary), np.minimum(q, dist)
    return bary, dist


def transfer(base, base_faces, deltas, target, target_faces, pairs=None, distance=0.02, candidates=24):
    """déplacements à ajouter aux sommets de la cible, et poids (0 à 1) de chaque sommet."""
    placed, scale, R = base, 1.0, np.eye(3)
    if pairs is not None:
        i, j = np.asarray(pairs, int).reshape(-1, 2).T
        if len(i) < 4:
            raise ValueError("au moins quatre paires")
        scale, R, shift = similarity(base[i], target[j])
        placed = scale * base @ R + shift
        placed = warp(placed, placed[i], target[j])
    corners = placed[base_faces]
    k = min(candidates, len(base_faces))
    _, near = cKDTree(corners.mean(1)).query(target, k=k)
    near = near.reshape(len(target), k)
    bary, dist = closest_on_triangles(target[:, None], corners[near])
    face_normal = unit(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]))
    facing = (face_normal[near] * vertex_normals(target, target_faces)[:, None]).sum(-1) > 0
    dist = np.where(facing, dist, np.inf)
    best = dist.argmin(1)
    row = np.arange(len(target))
    d, bary, faces = dist[row, best], bary[row, best], base_faces[near[row, best]]
    reach = distance * np.linalg.norm(np.ptp(target, axis=0))
    x = np.clip(2 - d / reach, 0, 1)
    weight = x * x * (3 - 2 * x)
    moved = scale * (bary[..., None] * deltas[faces]).sum(1) @ R
    return moved * weight[:, None], weight


def write_obj(template, vertices, out):
    """copie de l'OBJ cible dont seules les positions changent."""
    rest = iter(vertices)
    lines = []
    for line in Path(template).read_text(encoding="utf-8-sig", errors="replace").splitlines():
        t = line.split()
        if t[:1] == ["v"]:
            line = " ".join(["v", *(format(x, ".9g") for x in next(rest)), *t[4:]])
        elif t[:1] == ["vn"]:
            continue  # normales à recalculer à l'import
        elif t[:1] == ["f"]:
            line = " ".join(["f", *("/".join(x.split("/")[:2]).rstrip("/") for x in t[1:])])
        lines.append(line)
    with Path(out).open("x", encoding="utf-8") as f:  # jamais d'écrasement
        f.write("\n".join(lines) + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("base")
    ap.add_argument("cible")
    ap.add_argument("sortie")
    ap.add_argument("--morph", action="append", required=True, metavar="FICHIER[=DOSAGE]")
    ap.add_argument("--paires")
    ap.add_argument("--distance", type=float, default=0.02)
    ap.add_argument("--unites", type=float, default=1.0, help="unités de la base OBJ par centimètre (.dsf)")
    a = ap.parse_args(argv)
    base, base_faces = read_mesh(a.base)
    target, target_faces = read_mesh(a.cible)
    deltas = np.zeros_like(base)
    for item in a.morph:
        name, sep, dose = item.rpartition("=")
        deltas += read_morph(name, base, a.unites) * float(dose) if sep else read_morph(item, base, a.unites)
    pairs = np.loadtxt(a.paires, dtype=int, ndmin=2) if a.paires else None
    moved, weight = transfer(base, base_faces, deltas, target, target_faces, pairs, a.distance)
    if not (weight > 0).any():
        raise SystemExit("les maillages ne se recouvrent pas : vérifier les unités ou fournir --paires")
    write_obj(a.cible, target + moved, a.sortie)
    size = np.linalg.norm(moved, axis=1)
    print(json.dumps(dict(sommets=len(target), couverts=round(float((weight > 0).mean()), 3),
                          deplacement_max=float(size.max()), deplaces=int((size > 1e-9).sum()))))


if __name__ == "__main__":
    main()
