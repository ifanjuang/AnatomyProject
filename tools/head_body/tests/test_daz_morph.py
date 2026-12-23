import gzip
import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from daz_morph import main, read_mesh, read_morph, transfer  # noqa: E402


def sphere(n, m, r=10.0, centre=(0, 0, 0)):
    V, F = [], []
    for j in range(m + 1):
        t = np.pi * (j + .5) / (m + 1)
        for i in range(n):
            a = 2 * np.pi * i / n
            V.append([r * np.sin(t) * np.sin(a), r * np.cos(t), r * np.sin(t) * np.cos(a)])
    for j in range(m):
        for i in range(n):
            p, q = j * n + i, j * n + (i + 1) % n
            F += [[p, p + n, q], [q, p + n, q + n]]
    return np.array(V) + centre, np.array(F)


def bump(V):
    """bosse vers l'avant, maximum 1 en (0, 0, r)"""
    return np.exp(-((V - [0, 0, 10]) ** 2).sum(1) / 20)[:, None] * [0, 0, 1.0]


def test_transfer_to_other_topology():
    V, F = sphere(64, 48)
    W, G = sphere(41, 29)
    moved, weight = transfer(V, F, bump(V), W, G)
    assert weight.min() == 1
    assert np.abs(moved - bump(W)).max() < .05


def test_pairs_align_another_scale_and_pose():
    V, F = sphere(64, 48)
    W, G = sphere(41, 29)
    T = W * 2.5 + [30, -4, 7]
    j = np.arange(0, len(T), 41)
    i = np.array([np.linalg.norm(V - W[k], axis=1).argmin() for k in j])
    moved, weight = transfer(V, F, bump(V), T, G, np.c_[i, j])
    assert (weight > 0).mean() > .95
    assert np.abs(moved - 2.5 * bump(W)).max() < .3


def test_no_overlap_moves_nothing():
    V, F = sphere(32, 24)
    moved, weight = transfer(V, F, bump(V), V + [100, 0, 0], F)
    assert not weight.any() and not moved.any()


def dsf(path, values, count, pack=False):
    data = json.dumps({"modifier_library": [{"morph": {"vertex_count": count, "deltas": {"values": values}}}]}).encode()
    path.write_bytes(gzip.compress(data) if pack else data)


@pytest.mark.parametrize("pack", [False, True])
def test_dsf_plain_and_gzip(tmp_path, pack):
    base = np.zeros((5, 3))
    dsf(tmp_path / "m.dsf", [[2, 1, 2, 3]], 5, pack)
    D = read_morph(tmp_path / "m.dsf", base, units=.01)
    assert np.allclose(D[2], [.01, .02, .03]) and not D[[0, 1, 3, 4]].any()


def test_dsf_for_another_figure_is_refused(tmp_path):
    dsf(tmp_path / "m.dsf", [[0, 1, 0, 0]], 7)
    with pytest.raises(ValueError, match="7 sommets"):
        read_morph(tmp_path / "m.dsf", np.zeros((5, 3)))


def test_command_keeps_uv_and_faces_and_never_overwrites(tmp_path):
    V, F = sphere(24, 16)
    text = "".join(f"v {x} {y} {z}\n" for x, y, z in V) + "vt 0 0\n" + "".join(f"f {a+1}/1 {b+1}/1 {c+1}/1\n" for a, b, c in F)
    (tmp_path / "base.obj").write_text(text)
    (tmp_path / "morphe.obj").write_text("".join(f"v {x} {y} {z}\n" for x, y, z in V + bump(V)) + "f 1 2 3\n")
    args = [str(tmp_path / n) for n in ("base.obj", "base.obj", "out.obj")] + ["--morph", f"{tmp_path / 'morphe.obj'}=0.5"]
    main(args)
    out, faces = read_mesh(tmp_path / "out.obj")
    assert np.array_equal(faces, F) and np.abs(out - V - .5 * bump(V)).max() < 1e-6
    keep = lambda p: [l for l in p.read_text().splitlines() if not l.startswith("v ")]
    assert keep(tmp_path / "out.obj") == keep(tmp_path / "base.obj")
    with pytest.raises(FileExistsError):
        main(args)
