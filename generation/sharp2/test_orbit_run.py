import json
import struct
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

torch = pytest.importorskip("torch")

import colmap_export  # noqa: E402
import orbit_mesh as om  # noqa: E402
import orbit_run  # noqa: E402
from comfy_provider import GeneratedArtifact  # noqa: E402
from perspective_audit import camera  # noqa: E402

FACES = np.array([[0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7], [0, 1, 5], [0, 5, 4], [2, 3, 7], [2, 7, 6],
                  [1, 2, 6], [1, 6, 5], [0, 4, 7], [0, 7, 3]])


def box(center, half):
    signs = np.array([[-1, -1, -1], [1, -1, -1], [1, 1, -1], [-1, 1, -1], [-1, -1, 1], [1, -1, 1], [1, 1, 1],
                      [-1, 1, 1]], float)
    return np.asarray(center, float) + signs * np.asarray(half, float)


@pytest.fixture
def body(tmp_path):
    np.savez(tmp_path / "corps.npz", pred_vertices=box((0, 0, 0), (.3, .8, .2)), pred_cam_t=np.array([0., 0., 3.]),
             focal_length=np.array(160.))
    np.savez(tmp_path / "morpho.npz", faces=FACES)
    Image.new("RGB", (128, 128), (90, 60, 50)).save(tmp_path / "photo.png")
    return tmp_path


def test_orbit_uses_the_same_cameras_as_the_splat_tool():
    pivot = np.array([0., 0., 2.])
    for yaw, pitch in ((25, 0), (-30, 10), (0, 0)):
        expected = camera(torch.tensor(pivot, dtype=torch.float32), yaw, pitch).numpy()
        assert np.allclose(om.orbit_view(pivot, np.array([0., -1., 0.]), yaw, pitch), expected, atol=1e-5)
    tilted = np.array([.3, -1., .2])
    V = om.orbit_view(pivot, tilted, 90, 0)
    assert np.allclose(om.orbit_view(pivot, tilted, 0, 0), np.eye(4))
    moved = np.linalg.inv(V)[:3, 3] - pivot  # la caméra tourne autour de la verticale du sujet
    assert abs(moved @ tilted - (-pivot) @ tilted) < 1e-9


def test_full_turn_from_a_posed_body_without_splat(body):
    data = om.render_mesh_orbit(body / "corps.npz", body / "orbit", body / "photo.png", faces=body / "morpho.npz",
                                images=8, width=128, log=lambda _: None)
    assert data["maillage"] and [v["yaw"] for v in data["views"]] == [i * 45 for i in range(8)]
    assert np.allclose(data["views"][0]["world_to_camera"], np.eye(4))
    front = np.asarray(Image.open(body / "orbit" / "alpha" / "0000.png")) > 0
    side = np.asarray(Image.open(body / "orbit" / "alpha" / "0002.png")) > 0
    ys, xs = np.nonzero(front)
    # la face avant (z = 2,8 m, f = 160 px) fait 34 x 91 px ; de profil la boîte est plus étroite
    assert abs((xs.max() - xs.min()) - 34) <= 2 and abs((ys.max() - ys.min()) - 91) <= 2
    assert side.sum() < .8 * front.sum()


def atelier_export(folder, camera_points, texture):
    """GLB minimal écrit comme l'export de l'atelier : export = ((caméra - o0) @ R0) @ M.T + Tt."""
    R0, M = np.diag([1., -1., -1.]), 100 * np.eye(3)
    o0, Tt = np.array([0., 0., 3.]), np.array([1., 2., 3.])
    P = (((camera_points - o0) @ R0) @ M.T + Tt).astype(np.float32)
    uv = np.full((len(P), 2), .5, np.float32)
    png = folder / "tex.png"
    Image.new("RGB", (4, 4), texture).save(png)
    blobs = [P.tobytes(), uv.tobytes(), FACES.astype(np.uint32).tobytes(), png.read_bytes()]
    views, offset, binary = [], 0, b""
    for b in blobs:
        views.append(dict(buffer=0, byteOffset=offset, byteLength=len(b)))
        binary += b + b"\0" * (-len(b) % 4)
        offset = len(binary)
    doc = dict(asset=dict(version="2.0"), nodes=[dict(mesh=0)], bufferViews=views, buffers=[dict(byteLength=offset)],
               accessors=[dict(bufferView=0, componentType=5126, count=len(P), type="VEC3"),
                          dict(bufferView=1, componentType=5126, count=len(P), type="VEC2"),
                          dict(bufferView=2, componentType=5125, count=FACES.size, type="SCALAR")],
               images=[dict(bufferView=3, mimeType="image/png")], textures=[dict(source=0)],
               materials=[dict(pbrMetallicRoughness=dict(baseColorTexture=dict(index=0)))],
               meshes=[dict(primitives=[dict(attributes=dict(POSITION=0, TEXCOORD_0=1), indices=2, material=0)])])
    js = json.dumps(doc).encode()
    js += b" " * (-len(js) % 4)
    (folder / "tete.glb").write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(js) + len(binary))
                                      + struct.pack("<II", len(js), 0x4E4F534A) + js
                                      + struct.pack("<II", len(binary), 0x004E4942) + binary)
    (folder / "tete_camera.json").write_text(json.dumps(dict(
        K=[[160, 0, 63.5], [0, 160, 63.5], [0, 0, 1]], R0=R0.tolist(), o0=o0.tolist(), M=M.tolist(), Tt=Tt.tolist())))


