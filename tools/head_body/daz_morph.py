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
from scipy import sparse
from scipy.sparse.linalg import splu
from scipy.spatial import cKDTree

from neck_join import laplacian, similarity, unit, vertex_normals


def read_mesh(path, uv=False):
    """sommets (n, 3) et triangles (m, 3) d'un OBJ ; les polygones sont découpés en éventail.

    Avec uv=True, ajoute les UV par coin (m, 3, 2) et le matériau (m,) de chaque triangle.
    """
    v, vt, f, ft, names, name = [], [], [], [], [], ""
    for line in Path(path).read_text(encoding="utf-8-sig", errors="replace").splitlines():
        t = line.split()
        if not t:
            continue
        if t[0] == "v":
            v.append([float(x) for x in t[1:4]])
        elif t[0] == "vt":
            vt.append([float(x) for x in t[1:3]])
        elif t[0] == "usemtl":
            name = " ".join(t[1:])
        elif t[0] == "f":
            corners = [x.split("/") for x in t[1:]]
            i = [int(c[0]) for c in corners]
            i = [k - 1 if k > 0 else len(v) + k for k in i]
            fan = range(1, len(i) - 1)
            f += [[i[0], i[k], i[k + 1]] for k in fan]
            if uv:
                if any(len(c) < 2 or not c[1] for c in corners):
                    raise ValueError(f"OBJ sans UV : {path}")
                j = [int(c[1]) for c in corners]
                j = [k - 1 if k > 0 else len(vt) + k for k in j]
                ft += [[j[0], j[k], j[k + 1]] for k in fan]
                names += [name] * len(fan)
    V, F = np.array(v, float), np.array(f, int)
    if V.ndim != 2 or F.ndim != 2 or F.min() < 0 or F.max() >= len(V) or not np.isfinite(V).all():
        raise ValueError(f"OBJ illisible : {path}")
    if not uv:
        return V, F
    T, FT = np.array(vt, float), np.array(ft, int)
    if T.ndim != 2 or FT.min() < 0 or FT.max() >= len(T) or not np.isfinite(T).all():
        raise ValueError(f"UV illisibles : {path}")
    return V, F, T[FT], np.array(names)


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


def dot(a, b):
    """produit scalaire sur le dernier axe, avec diffusion (bien plus rapide que (a * b).sum(-1))."""
    return np.einsum("...i,...i->...", a, b)


def closest_on_triangles(p, t):
    """point le plus proche de p (..., 3) sur les triangles t (..., 3, 3) : coordonnées barycentriques et distance."""
    a, b, c = t[..., 0, :], t[..., 1, :], t[..., 2, :]
    u, v, w = b - a, c - a, p - a
    uu, uv, vv = dot(u, u), dot(u, v), dot(v, v)
    wu, wv = dot(w, u), dot(w, v)
    d = np.maximum(uu * vv - uv * uv, 1e-30)
    s, r = (vv * wu - uv * wv) / d, (uu * wv - uv * wu) / d
    bary = np.stack([1 - s - r, s, r], -1)
    off = w - s[..., None] * u - r[..., None] * v
    dist = np.where((bary >= 0).all(-1), dot(off, off), np.inf)  # au carré jusqu'au bout
    for i, j in ((0, 1), (1, 2), (2, 0)):
        e = t[..., j, :] - t[..., i, :]
        rel = p - t[..., i, :]
        k = np.clip(dot(rel, e) / np.maximum(dot(e, e), 1e-30), 0, 1)
        off = rel - k[..., None] * e
        q = dot(off, off)
        closer = q < dist
        if closer.any():
            edge = np.zeros_like(bary)
            edge[..., i], edge[..., j] = 1 - k, k
            bary = np.where(closer[..., None], edge, bary)
            dist = np.where(closer, q, dist)
    return bary, np.sqrt(dist)


def boundary_edges(faces):
    """arêtes portées par un seul triangle."""
    e = np.sort(faces[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), 1)
    edges, count = np.unique(e, axis=0, return_counts=True)
    return edges[count == 1]


