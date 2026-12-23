import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from texture_transfer import main  # noqa: E402

SIZE = 128


def sphere(path, n, m, spin=0.0, uv=True, material="peau", offset=0):
    """sphère ouverte aux pôles ; spin décale la couture des UV sans changer la surface."""
    V, T, F = [], [], []
    for j in range(m + 1):
        t = .15 + (np.pi - .3) * j / m
        for i in range(n + 1):
            a = 2 * np.pi * i / n + spin
            V.append([10 * np.sin(t) * np.sin(a), 10 * np.cos(t), 10 * np.sin(t) * np.cos(a)])
            T.append([i / n + offset, 1 - j / m])
    for j in range(m):
        for i in range(n):
            p, q = j * (n + 1) + i, j * (n + 1) + i + 1
            F += [[p, p + n + 1, q], [q, p + n + 1, q + n + 1]]
    face = (lambda k: f"{k+1}/{k+1}") if uv else (lambda k: f"{k+1}")
    path.write_text("".join(f"v {x} {y} {z}\n" for x, y, z in V) + "".join(f"vt {u} {v}\n" for u, v in T)
                    + f"usemtl {material}\n" + "".join(f"f {face(a)} {face(b)} {face(c)}\n" for a, b, c in F))
    return str(path)


def plane(path, turned=False):
    uv = [(0, 0), (1, 0), (1, 1), (0, 1)]
    if turned:  # mêmes points, UV tournées d'un quart de tour : +u suit +y
        uv = [(0, 1), (0, 0), (1, 0), (1, 1)]
    path.write_text("".join(f"v {x} {y} 0\n" for x, y in [(0, 0), (1, 0), (1, 1), (0, 1)])
                    + "".join(f"vt {u} {v}\n" for u, v in uv) + "f 1/1 2/2 3/3\nf 1/1 3/3 4/4\n")
    return str(path)


def image(path, array):
    Image.fromarray(array.astype(np.uint8)).save(path)
    return str(path)


def load(path):
    return np.asarray(Image.open(path), float)


def ramp(spin, width=256, height=256):
    """couleur fonction du point 3D : sin et cos de la longitude, puis la latitude."""
    u, v = np.meshgrid((np.arange(width) + .5) / width, 1 - (np.arange(height) + .5) / height)
    a = 2 * np.pi * u + spin
    return np.stack([128 + 100 * np.sin(a), 128 + 100 * np.cos(a), 255 * v], -1)


def test_colour_follows_the_surface_across_layouts(tmp_path):
    src = sphere(tmp_path / "s.obj", 64, 48)
    dst = sphere(tmp_path / "c.obj", 40, 30, spin=1.0)
    tex = image(tmp_path / "s.png", ramp(0))
    main([src, dst, "--carte", tex, str(tmp_path / "out.png"), "--taille", str(SIZE)])
    assert np.abs(load(tmp_path / "out.png") - ramp(1.0, SIZE, SIZE))[4:-4].mean() < 3
    assert (load(tmp_path / "out.masque.png") > 250).mean() > .98
    with pytest.raises(SystemExit, match="existe"):
        main([src, dst, "--carte", tex, str(tmp_path / "out.png")])


def test_background_is_kept_where_the_source_is_absent(tmp_path):
    src = sphere(tmp_path / "s.obj", 32, 24)
    dst = sphere(tmp_path / "c.obj", 32, 24)
    lines = [f"v {float(l.split()[1]) * (3 if float(l.split()[1]) > 0 else 1)} {l.split()[2]} {l.split()[3]}"
             if l.startswith("v ") else l for l in Path(dst).read_text().splitlines()]
    Path(dst).write_text("\n".join(lines))
    red = image(tmp_path / "r.png", np.full((32, 32, 3), [200, 0, 0]))
    blue = image(tmp_path / "b.png", np.full((32, 32, 3), [0, 0, 200]))
    main([src, dst, "--carte", red, str(tmp_path / "out.png"), blue, "--taille", str(SIZE)])
    out = load(tmp_path / "out.png")
    assert (out == [200, 0, 0]).all(-1).mean() > .3 and (out == [0, 0, 200]).all(-1).mean() > .2


@pytest.mark.parametrize("flags, green", [([], -1), (["--sortie-directx"], 1)])
def test_normal_is_re_expressed_in_target_tangents(tmp_path, flags, green):
    src, dst = plane(tmp_path / "s.obj"), plane(tmp_path / "c.obj", turned=True)
    tilted = np.array([.6, 0, .8])  # penche vers +x, soit -v sur la cible tournée
    tex = image(tmp_path / "n.png", np.full((16, 16, 3), np.round((tilted + 1) * 127.5)))
    main([src, dst, "--normale", tex, str(tmp_path / "out.png"), "--taille", "32", *flags])
    n = load(tmp_path / "out.png")[16, 16] / 127.5 - 1
    assert np.allclose(n, [0, green * .6, .8], atol=.02)


@pytest.mark.parametrize("flags, red", [([], 1), (["--source-directx"], -1)])
def test_source_green_convention(tmp_path, flags, red):
    src, dst = plane(tmp_path / "s.obj"), plane(tmp_path / "c.obj", turned=True)
    tex = image(tmp_path / "n.png", np.full((16, 16, 3), np.round((np.array([0, .6, .8]) + 1) * 127.5)))
    main([src, dst, "--normale", tex, str(tmp_path / "out.png"), "--taille", "32", *flags])
    n = load(tmp_path / "out.png")[16, 16] / 127.5 - 1
    assert np.allclose(n, [red * .6, 0, .8], atol=.02)


def test_udim_tiles_materials_and_borrowed_uv(tmp_path):
    a = Path(sphere(tmp_path / "a.obj", 32, 24)).read_text()
    b = Path(sphere(tmp_path / "b.obj", 32, 24, material="yeux", offset=1)).read_text()
    n = a.count("\nv ") + 1
    shifted = [("f " + " ".join("/".join(str(int(i) + n) for i in c.split("/")) for c in l.split()[1:]))
               if l.startswith("f ") else l for l in b.splitlines()]
    (tmp_path / "s.obj").write_text(a + "\n".join(shifted))
    image(tmp_path / "t.1001.png", np.full((8, 8, 3), 100))
    image(tmp_path / "t.1002.png", np.full((8, 8, 3), 100))
    template = sphere(tmp_path / "gabarit.obj", 20, 16)
    bare = sphere(tmp_path / "nu.obj", 20, 16, uv=False)
    common = [str(tmp_path / "s.obj"), bare, "--uv-de", template, "--taille", "32"]
    with pytest.raises(ValueError, match="UDIM"):
        main(common + ["--carte", str(tmp_path / "t.1001.png"), str(tmp_path / "x.png")])
    main(common + ["--carte", str(tmp_path / "t.<UDIM>.png"), str(tmp_path / "y.png")])
    main(common + ["--materiaux-source", "peau", "--carte", str(tmp_path / "t.1001.png"), str(tmp_path / "z.png")])
    for name in ("y.png", "z.png"):
        assert np.median(load(tmp_path / name)) == 100
