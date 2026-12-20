import numpy as np
import pytest

from metahuman_template_handoff import prepare
from topos_adapter import read_obj


def test_handoff_preserves_template_order_and_drops_stale_normals(tmp_path):
    ref, fit = (tmp_path / name for name in ("reference.obj", "fit.obj"))
    uv = "vt 0 0\nvt 1 0\nvt 0 1\n"
    ref.write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\n" + uv + "vn 0 0 1\nf 1/1/1 2/2/1 3/3/1\n")
    fit.write_text("v 0 1 1\nv 0 0 1\nv 1 0 1\n" + uv + "f 2/1 3/2 1/3\n")
    mapping = tmp_path / "map.npy"
    np.save(mapping, [2, 0, 1])
    out = tmp_path / "out"
    report = prepare(ref, fit, out, vertex_map=mapping)
    obj = out / "fit-on-template.obj"
    mesh = read_obj(obj)
    assert mesh["faces"] == [(0, 1, 2)]
    np.testing.assert_array_equal(mesh["vertices"], [[0, 0, 1], [1, 0, 1], [0, 1, 1]])
    assert "vn " not in obj.read_text()
    assert report["displacement_max_input_units"] == 1
    assert not report["rig_qualified"]

    fit.write_text(fit.read_text().replace("f 2/1 3/2 1/3", "f 2/1 1/3 3/2"))
    with pytest.raises(ValueError, match="winding"):
        prepare(ref, fit, tmp_path / "rejected", vertex_map=mapping)
