"""Reporte les textures d'un maillage sur les UV d'un autre (« rebake ») : FLAME ou Genesis vers MetaHuman.

usage : texture_transfer.py <source.obj> <cible.obj> --carte <entrée> <sortie.png> [fond.png]
        [--normale <entrée> <sortie.png> [fond.png]] [--paires paires.txt] [--taille 2048]

--carte : couleur, rugosité ou autre donnée, recopiée telle quelle. --normale : carte tangente, réexprimée
dans le repère de la cible. fond.png : texture de la cible gardée là où la source ne couvre pas. Une entrée
contenant <UDIM> lit une tuile par fichier (1001, 1002...). paires.txt : « sommet_source sommet_cible », comme
daz_morph.py. --uv-de : OBJ fournissant faces et UV à une cible qui n'en a pas (sortie de topos_flame.py).
Écrit aussi <sortie>.masque.png : blanc là où la texture vient de la source. Repères tangents approchés (ni
MikkTSpace ni groupes de lissage) ; images en 8 bits.
"""
from __future__ import annotations

import argparse
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage
from scipy.spatial import cKDTree

from daz_morph import fade, nearest, place, read_mesh
from neck_join import unit, vertex_normals


def tiles(corner_uv):
    """colonne et rang UDIM de chaque triangle, d'après le centre de ses UV."""
    return np.floor(corner_uv.mean(1)).astype(int)


def rasterize(corner_uv, faces, size):
    """triangle (-1 = aucun) et barycentriques au centre de chaque pixel d'une tuile ; corner_uv dans 0..1."""
    owner = np.full((size, size), -1)
    bary = np.zeros((size, size, 3))
    pixels = np.stack([corner_uv[..., 0] * size - .5, (1 - corner_uv[..., 1]) * size - .5], -1)
    for n in faces:
        a, b, c = pixels[n]
        lo = np.maximum(np.ceil(np.min(pixels[n], 0)).astype(int), 0)
        hi = np.minimum(np.floor(np.max(pixels[n], 0)).astype(int), size - 1)
        area = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        if (hi < lo).any() or abs(area) < 1e-12:
            continue
        x, y = np.meshgrid(np.arange(lo[0], hi[0] + 1), np.arange(lo[1], hi[1] + 1))
        s = ((x - a[0]) * (c[1] - a[1]) - (y - a[1]) * (c[0] - a[0])) / area
        t = ((b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0])) / area
        inside = (s >= -1e-9) & (t >= -1e-9) & (s + t <= 1 + 1e-9)
        owner[y[inside], x[inside]] = n
        bary[y[inside], x[inside]] = np.stack([1 - s - t, s, t], -1)[inside]
    return owner, bary


def sample(image, uv):
    """lecture bilinéaire, uv dans 0..1, origine en bas à gauche."""
    h, w = image.shape[:2]
    x = np.clip(uv[:, 0] * w - .5, 0, w - 1)
    y = np.clip((1 - uv[:, 1]) * h - .5, 0, h - 1)
    i, j = np.minimum(x.astype(int), w - 2), np.minimum(y.astype(int), h - 2)
    fx, fy = (x - i)[:, None], (y - j)[:, None]
    top = image[j, i] * (1 - fx) + image[j, i + 1] * fx
    return top * (1 - fy) + (image[j + 1, i] * (1 - fx) + image[j + 1, i + 1] * fx) * fy


def tangents(vertices, faces, corner_uv):
    """directions 3D de +u et de +v de chaque triangle."""
    t = vertices[faces]
    e1, e2 = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
    d1, d2 = corner_uv[:, 1] - corner_uv[:, 0], corner_uv[:, 2] - corner_uv[:, 0]
    det = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]
    det = np.where(np.abs(det) < 1e-20, 1.0, det)[:, None]
    return (e1 * d2[:, 1:] - e2 * d1[:, 1:]) / det, (e2 * d1[:, :1] - e1 * d2[:, :1]) / det


def frame(normal, tu, tv):
    """repère (tangente, bitangente, normale) orthonormé autour de la normale lissée."""
    a = unit(tu - normal * (normal * tu).sum(1, keepdims=True))
    b = np.cross(normal, a)
    b *= np.where((b * tv).sum(1, keepdims=True) < 0, -1.0, 1.0)
    return np.stack([a, b, normal], 1)


def interpolate(bary, values, faces, index, chunk=500_000):
    """somme pondérée des trois coins values[faces[index]], par lots pour borner la mémoire."""
    out = np.empty((len(index), values.shape[-1]))
    for k in range(0, len(index), chunk):
        part = slice(k, k + chunk)
        out[part] = np.einsum("ij,ijk->ik", bary[part], values[faces[index[part]]])
    return out


