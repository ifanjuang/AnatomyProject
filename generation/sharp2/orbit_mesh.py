"""Guide d'orbite rendu depuis un maillage (jusqu'à 360°), au même format que orbit_refine.py rendu.

    orbit_mesh.py MAILLAGE SORTIE --photo IMAGE [--camera X_camera.json | --faces morpho.npz] [--angle 360]

Deux sources :
- corps posé SAM 3D Body (.npz : pred_vertices + pred_cam_t, ou V, avec sa focale) : pose de la photo, sans texture ;
- export .glb de l'atelier avec son <nom>_camera.json : texturé, tête calée sur la photo, corps **au repos**.

Le rendu est fait sur CPU. La vue 0 est la caméra de la photo. Ces caméras sont celles du maillage, pas celles
d'un splat : `optimiser` les refuse, l'export COLMAP (colmap_export.py) sert à reconstruire depuis les images.
"""
from __future__ import annotations

import argparse
import io
import json
import math
import struct
from pathlib import Path

import numpy as np
from PIL import Image

from orbit_refine import SCHEMA, crossview_path, new_folder, path_angles

GREY = .62
MESH_ANGLE = 90  # un maillage a des côtés ; un splat tiré d’une photo reste limité à orbit_refine.MAX_ANGLE


def load_glb(path):
    """pièces {V, F, uv, texture} d'un GLB sans transformation de nœud (celui que l'atelier écrit)."""
    data = Path(path).read_bytes()
    if data[:4] != b"glTF":
        raise ValueError("fichier GLB attendu")
    n = struct.unpack("<I", data[12:16])[0]
    doc = json.loads(data[20:20 + n])
    blob = data[28 + n:]

    def view(i):
        v = doc["bufferViews"][i]
        start = v.get("byteOffset", 0)
        return blob[start:start + v["byteLength"]]

    def accessor(i):
        a = doc["accessors"][i]
        kind = {5121: np.uint8, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}[a["componentType"]]
        width = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        v = doc["bufferViews"][a["bufferView"]]
        if v.get("byteStride", 0) not in (0, kind().itemsize * width):
            raise ValueError("GLB à données entrelacées non géré")
        start = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        return np.frombuffer(blob, kind, a["count"] * width, start).reshape(a["count"], width)

    if any(set(node) & {"matrix", "translation", "rotation", "scale"} for node in doc.get("nodes", [])):
        raise ValueError("GLB avec transformations de nœuds non géré")
    parts = []
    for mesh in doc["meshes"]:
        for p in mesh["primitives"]:
            att = p["attributes"]
            V = accessor(att["POSITION"]).astype(np.float64)
            F = accessor(p["indices"]).astype(np.int64).reshape(-1, 3)
            uv = accessor(att["TEXCOORD_0"]).astype(np.float64) if "TEXCOORD_0" in att else None
            texture = None
            material = doc.get("materials", [{}])[p["material"]] if "material" in p else {}
            ref = material.get("pbrMetallicRoughness", {}).get("baseColorTexture")
            if ref is not None and uv is not None:
                image = doc["images"][doc["textures"][ref["index"]]["source"]]
                rgba = Image.open(io.BytesIO(view(image["bufferView"]))).convert("RGBA")
                rgba.thumbnail((2048, 2048))
                texture = np.asarray(rgba, np.float32) / 255
            parts.append(dict(V=V, F=F, uv=uv, texture=texture, masked=material.get("alphaMode") in ("MASK", "BLEND")))
    return parts


def from_atelier(glb, camera):
    """pièces dans le repère de la caméra de la photo, K, verticale du sujet et taille de référence."""
    c = json.loads(Path(camera).read_text(encoding="utf-8"))
    M, R0, o0, Tt = (np.asarray(c[k], np.float64) for k in ("M", "R0", "o0", "Tt"))
    back = np.linalg.inv(M).T
    parts = load_glb(glb)
    for p in parts:  # export = ((caméra - o0) @ R0) @ M.T + Tt
        p["V"] = (p["V"] - Tt) @ back @ R0.T + o0
    up = R0 @ np.linalg.inv(M) @ np.array([0., 1., 0.])
    K = np.asarray(c["K"], np.float64)
    return parts, K, up / np.linalg.norm(up), (round(2 * K[0, 2] + 1), round(2 * K[1, 2] + 1))


