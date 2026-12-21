import json
from pathlib import Path
import subprocess
import sys

import numpy as np
import pytest

import metahuman_template_handoff
from metahuman_template_handoff import prepare, prepare_character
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


def test_character_export_via_cli_preserves_separate_templates(tmp_path):
    head = tmp_path / "head.obj"
    body = tmp_path / "body.obj"
    head.write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\nvt 0 0\nvt 1 0\nvt 0 1\nf 1/1 2/2 3/3\n")
    body.write_text(head.read_text().replace("vt 0 0", "v 1 1 0\nvt 1 1\nvt 0 0")
                    .replace("f 1/1 2/2 3/3", "f 1/2 2/3 4/1 3/4"))
    out = tmp_path / "character"
    args = [sys.executable, str(Path(metahuman_template_handoff.__file__)),
            "--template", str(head), "--fit", str(head), "--out", str(out)]
    invalid_args = subprocess.run([*args, "--body-template", str(body)],
                                  capture_output=True, text=True)
    assert invalid_args.returncode == 2 and not out.exists()
    result = subprocess.run([*args, "--body-template", str(body), "--body-fit", str(body)],
                            check=True, capture_output=True, text=True)
    report = json.loads((out / "report.json").read_text())
    assert report == json.loads(result.stdout)
    assert not report["neck_seam_qualified"] and not report["rig_qualified"]
    for name, template in (("head", head), ("body", body)):
        mesh = read_obj(out / report["parts"][name]["mesh"])
        ref = read_obj(template)
        assert mesh["faces"] == ref["faces"]
        np.testing.assert_array_equal(mesh["corner_uv"], ref["corner_uv"])
        part = json.loads((out / report["parts"][name]["report"]).read_text())
        assert part["output_sha256"] == report["parts"][name]["mesh_sha256"]

    with pytest.raises(FileExistsError):
        prepare_character(head, head, body, body, out)
    rejected = tmp_path / "rejected"
    with pytest.raises(ValueError, match="control-point counts"):
        prepare_character(head, head, body, head, rejected)
    assert not rejected.exists()
    assert not list(tmp_path.glob(".metahuman-*"))