def reproject(value, source_frame, target_frame, source_directx=False, target_directx=False, chunk=500_000):
    """normales tangentes 0..255 : repère source (frame, triangles) vers repère cible, modifiées sur place.

    source_frame et target_frame rendent les repères (n, 3, 3) du lot demandé.
    """
    for k in range(0, len(value), chunk):
        part = slice(k, k + chunk)
        n = value[part] / 127.5 - 1
        if source_directx:
            n[:, 1] = -n[:, 1]
        world = np.einsum("ni,nij->nj", n, source_frame(part))
        n = unit(np.einsum("nij,nj->ni", target_frame(part), world))
        if target_directx:
            n[:, 1] = -n[:, 1]
        value[part] = (n + 1) * 127.5


def correspondence(source, source_faces, target, target_faces, target_uv, size, pairs, distance, adjust=False, chunk=20_000):
    """pour chaque pixel couvert de la cible : triangle source, barycentriques, poids et repères."""
    placed = place(source, target, pairs, (source_faces, target_faces) if adjust else None)[0]
    owner, bary = rasterize(target_uv, np.arange(len(target_faces)), size)
    pixel = np.flatnonzero(owner.ravel() >= 0)
    face = owner.ravel()[pixel]
    b = bary.reshape(-1, 3)[pixel]
    del owner, bary
    point = interpolate(b, target, target_faces, face)
    normal = unit(interpolate(b, vertex_normals(target, target_faces), target_faces, face))
    del b
    corners = placed[source_faces]
    tree = cKDTree(corners.mean(1))
    d = np.empty(len(pixel))
    hit = np.empty(len(pixel), int)
    hit_bary = np.empty((len(pixel), 3))

    def find(start):
        part = slice(start, start + chunk)
        d[part], hit_bary[part], hit[part] = nearest(corners, point[part], normal[part], tree=tree)

    with ThreadPoolExecutor(os.cpu_count()) as pool:  # NumPy libère le verrou : un lot par cœur
        list(pool.map(find, range(0, len(pixel), chunk)))
    weight = fade(d, distance * np.linalg.norm(np.ptp(target, axis=0)))
    return dict(pixel=pixel, face=face, normal=normal, hit=hit, bary=hit_bary, weight=weight, placed=placed)