def from_body(npz, faces=None, photo_size=None):
    with np.load(npz) as d:
        if "pred_vertices" in d.files:
            V = d["pred_vertices"] + d["pred_cam_t"].reshape(1, 3)
        else:
            V = d["V"]
        key = next((k for k in ("focal_length", "focal", "focale") if k in d.files), None)
        if key is None:
            raise ValueError("focale absente du .npz")
        focal = float(np.ravel(d[key])[0])
        F = d["faces"] if "faces" in d.files else None
        size = (int(d["hw"][1]), int(d["hw"][0])) if "hw" in d.files else photo_size
    if F is None:
        if not faces:
            raise ValueError("faces absentes : donner --faces (morpho.npz ou mhr_lod1_uv.npz de l'atelier)")
        with np.load(faces) as d:
            F = d["faces"]
    V, F = np.asarray(V, np.float64).reshape(-1, 3), np.asarray(F, np.int64).reshape(-1, 3)
    if F.max() >= len(V):
        raise ValueError("faces et sommets incompatibles")
    K = np.array([[focal, 0, (size[0] - 1) / 2], [0, focal, (size[1] - 1) / 2], [0, 0, 1.]])
    return [dict(V=V, F=F, uv=None, texture=None, masked=False)], K, np.array([0., -1., 0.]), size


def vertex_normals(V, F):
    n = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    out = np.zeros_like(V)
    for i in range(3):
        np.add.at(out, F[:, i], n)
    return out / np.maximum(np.linalg.norm(out, axis=1, keepdims=True), 1e-12)


def fragments(P, F, K, w, h, batch=2_000_000):
    """(pixel, face, coordonnées barycentriques corrigées de la perspective, profondeur) de chaque pixel couvert."""
    z = P[:, 2]
    xy = np.stack([K[0, 0] * P[:, 0] / np.maximum(z, 1e-9) + K[0, 2],
                   K[1, 1] * P[:, 1] / np.maximum(z, 1e-9) + K[1, 2]], 1)
    t = xy[F]
    low = np.maximum(np.floor(t.min(1)).astype(np.int64), 0)
    high = np.minimum(np.ceil(t.max(1)).astype(np.int64), [w - 1, h - 1])
    wide = high - low + 1
    d1, d2 = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
    area = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]
    ids = np.nonzero((z[F] > .01).all(1) & (wide > 0).all(1) & (np.abs(area) > 1e-9))[0]
    sizes = wide[ids, 0] * wide[ids, 1]
    ends = np.cumsum(sizes)
    start = 0
    while start < len(ids):
        stop = max(start + 1, int(np.searchsorted(ends, (ends[start - 1] if start else 0) + batch)))
        f, s = ids[start:stop], sizes[start:stop]
        face = np.repeat(f, s)
        offset = np.arange(s.sum()) - np.repeat(np.cumsum(s) - s, s)
        px = low[face, 0] + offset % wide[face, 0]
        py = low[face, 1] + offset // wide[face, 0]
        rx, ry = px - t[face, 0, 0], py - t[face, 0, 1]
        b1 = (rx * d2[face, 1] - ry * d2[face, 0]) / area[face]
        b2 = (ry * d1[face, 0] - rx * d1[face, 1]) / area[face]
        inside = (b1 >= -1e-6) & (b2 >= -1e-6) & (b1 + b2 <= 1 + 1e-6)
        face, px, py, b1, b2 = face[inside], px[inside], py[inside], b1[inside], b2[inside]
        b = np.stack([1 - b1 - b2, b1, b2], 1) / z[F[face]]
        depth = 1 / b.sum(1)
        yield py * w + px, face, b * depth[:, None], depth
        start = stop