def test_atelier_glb_comes_back_into_the_photo_camera(body):
    atelier_export(body, box((0, 0, 3), (.3, .8, .2)), (200, 40, 40))
    parts, K, up, size = om.from_atelier(body / "tete.glb", body / "tete_camera.json")
    assert np.allclose(parts[0]["V"], box((0, 0, 3), (.3, .8, .2)), atol=1e-4)
    assert size == (128, 128) and np.allclose(up, [0, -1, 0])
    om.render_mesh_orbit(body / "tete.glb", body / "orbit", body / "photo.png", camera=body / "tete_camera.json",
                         images=5, width=128, log=lambda _: None)
    pixel = np.asarray(Image.open(body / "orbit" / "frames" / "0000.png"))[64, 64].astype(int)
    assert pixel[0] > 150 and pixel[1] < 60


class FakeProvider:
    base_url = "http://fake"

    def __init__(self, frames, folder):
        self.frames, self.folder, self.calls = frames, folder, []
        self.transport = self

    def health(self):
        return {}

    def request_json(self, method, url, payload=None, **kwargs):
        self.calls.append((method, url))
        if "object_info" in url:
            kind = url.rsplit("/", 1)[1]
            return {kind: {"input": {"required": {"model_name": [["a\\b.safetensors"]]}}}}
        return {}

    def generate(self, *, workflow, bindings, values, output_dir):
        self.graph = workflow
        output_dir.mkdir(parents=True)
        artifacts = []
        for i in range(self.frames):
            name = f"frame_{i + 1:05d}_.png"
            Image.new("RGB", (128, 128), (i * 3, 0, 0)).save(output_dir / name)
            artifacts.append(GeneratedArtifact(filename=name, subfolder="x", kind="output", node_id="66",
                                               local_path=output_dir / name))
        (output_dir / "apercu.mp4").write_bytes(b"mp4")
        artifacts.append(GeneratedArtifact(filename="apercu.mp4", subfolder="x", kind="output", node_id="68",
                                           local_path=output_dir / "apercu.mp4"))

        class Result:
            pass
        result = Result()
        result.artifacts = list(reversed(artifacts))
        return result


def read_images_bin(path):
    data, offset, out = path.read_bytes(), 8, []
    for _ in range(struct.unpack_from("<Q", data)[0]):
        values = struct.unpack_from("<i4d3di", data, offset)
        offset += struct.calcsize("<i4d3di")
        end = data.index(b"\0", offset)
        count = struct.unpack_from("<Q", data, end + 1)[0]
        points = [struct.unpack_from("<ddq", data, end + 9 + 24 * k) for k in range(count)]
        out.append((values, data[offset:end].decode(), points))
        offset = end + 9 + 24 * count
    return out