def fit(source, source_faces, target, target_faces, pairs=None, passes=24):
    """colle `source` sur la surface de `target` par un déplacement lisse, de plus en plus souple.

    Repris de la correspondance GNM de l'atelier (gnm_flame.py). Les sommets doublés aux coutures d'UV sont
    soudés le temps du calcul. Les bords des deux maillages n'attirent rien.
    """
    points, weld = np.unique(source, axis=0, return_inverse=True)
    weld = weld.ravel()
    faces = weld[source_faces]
    n = len(points)
    stiffness = laplacian(faces, n)
    corners = target[target_faces]
    tree = cKDTree(corners.mean(1))
    open_source = np.zeros(n, bool)
    open_source[boundary_edges(faces)] = True
    # bords de la cible, soudée de même : triangle et côté opposé à chaque coin
    _, target_weld = np.unique(target, axis=0, return_inverse=True)
    welded = target_weld.ravel()[target_faces]
    border = {tuple(e) for e in boundary_edges(welded)}
    open_side = np.array([[tuple(sorted((f[(k + 1) % 3], f[(k + 2) % 3]))) in border for k in range(3)]
                          for f in welded])
    anchor = sparse.csr_matrix((n, n))
    goal = np.zeros((n, 3))
    if pairs is not None:
        i, j = np.asarray(pairs, int).reshape(-1, 2).T
        B = sparse.coo_matrix((np.ones(len(i)), (np.arange(len(i)), weld[i])), shape=(len(i), n)).tocsr()
        anchor = B.T @ B
        goal = B.T @ (target[j] - points[weld[i]])
    size = np.linalg.norm(np.ptp(target, axis=0))
    moved = points.copy()
    for k, stiff in enumerate(np.geomspace(30, .15, passes)):
        d, bary, face = nearest(corners, moved, vertex_normals(moved, faces), tree=tree, cosine=.4)
        on_border = ((bary < 1e-6) & open_side[face]).any(1)
        ok = (d < size * max(.1 * .85 ** k, .01)) & ~on_border & ~open_source
        aim = (bary[..., None] * corners[face]).sum(1) - points
        pull = 20 * max(.82 ** k, .1)
        system = (sparse.diags(ok + 1e-6) + stiff * stiffness + pull * anchor).tocsc()
        right = ok[:, None] * np.nan_to_num(aim) + 1e-6 * (moved - points) + pull * goal
        moved = points + splu(system).solve(right)
    return moved[weld]


def place(source, target, pairs=None, faces=None, points=None):
    """pose `source` sur `target` : positions, échelle et rotation de la similitude.

    Les paires donnent la similitude puis une déformation douce. Avec faces=(source, cible), la surface est
    ensuite ajustée progressivement (voir fit). points : (sur la source, sur la cible), deux tableaux (n, 3) de
    repères hors surface (articulations), ajoutés aux paires pour la similitude et la déformation douce.
    """
    scale, R, placed = 1.0, np.eye(3), source
    if pairs is not None or points is not None:
        i, j = np.asarray([] if pairs is None else pairs, int).reshape(-1, 2).T
        de, vers = source[i], target[j]
        if points is not None:
            de, vers = np.r_[de, points[0]], np.r_[vers, points[1]]
        if len(de) < 4:
            raise ValueError("au moins quatre paires")
        scale, R, shift = similarity(de, vers)
        placed = scale * source @ R + shift
        placed = warp(placed, scale * de @ R + shift, vers)
    if faces is not None:
        placed = fit(placed, faces[0], target, faces[1], pairs)
    return placed, scale, R


def transfer(base, base_faces, deltas, target, target_faces, pairs=None, distance=0.02, candidates=24, adjust=False):
    """déplacements à ajouter aux sommets de la cible, et poids (0 à 1) de chaque sommet."""
    placed, scale, R = place(base, target, pairs, (base_faces, target_faces) if adjust else None)
    corners = placed[base_faces]
    d, bary, face = nearest(corners, target, vertex_normals(target, target_faces), candidates)
    weight = fade(d, distance * np.linalg.norm(np.ptp(target, axis=0)))
    moved = scale * (bary[..., None] * deltas[base_faces[face]]).sum(1) @ R
    return moved * weight[:, None], weight


def nearest(corners, points, normals, candidates=24, tree=None, cosine=0.0):
    """triangle de même orientation le plus proche de chaque point : distance, barycentriques, indice."""
    k = min(candidates, len(corners))
    tree = tree or cKDTree(corners.mean(1))
    near = tree.query(points, k=k)[1].reshape(len(points), k)
    bary, dist = closest_on_triangles(points[:, None], corners[near])
    face_normal = unit(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]))
    dist = np.where((face_normal[near] * normals[:, None]).sum(-1) > cosine, dist, np.inf)
    best = dist.argmin(1)
    row = np.arange(len(points))
    return dist[row, best], bary[row, best], near[row, best]


def fade(distance, reach):
    """1 jusqu'à `reach`, s'éteint à deux fois `reach`."""
    x = np.clip(2 - distance / reach, 0, 1)
    return x * x * (3 - 2 * x)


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
    ap.add_argument("--ajuster", action="store_true", help="ajuste la base sur la surface de la cible (formes différentes)")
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
    moved, weight = transfer(base, base_faces, deltas, target, target_faces, pairs, a.distance, adjust=a.ajuster)
    if not (weight > 0).any():
        raise SystemExit("les maillages ne se recouvrent pas : vérifier les unités ou fournir --paires")
    write_obj(a.cible, target + moved, a.sortie)
    size = np.linalg.norm(moved, axis=1)
    print(json.dumps(dict(sommets=len(target), couverts=round(float((weight > 0).mean()), 3),
                          deplacement_max=float(size.max()), deplaces=int((size > 1e-9).sum()))))


if __name__ == "__main__":
    main()
