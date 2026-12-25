import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from convertir import main, relief  # noqa: E402
from daz_morph import read_mesh, write_obj  # noqa: E402
from test_texture_transfer import load, ramp, sphere  # noqa: E402


def test_trois_topologies_par_le_pivot(tmp_path):
    """deux sphères de maillages différents, enregistrées sur une troisième : forme et couleur passent."""
    bib = ["--bibliotheque", str(tmp_path / "bib")]
    pivot = sphere(tmp_path / "pivot.obj", 72, 54)
    a, b = sphere(tmp_path / "a.obj", 48, 36), sphere(tmp_path / "b.obj", 40, 30, spin=1.0)
    for nom, obj in (("a", a), ("b", b)):
        main(bib + ["enregistrer", nom, obj, pivot])

    # forme dans la topologie a, allongée, puis déplacée dans un autre repère
    V = read_mesh(a)[0]
    write_obj(a, V * [1, 1.25, 1] * .01 + [3, 0, 0], tmp_path / "forme.obj")
    main(bib + ["maillage", "a", "b", str(tmp_path / "forme.obj"), str(tmp_path / "sortie.obj")])
    S, F = read_mesh(tmp_path / "sortie.obj")
    assert np.array_equal(F, read_mesh(b)[1])
    r = np.linalg.norm((S - [3, 0, 0]) / [.1, .125, .1], axis=1)  # sur l'ellipsoïde attendu : rayon 1
    assert np.abs(r - 1).max() < .03

    Image.fromarray(ramp(0).astype(np.uint8)).save(tmp_path / "ca.png")
    main(bib + ["texture", "a", "b", "--carte", str(tmp_path / "ca.png"), str(tmp_path / "cb.png"), "--taille", "128"])
    masque = load(tmp_path / "cb.masque.png") > 250
    assert masque.mean() > .9
    assert np.abs(load(tmp_path / "cb.png") - ramp(1.0, 128, 128))[masque].mean() < 6


def test_pivot_gnm_ne_garde_que_la_peau(tmp_path):
    np.savez(tmp_path / "m.npz", template_vertex_positions=np.eye(3).repeat(2, 0).astype(float), triangles=np.array([[0, 2, 4], [1, 3, 5]]),
             triangle_uvs=np.zeros((2, 3, 2)), vertex_group_names=np.array(["skin"]), vertex_groups=np.array([[1, 0, 1, 0, 1, 0]]))
    main(["pivot", str(tmp_path / "m.npz"), str(tmp_path / "p.obj")])
    V, F = read_mesh(tmp_path / "p.obj")
    assert len(V) == 6 and F.tolist() == [[0, 2, 4]]


def test_masque_squelette_et_finesse(tmp_path):
    bib = ["--bibliotheque", str(tmp_path / "bib")]
    pivot, a = sphere(tmp_path / "pivot.obj", 72, 54), sphere(tmp_path / "a.obj", 48, 36)
    masque = np.full((64, 64), 255, np.uint8)
    masque[:, :8] = 0  # une bande d'UV « interne »
    Image.fromarray(masque).save(tmp_path / "m.png")
    (tmp_path / "j.txt").write_text("".join(f"p{i} {x} {y} {z}\n" for i, (x, y, z) in enumerate(((5, 0, 0), (0, 5, 0), (0, 0, 5), (-5, 0, 0)))))
    main(bib + ["enregistrer", "a", a, pivot, "--masque", str(tmp_path / "m.png"), "--squelette", str(tmp_path / "j.txt"), str(tmp_path / "j.txt")])
    main(bib + ["enregistrer", "b", pivot, pivot])
    interne = np.load(tmp_path / "bib" / "a.interne.npy")
    assert .05 < interne.mean() < .25

    main(bib + ["maillage", "b", "a", pivot, str(tmp_path / "fin.obj"), "--divisions", "1"])
    V, F = read_mesh(tmp_path / "fin.obj")
    assert len(F) == 4 * len(read_mesh(a)[1])
    assert np.abs(np.linalg.norm(V, axis=1) - 10).max() < .15  # tous sur la sphère source

    Image.fromarray(ramp(0).astype(np.uint8)).save(tmp_path / "ca.png")
    main(bib + ["texture", "a", "b", "--carte", str(tmp_path / "ca.png"), str(tmp_path / "cb.png"), "--taille", "128", "--finesse", "2"])
    assert load(tmp_path / "cb.png").shape == (128, 128, 3)


def test_relief_garde_les_details_de_la_cible():
    n = 20
    x, y = np.meshgrid(np.arange(n, dtype=float), np.arange(n, dtype=float))
    plat = np.c_[x.ravel(), y.ravel(), np.zeros(n * n)]
    faces = np.array([t for i in range(n - 1) for j in range(n - 1) for a in [i * n + j] for t in ([a, a + 1, a + n], [a + 1, a + n + 1, a + n])])
    bosse = plat.copy()
    bosse[10 * n + 10, 2] = 1.0
    r = relief(bosse, plat, faces)
    assert r[10 * n + 10, 2] > .9 and abs(r[0, 2]) < .02
