"""Chaîne orbite sur CPU, avec un rasteriseur différentiable de remplacement (gsplat demande CUDA)."""
import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

torch = pytest.importorskip("torch")

import orbit_refine as ob  # noqa: E402
from canonical_ply import write  # noqa: E402
from ply_audit import REQUIRED, read_vertices  # noqa: E402

SIZE = (64, 64)


def raster(means, quats, scales, opacities, colors, viewmats, Ks, width, height, **_):
    V, K = viewmats[0], Ks[0]
    p = means @ V[:3, :3].T + V[:3, 3]
    order = torch.argsort(p[:, 2])
    p, s, o, c = p[order], scales[order], opacities[order], colors[order]
    uv = p @ K.T
    uv = uv[:, :2] / uv[:, 2:].clamp_min(1e-6)
    radius = s.mean(1) * K[0, 0] / p[:, 2].clamp_min(1e-6)
    y, x = torch.meshgrid(torch.arange(height) + .5, torch.arange(width) + .5, indexing="ij")
    d2 = (x.reshape(-1, 1) - uv[:, 0]) ** 2 + (y.reshape(-1, 1) - uv[:, 1]) ** 2
    a = (o * torch.exp(-d2 / (2 * radius ** 2))).clamp(0, .999)
    through = torch.cumprod(torch.cat((torch.ones(len(a), 1), 1 - a), 1), 1)
    weight = a * through[:, :-1]
    return (weight @ c).reshape(1, height, width, 3), (1 - through[:, -1]).reshape(1, height, width, 1), {}


def splat(path, colors):
    g = np.linspace(-.6, .6, 12)
    x, y = [a.ravel() for a in np.meshgrid(g, g)]
    data = np.zeros(len(x), [(n, "<f4") for n in REQUIRED])
    data["x"], data["y"], data["z"] = x, y, 3 + .5 * (x ** 2 + y ** 2)
    sh = ob.sh_from_rgb(colors)
    for i in range(3):
        data[f"f_dc_{i}"] = sh[:, i]
        data[f"scale_{i}"] = np.log(.07)
    data["rot_0"], data["opacity"] = 1, 2.0
    write(path, data)


@pytest.fixture
def scene(tmp_path):
    """vérité, version aux couleurs fausses, photo, images « réparées » et témoin rendus depuis la vérité."""
    rng = np.random.default_rng(1)
    truth = rng.uniform(.2, .8, (144, 3))
    splat(tmp_path / "truth.ply", truth)
    splat(tmp_path / "bad.ply", np.clip(truth + rng.uniform(-.25, .25, truth.shape), 0, 1))
    args = dict(backend=raster, device="cpu")
    ob.render_orbit(tmp_path / "bad.ply", tmp_path / "orbit", 80, SIZE, images=9, width=64, **args)
    ob.render_orbit(tmp_path / "truth.ply", tmp_path / "ref", 80, SIZE, images=9, width=64, **args)
    ob.render_orbit(tmp_path / "truth.ply", tmp_path / "held", 80, SIZE, angle=20, images=5, width=64, **args)
    held = json.loads((tmp_path / "held" / "cameras.json").read_text())
    (tmp_path / "cam.json").write_text(json.dumps({"K": held["K"], "world_to_camera": held["views"][1]["world_to_camera"]}))
    return tmp_path


def test_orbit_starts_at_the_source_view_and_sweeps_both_sides(scene):
    data = json.loads((scene / "orbit" / "cameras.json").read_text())
    yaws = [v["yaw"] for v in data["views"]]
    assert abs(yaws[0]) < 1e-9 and abs(yaws[-1]) < 1e-9 and max(yaws) == pytest.approx(30) and min(yaws) == pytest.approx(-30)
    assert np.allclose(data["views"][0]["world_to_camera"], np.eye(4), atol=1e-6)
    assert len(list((scene / "orbit" / "frames").iterdir())) == 9


def test_reoptimisation_improves_the_held_out_view(scene):
    source = (scene / "bad.ply").read_bytes()
    report = ob.refine(scene / "bad.ply", scene / "orbit", scene / "out", scene / "ref" / "frames",
                       scene / "ref" / "frames" / "0000.png", witness=(scene / "held" / "frames" / "0001.png", scene / "cam.json"),
                       steps=150, backend=raster, device="cpu", log=lambda _: None)
    assert report["status"] == "meilleur" and report["psnr_apres"]["temoin"] > report["psnr_avant"]["temoin"] + 3
    assert (scene / "bad.ply").read_bytes() == source
    assert len(read_vertices(scene / "out" / "refined.ply", mmap=False)[0]) == 144


def test_colors_only_keeps_geometry_and_reports_unverified(scene):
    report = ob.refine(scene / "bad.ply", scene / "orbit", scene / "out", scene / "ref" / "frames",
                       scene / "ref" / "frames" / "0000.png", colors_only=True, steps=20, backend=raster,
                       device="cpu", log=lambda _: None)
    before, after = [read_vertices(p, mmap=False)[0] for p in (scene / "bad.ply", scene / "out" / "refined.ply")]
    assert report["status"] == "non_verifie" and np.array_equal(before["x"], after["x"])
    assert not np.array_equal(before["f_dc_0"], after["f_dc_0"])


def test_refuses_missing_or_reshaped_frames(scene):
    args = dict(backend=raster, device="cpu", log=lambda _: None)
    (scene / "partial").mkdir()
    with pytest.raises(ValueError, match="réparée"):
        ob.refine(scene / "bad.ply", scene / "orbit", scene / "a", scene / "partial", scene / "ref" / "frames" / "0000.png", **args)
    Image.new("RGB", (64, 32)).save(scene / "wide.png")
    with pytest.raises(ValueError, match="proportions"):
        ob.refine(scene / "bad.ply", scene / "orbit", scene / "b", scene / "ref" / "frames", scene / "wide.png", **args)