def read_tiles(path, numbers):
    """{numéro UDIM: image (h, w, 3)} ; une entrée sans <UDIM> vaut pour l'unique tuile de la source."""
    path = str(path)
    if "<UDIM>" not in path:
        if len(numbers) > 1:
            raise ValueError(f"la source occupe les tuiles {sorted(numbers)} : mettre <UDIM> dans {path}, "
                             "ou restreindre avec --materiaux-source")
        files = {n: Path(path) for n in numbers}
    else:
        files = {n: Path(path.replace("<UDIM>", str(n))) for n in numbers}
    images = {n: np.asarray(Image.open(f).convert("RGB"), float) for n, f in files.items() if f.is_file()}
    if not images:
        raise ValueError(f"aucune texture trouvée : {path}")
    return images


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source")
    ap.add_argument("cible")
    ap.add_argument("--carte", action="append", nargs="+", default=[], metavar="FICHIER")
    ap.add_argument("--normale", action="append", nargs="+", default=[], metavar="FICHIER")
    ap.add_argument("--paires")
    ap.add_argument("--ajuster", action="store_true", help="ajuste la source sur la surface de la cible (formes différentes)")
    ap.add_argument("--uv-de")
    ap.add_argument("--materiaux-source", help="noms usemtl gardés, séparés par des virgules")
    ap.add_argument("--exclure-source", help=".npy : triangles de la source à ignorer (faces internes)")
    ap.add_argument("--tuile-cible", type=int, default=1001)
    ap.add_argument("--taille", type=int, default=2048)
    ap.add_argument("--distance", type=float, default=0.02)
    ap.add_argument("--finesse", type=int, default=1, choices=(1, 2, 3, 4),
                    help="calcule à N fois la taille puis réduit : bords plus propres, temps et mémoire × N²")
    ap.add_argument("--marge", type=int, default=8, help="débord en pixels autour des îlots")
    ap.add_argument("--source-directx", action="store_true", help="normales source en convention DirectX")
    ap.add_argument("--sortie-directx", action="store_true", help="normales écrites pour Unreal (DirectX)")
    a = ap.parse_args(argv)
    jobs = [(False, j) for j in a.carte] + [(True, j) for j in a.normale]
    if not jobs or any(len(j) not in (2, 3) for _, j in jobs):
        ap.error("donner --carte ou --normale : entrée sortie [fond]")
    outputs = [Path(p) for _, j in jobs for p in (j[1], str(Path(j[1]).with_suffix("")) + ".masque.png")]
    if len(set(outputs)) != len(outputs) or any(p.exists() for p in outputs):
        raise SystemExit("une sortie existe déjà ou est donnée deux fois : rien n'est écrit")

    V, F, UV, material = read_mesh(a.source, uv=True)
    if a.exclure_source:
        garde = ~np.load(a.exclure_source)
        F, UV, material = F[garde], UV[garde], material[garde]
    if a.materiaux_source:
        keep = np.isin(material, a.materiaux_source.split(","))
        if not keep.any():
            raise SystemExit(f"matériaux de la source : {sorted(set(material))}")
        F, UV = F[keep], UV[keep]
    if a.uv_de:
        W = read_mesh(a.cible)[0]
        template, G, target_uv, _ = read_mesh(a.uv_de, uv=True)
        if len(template) != len(W) or not np.array_equal(np.sort(read_mesh(a.cible)[1], 1), np.sort(G, 1)):
            raise SystemExit("--uv-de : sommets ou faces différents de la cible")
    else:
        W, G, target_uv, _ = read_mesh(a.cible, uv=True)
    wanted = np.array([(a.tuile_cible - 1001) % 10, (a.tuile_cible - 1001) // 10])
    in_tile = (tiles(target_uv) == wanted).all(1)
    if not in_tile.any():
        raise SystemExit(f"aucune face de la cible dans la tuile {a.tuile_cible}")
    local_uv = np.where(in_tile[:, None, None], target_uv - wanted, -10.0)  # hors tuile : hors image
    pairs = np.loadtxt(a.paires, dtype=int, ndmin=2) if a.paires else None
    size = a.taille * a.finesse
    marge = a.marge * a.finesse
    c = correspondence(V, F, W, G, local_uv, size, pairs, a.distance, a.ajuster)
    if not (c["weight"] > 0).any():
        raise SystemExit("les maillages ne se recouvrent pas : vérifier les unités ou fournir --paires")

    source_tile = tiles(UV)
    number = 1001 + source_tile[:, 0] + 10 * source_tile[:, 1]
    corner = np.arange(3 * len(F)).reshape(-1, 3)  # les UV sont par coin, pas par sommet
    uv = interpolate(c["bary"], (UV - source_tile[:, None]).reshape(-1, 2), corner, c["hit"])
    if a.normale:
        smooth = vertex_normals(c["placed"], F)
        source_normal = unit(interpolate(c["bary"], smooth, F, c["hit"]))
        su, sv = tangents(c["placed"], F, UV)
        tu, tv = tangents(W, G, target_uv)

        def source_frame(part):
            return frame(source_normal[part], su[c["hit"][part]], sv[c["hit"][part]])

        def target_frame(part):
            return frame(c["normal"][part], tu[c["face"][part]], tv[c["face"][part]])

    report = {}
    for is_normal, job in jobs:
        images = read_tiles(job[0], set(number.tolist()))
        value = np.zeros((len(c["pixel"]), 3))
        found = np.zeros(len(c["pixel"]), bool)
        for n, image in images.items():
            here = number[c["hit"]] == n
            value[here], found[here] = sample(image, uv[here]), True
        weight = c["weight"] * found
        if is_normal:
            reproject(value, source_frame, target_frame, a.source_directx, a.sortie_directx)
        neutral = np.array([128., 128., 255.]) if is_normal else np.zeros(3)
        if len(job) == 3:
            back = Image.open(job[2]).convert("RGB").resize((size, size), Image.BICUBIC)
            out = np.array(back, float)
        else:
            out = np.tile(neutral, (size, size, 1))
        flat = out.reshape(-1, 3)
        under = flat[c["pixel"]] if len(job) == 3 else np.where(weight[:, None] > 0, value, neutral)
        alpha = weight[:, None] if len(job) == 3 else (weight > 0)[:, None].astype(float)
        mixed = under * (1 - alpha) + value * alpha
        if is_normal:  # un fondu de deux normales n'est plus de longueur 1
            mixed = (unit(mixed / 127.5 - 1) + 1) * 127.5
        flat[c["pixel"]] = mixed
        mask = np.zeros(size * size)
        mask[c["pixel"]] = weight
        mask = mask.reshape(size, size)
        if marge > 0:
            covered = np.zeros(size * size, bool)
            covered[c["pixel"]] = True if len(job) == 3 else weight > 0
            covered = covered.reshape(size, size)
            away, (y, x) = ndimage.distance_transform_edt(~covered, return_indices=True)
            pad = ~covered & (away <= marge)
            out[pad] = out[y[pad], x[pad]]
        for path, data in ((Path(job[1]), out), (Path(job[1]).with_suffix(".masque.png"), mask * 255)):
            picture = Image.fromarray(np.clip(data + .5, 0, 255).astype(np.uint8))
            if a.finesse > 1:
                picture = picture.resize((a.taille, a.taille), Image.BOX)
                if is_normal and data.ndim == 3:  # la moyenne raccourcit les normales
                    picture = Image.fromarray(np.clip((unit(np.asarray(picture) / 127.5 - 1) + 1) * 127.5 + .5, 0, 255).astype(np.uint8))
            with path.open("xb") as f:  # jamais d'écrasement
                picture.save(f, "PNG")
        report[Path(job[1]).name] = round(float((weight > 0).mean()), 3)
    print(json.dumps(dict(pixels=int(len(c["pixel"])), couverts=report)))


if __name__ == "__main__":
    main()