def render(parts, view, K, size):
    """image RVB sur fond noir et couverture, caméra OpenCV `view` (monde = caméra de la photo)."""
    w, h = size
    color, zbuf = np.zeros((h * w, 3), np.float32), np.full(h * w, np.inf)
    for p in parts:
        P = p["V"] @ view[:3, :3].T + view[:3, 3]
        N = vertex_normals(P, p["F"])
        for pixel, face, bary, depth in fragments(P, p["F"], K, w, h):
            near = depth < zbuf[pixel]
            pixel, face, bary, depth = pixel[near], face[near], bary[near], depth[near]
            order = np.argsort(-depth, kind="stable")  # la dernière écriture gagne : la plus proche
            pixel, face, bary, depth = pixel[order], face[order], bary[order], depth[order]
            corners = p["F"][face]
            normal = np.einsum("ij,ijk->ik", bary, N[corners])
            point = np.einsum("ij,ijk->ik", bary, P[corners])
            normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-12)
            ray = point / np.maximum(np.linalg.norm(point, axis=1, keepdims=True), 1e-12)
            facing = np.abs((normal * ray).sum(1))[:, None]
            if p["texture"] is None:
                rgb = GREY * (.3 + .7 * facing) * np.ones(3)
            else:
                uv = np.einsum("ij,ijk->ik", bary, p["uv"][corners]) % 1
                th, tw = p["texture"].shape[:2]
                texel = p["texture"][np.minimum((uv[:, 1] * th).astype(int), th - 1),
                                     np.minimum((uv[:, 0] * tw).astype(int), tw - 1)]
                rgb = texel[:, :3] * (.75 + .25 * facing)
                if p["masked"]:  # cils, filets : on ne garde que les texels opaques
                    solid = texel[:, 3] >= .5
                    pixel, depth, rgb = pixel[solid], depth[solid], rgb[solid]
            color[pixel], zbuf[pixel] = rgb, depth
    return color.reshape(h, w, 3), np.isfinite(zbuf).reshape(h, w)


def orbit_view(pivot, up, yaw, pitch):
    """monde -> caméra : orbite autour du pivot, verticale `up` ; identité à 0°. Mêmes signes que orbit_refine."""
    u = up / np.linalg.norm(up)
    axis, cos = np.cross(u, [0., -1., 0.]), float(-u[1])
    skew = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    align = np.eye(3) + skew + skew @ skew / (1 + cos) if cos > -.999999 else np.diag([1., -1., -1.])
    a, b = math.radians(yaw), math.radians(pitch)
    ry = np.array([[math.cos(a), 0, math.sin(a)], [0, 1, 0], [-math.sin(a), 0, math.cos(a)]])
    rx = np.array([[1, 0, 0], [0, math.cos(b), -math.sin(b)], [0, math.sin(b), math.cos(b)]])
    R = align.T @ (rx @ ry) @ align
    V = np.eye(4)
    V[:3, :3], V[:3, 3] = R, pivot - R @ pivot
    return V


def angles(angle, pitch, images):
    if angle == 360:
        return np.arange(images) * 360 / images, np.full(images, float(pitch))
    if not 0 < angle <= MESH_ANGLE:
        raise ValueError(f"--angle : 360, ou au plus {MESH_ANGLE}°")
    return path_angles(angle, pitch, images)