def test_mask_removes_the_background_and_optimisation_keeps_the_subject_only(scene):
    vertices = read_vertices(scene / "bad.ply", mmap=False)[0]
    wall = vertices.copy()
    wall["z"] += 6  # décor loin derrière, visible à travers le masque
    write(scene / "room.ply", np.concatenate((vertices, wall)))
    mask = np.zeros((64, 64), np.uint8)
    mask[8:56, 8:56] = 255
    mask[8:56, 8:14] = 128  # incertain : gardé
    Image.fromarray(mask).save(scene / "mask.png")
    args = dict(backend=raster, device="cpu")
    data = ob.render_orbit(scene / "room.ply", scene / "masked", 80, SIZE, images=5, width=64, mask=scene / "mask.png", **args)
    kept = read_vertices(scene / "masked" / "sujet.ply", mmap=False)[0]
    assert data["sujet"] == dict(splats=len(kept), sur=288)
    assert 0 < len(kept) <= 144 and kept["z"].max() < 5
    report = ob.refine(scene / "room.ply", scene / "masked", scene / "out", scene / "masked" / "frames",
                       scene / "masked" / "frames" / "0000.png", steps=2, log=lambda _: None, **args)
    assert len(read_vertices(scene / "out" / "refined.ply", mmap=False)[0]) == len(kept)
    assert report["input"].endswith("sujet.ply")
    Image.new("L", (64, 64)).save(scene / "empty.png")
    with pytest.raises(ValueError, match="vide"):
        ob.render_orbit(scene / "room.ply", scene / "none", 80, SIZE, images=5, mask=scene / "empty.png", **args)


def node_camera(az, el, pivot):
    """placement du nœud CrossViewWarp (_orbit_C_tgt puis _look_at), recopié pour vérifier la convention."""
    a, e = np.radians(-az), np.radians(-el)
    ry = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])
    rx = np.array([[1, 0, 0], [0, np.cos(e), -np.sin(e)], [0, np.sin(e), np.cos(e)]])
    eye = pivot + ry @ rx @ -pivot
    f = (pivot - eye) / np.linalg.norm(pivot - eye)
    right = np.cross([0, 1.0, 0], f)
    right /= np.linalg.norm(right)
    C = np.eye(4)
    C[:3, 0], C[:3, 1], C[:3, 2], C[:3, 3] = right, np.cross(f, right), f, eye
    return C


def test_crossview_path_places_the_same_cameras(scene):
    data = ob.render_orbit(scene / "bad.ply", scene / "cv", 80, SIZE, angle=30, pitch=15, images=9, width=64,
                           crossview=True, backend=raster, device="cpu")
    path = json.loads((scene / "cv" / "crossview.json").read_text())
    assert path["use_keyframes"] and [k["f"] for k in path["keyframes"]] == list(range(1, 10))
    assert path["hfov"] == pytest.approx(2 * np.degrees(np.arctan(32 / 80)))
    for view, key in zip(data["views"], path["keyframes"]):
        camera_to_world = np.linalg.inv(np.array(view["world_to_camera"]))
        assert np.allclose(camera_to_world, node_camera(key["az"], key["el"], np.array(data["pivot"])), atol=2e-4)


def test_shipped_comfy_workflow_matches_the_tool():
    graph = json.loads((Path(__file__).parent / "comfy" / "orbit_h3_union2.json").read_text(encoding="utf-8"))
    for node in graph.values():
        for value in node["inputs"].values():
            assert not isinstance(value, list) or value[0] in graph
    by_type = {n["class_type"]: n["inputs"] for n in graph.values()}
    frames = next(n["inputs"]["value"] for n in graph.values() if n["_meta"]["title"].startswith("Images"))
    assert (frames - 5) % 17 == 0
    assert [n["inputs"]["value"] for n in graph.values() if n["_meta"]["title"].startswith("OPTION")] == [False] * 5
    views = [dict(yaw=y, pitch=p) for y, p in zip(*ob.path_angles(30, 0, frames))]
    expected = ob.crossview_path(views, 576, 800)["keyframes"]
    keys = json.loads(by_type["CrossViewWarp"]["keyframes"])
    assert [k["f"] for k in keys] == [k["f"] for k in expected]
    assert np.allclose([k["az"] for k in keys], [k["az"] for k in expected], atol=1e-3)


def test_photo_and_upscaled_frames_keep_their_own_size(scene):
    (scene / "big").mkdir()
    for f in sorted((scene / "ref" / "frames").glob("*.png")):
        Image.open(f).resize((128, 128), Image.Resampling.BICUBIC).save(scene / "big" / f.name)
    Image.open(scene / "ref" / "frames" / "0000.png").resize((240, 240)).save(scene / "photo.png")
    sizes = []

    def recording(means, quats, scales, opacities, colors, world_to_camera, K, width, height, **kwargs):
        sizes.append((width, height, round(float(K[0, 0, 0]), 2)))
        return raster(means, quats, scales, opacities, colors, world_to_camera, K, width, height, **kwargs)

    report = ob.refine(scene / "bad.ply", scene / "orbit", scene / "hd", scene / "big", scene / "photo.png", steps=20,
                       photo_max=192, backend=recording, device="cpu", log=lambda _: None)
    assert report["taille_photo"] == [192, 192] and report["tailles_images"] == [(128, 128)]
    cams = json.loads((scene / "orbit" / "cameras.json").read_text())
    focal = {(w, w, round(cams["focal_px"] * w / cams["source_size"][0], 2)) for w in (128, 192)}
    assert set(sizes) == focal