def test_full_run_launches_collects_and_writes_colmap(body, capsys):
    comfy = body / "ComfyUI"
    (comfy / "input").mkdir(parents=True)
    fake = FakeProvider(22, body)
    orbit_run.main([str(body / "run"), "--photo", str(body / "photo.png"), "--comfy-dir", str(comfy),
                    "--maillage", str(body / "corps.npz"), "--faces", str(body / "morpho.npz"), "--angle", "360",
                    "--images", "22", "--largeur", "128", "--latent"], provider=fake)
    kinds = {n["class_type"] for n in fake.graph.values()}
    # options éteintes retirées, option allumée gardée
    assert not kinds & {"CrossViewWarp", "Kandinsky6VSRUpscale", "MiniMaxH3RefModApply", "ComfySwitchNode"}
    assert "MiniMaxH3LatentUpscaleWithModel" in kinds
    assert fake.graph["6"]["inputs"]["value"] == 22 and "360" in fake.graph["3"]["inputs"]["value"]
    assert Path(fake.graph["20"]["inputs"]["directory"]).is_dir()
    assert ("POST", "http://fake/free") in fake.calls
    out = body / "run"
    assert np.asarray(Image.open(out / "images" / "0021.png"))[0, 0, 0] == 63
    images = read_images_bin(out / "colmap" / "sparse" / "0" / "images.bin")
    assert len(images) == 23 and images[0][1] == "photo.png" and images[0][0][1:8] == (1, 0, 0, 0, 0, 0, 0)
    assert all(len(points) > 4 for _, _, points in images)  # ArtiFixer calcule l'échelle depuis ces observations
    views = json.loads((out / "orbite" / "cameras.json").read_text())["views"]
    w, x, y, z = images[7][0][1:5]
    R = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                  [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                  [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    assert np.allclose(R, np.array(views[6]["world_to_camera"])[:3, :3], atol=1e-6)
    assert json.loads((out / "colmap" / "provenance.json").read_text())["observed"] == ["photo.png"]
    assert "ORBIT_VIDEO=" in capsys.readouterr().out


def test_refusals(body):
    base = [str(body / "r"), "--photo", str(body / "photo.png"), "--simuler"]
    with pytest.raises(SystemExit, match="pas de dos"):
        orbit_run.main(base + ["--ply", "x.ply", "--focale", "100", "--angle", "360"])
    with pytest.raises(SystemExit, match="CrossView"):
        orbit_run.main(base + ["--maillage", str(body / "corps.npz"), "--faces", str(body / "morpho.npz"),
                               "--angle", "360", "--images", "22", "--crossview"])
    with pytest.raises(SystemExit, match="caméras d'un maillage"):
        orbit_run.main([str(body / "s"), "--photo", "p", "--maillage", "m", "--optimiser"])


def test_mesh_arc_reaches_90_degrees_but_no_more():
    yaw, _ = om.angles(90, 0, 73)
    assert abs(yaw.max() - 90) < 1e-6 and abs(yaw.min() + 90) < 1e-6
    with pytest.raises(ValueError, match="90"):
        om.angles(105, 0, 73)


def test_final_photo_is_a_second_guide_at_its_azimuth():
    cams = dict(size=[576, 768], K=[[800, 0, 288], [0, 800, 384], [0, 0, 1]],
                views=[dict(yaw=i * 360 / 73, pitch=0.0) for i in range(73)])
    for angle, frame in ((None, 72), (180.0, 36), (360.0, 72)):
        graph = orbit_run.build_graph(cams, "g", "photo.png", options=dict(latent=True), end_photo="fin.png",
                                      end_angle=angle)
        guides = [n["inputs"] for n in graph.values() if n["_meta"]["title"] == "Photo finale en guide"]
        assert len(guides) == 2 and all(x["frame_idx"] == frame for x in guides)
    with pytest.raises(ValueError, match="hors de l'orbite"):
        orbit_run.end_frame([dict(yaw=0.0), dict(yaw=30.0)], 180)


def test_turbo_switches_lora_and_steps_together():
    cams = dict(size=[576, 768], K=[[800, 0, 288], [0, 800, 384], [0, 0, 1]],
                views=[dict(yaw=0.0, pitch=0.0)] * 22)
    for turbo, steps, split in ((False, 20, 10), (True, 4, 2)):
        graph = orbit_run.build_graph(cams, "guide", "photo.png", options=dict(turbo=turbo, latent=True))
        nodes = {n["class_type"]: n["inputs"] for n in graph.values()}
        assert graph[nodes["BasicScheduler"]["steps"][0]]["inputs"]["value"] == steps
        assert graph[nodes["SplitSigmas"]["step"][0]]["inputs"]["value"] == split
        source = graph[nodes["MiniMaxH3FunControlNetApply"]["model"][0]]["class_type"]
        assert source == ("LoraLoaderModelOnly" if turbo else "UNETLoader")


def test_windows_model_paths_follow_comfyui():
    graph = {"1": {"class_type": "UNETLoader", "inputs": {"model_name": "a/b.safetensors"}}}
    orbit_run.local_names(graph, FakeProvider(0, None), "http://fake")
    assert graph["1"]["inputs"]["model_name"] == "a\\b.safetensors"