def render_mesh_orbit(mesh, out, photo, *, camera=None, faces=None, angle=360, pitch=0, images=73, width=576,
                      crossview=False, log=print):
    with Image.open(photo) as im:
        photo_size = im.size
    if Path(mesh).suffix.lower() == ".glb":
        if not camera:
            raise ValueError("un GLB demande son fichier <nom>_camera.json (--camera)")
        parts, K, up, reference = from_atelier(mesh, camera)
    else:
        parts, K, up, reference = from_body(mesh, faces, photo_size)
    if abs(photo_size[1] / photo_size[0] / (reference[1] / reference[0]) - 1) > .03:
        raise ValueError(f"photo {photo_size[0]}x{photo_size[1]} : proportions différentes de la caméra {reference}")
    if not 2 <= images <= 361 or not 64 <= width <= 2048:
        raise ValueError("--images entre 2 et 361, --largeur entre 64 et 2048")
    scale = photo_size[0] / reference[0]
    K_photo = np.diag([scale, scale, 1.]) @ K
    wide = max(32, round(width / 32) * 32)
    size = (wide, max(32, round(wide * photo_size[1] / photo_size[0] / 32) * 32))
    K_out = np.diag([size[0] / photo_size[0], size[1] / photo_size[1], 1.]) @ K_photo
    V_all = np.concatenate([p["V"] for p in parts])
    pivot = (V_all.min(0) + V_all.max(0)) / 2
    if pivot[2] <= 0:
        raise ValueError("maillage derrière la caméra : repère ou fichier caméra incorrect")
    out = new_folder(out)
    for name in ("frames", "alpha", "gris"):
        (out / name).mkdir()
    views = []
    for i, (yaw, elevation) in enumerate(zip(*angles(angle, pitch, images))):
        V = orbit_view(pivot, up, float(yaw), float(elevation))
        rgb, cover = render(parts, V, K_out, size)
        if i == 0 and cover.mean() < .01:
            raise ValueError("maillage absent de la vue de la photo : caméra incorrecte")
        picture = Image.fromarray((np.clip(rgb, 0, 1) * 255 + .5).astype(np.uint8))
        picture.save(out / "frames" / f"{i:04d}.png")
        picture.convert("L").convert("RGB").save(out / "gris" / f"{i:04d}.png")
        Image.fromarray((cover * 255).astype(np.uint8)).save(out / "alpha" / f"{i:04d}.png")
        views.append(dict(name=f"{i:04d}.png", yaw=float(yaw), pitch=float(elevation), world_to_camera=V.tolist()))
        if (i + 1) % 10 == 0 or i + 1 == images:
            log(f"vue {i + 1}/{images}")
    pick = np.random.default_rng(0).permutation(len(V_all))[:20000]
    np.savez_compressed(out / "points.npz", xyz=V_all[pick].astype(np.float32),
                        rgb=np.full((len(pick), 3), 160, np.uint8))
    data = dict(schema=SCHEMA, size=list(size), source_size=list(photo_size), focal_px=float(K_photo[0, 0]),
                K=K_out.tolist(), pivot=pivot.tolist(), views=views, provenance="rendered", sujet=None, maillage=True)
    (out / "cameras.json").write_text(json.dumps(data, indent=1), encoding="utf-8")
    if crossview:
        (out / "crossview.json").write_text(json.dumps(crossview_path(views, size[0], float(K_out[0, 0])), indent=1),
                                            encoding="utf-8")
    return data


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("maillage")
    ap.add_argument("sortie")
    ap.add_argument("--photo", required=True)
    ap.add_argument("--camera", help="<nom>_camera.json de l'export atelier (avec un .glb)")
    ap.add_argument("--faces", help=".npz contenant « faces » (avec un corps SAM 3D)")
    ap.add_argument("--angle", type=float, default=360)
    ap.add_argument("--hauteur", type=float, default=0)
    ap.add_argument("--images", type=int, default=73)
    ap.add_argument("--largeur", type=int, default=576)
    a = ap.parse_args(argv)
    try:
        render_mesh_orbit(a.maillage, a.sortie, a.photo, camera=a.camera, faces=a.faces, angle=a.angle,
                          pitch=a.hauteur, images=a.images, width=a.largeur)
    except ValueError as e:
        raise SystemExit(str(e))


if __name__ == "__main__":
    main()
