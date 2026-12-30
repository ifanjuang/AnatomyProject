import json

import numpy as np
import pytest

from forearm_atlas import extract, names, registration, topology


def landmarks():
    return dict(elbow_ulna=[-.01, 0, 0], elbow_radius=[.01, 0, 0],
                wrist_ulna=[-.02, -.25, 0], wrist_radius=[.02, -.25, 0])


def case():
    return dict(units="m", frame="RH_Y_UP", side="left", atlas=landmarks(), target=landmarks())


def test_roll_and_length_only():
    spec = case()
    spec["target"] = {key: [1, y * 1.2, -x] for key, (x, y, z) in landmarks().items()}
    mat, err = registration(spec, "left")
    assert err < 1e-8
    assert np.allclose(mat @ [.02, -.1, .03, 1], [1.03, -.12, -.02, 1])
    assert np.linalg.det(mat[:3, :3]) == pytest.approx(1.2)
    spec["target"]["wrist_radius"][2] -= .002
    spec["target"]["wrist_ulna"][2] += .002
    assert registration(spec, "left")[1] == pytest.approx(2)


@pytest.mark.parametrize("change", [{"units": "cm"}, {"frame": "UE"}, {"side": "right"},
                                   {"atlas": dict(landmarks(), wrist_radius=[np.nan, 0, 0])},
                                   {"target": dict(landmarks(), wrist_radius=[-.03, -.25, 0])}])
def test_bad_marks(change):
    with pytest.raises(ValueError):
        registration(case() | change, "left")


def test_branching_edge():
    tm = pytest.importorskip("trimesh")
    cube = tm.creation.box()
    cube.faces = np.vstack([cube.faces, cube.faces[0]])
    t = topology(cube)
    assert t["branching_edges"] == 3 and not t["closed_single_volume_candidate"]
    assert t["signed_volume_m3"] is None


def test_node_transform_and_metadata(tmp_path):
    tm = pytest.importorskip("trimesh")
    scene = tm.Scene()
    records = []
    for name in names("right"):
        scene.add_geometry(tm.creation.box(), node_name=name,
                           transform=np.diag([.01, .01, .01, 1]))
        records.append(dict(name=name, side="right"))
    (tmp_path / "ecorche.glb").write_bytes(scene.export(file_type="glb"))
    (tmp_path / "ecorche.structures.json").write_text(json.dumps(records))
    report, data = extract(tmp_path, "right")
    assert not report["registered"] and not report["fem_qualified"]
    assert np.allclose(np.ptp(data["vertices_0"], axis=0), .01)
    assert report["structures"][0]["signed_volume_m3"] == pytest.approx(1e-6)
    with pytest.raises(ValueError, match="atlas entry"):
        extract(tmp_path, "left")
