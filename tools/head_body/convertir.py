"""Convertit textures et maillages d'une topologie à une autre (FLAME, Genesis, MHR, Anny, SMPL, MANO...).

usage : convertir.py enregistrer <nom> <topologie.obj> <pivot.obj> [--paires paires.txt]
        convertir.py pivot <gnm_body.npz | gnm_head.npz> <pivot.obj>
        convertir.py texture <de> <vers> --carte entrée sortie.png [fond] [--normale ...] [options de texture_transfer]
        convertir.py maillage <de> <vers> <forme.obj> <sortie.obj>
        convertir.py liste

Chaque topologie est enregistrée une seule fois : elle est collée sur un même maillage pivot (GNM de
préférence), sommets et UV inchangés. Deux topologies enregistrées se convertissent ensuite sans repères.
paires.txt : « sommet_topologie sommet_pivot », au moins quatre, dix ou plus conseillées.
maillage : forme.obj est dans la topologie <de> (mêmes sommets), dans n'importe quel repère ; la sortie est
dans la topologie <vers>, dans le repère de forme.obj.

La bibliothèque (--bibliotheque, par défaut $ATELIER_RACINE/topologies) contient des dérivés des modèles :
elle reste sur le poste, ne rien en ajouter au dépôt.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import sparse
from scipy.sparse.linalg import splu

import texture_transfer
from daz_morph import fade, fit, nearest, place, read_mesh, write_obj
from neck_join import laplacian, similarity, vertex_normals


def ecarts(points, sommets, faces):
    """distance de chaque point à la surface (sans condition d'orientation)."""
    return nearest(sommets[faces], points, np.zeros((len(points), 3)), cosine=-1)[0]


def etirement(avant, apres, faces):
    """rapport des longueurs d'arêtes après / avant, l'échelle moyenne retirée : 1 = pas de distorsion."""
    a = np.concatenate([faces[:, [k, (k + 1) % 3]] for k in range(3)])
    l0, l1 = (np.linalg.norm(v[a[:, 0]] - v[a[:, 1]], axis=1) for v in (avant, apres))
    r = l1[l0 > 0] / l0[l0 > 0]
    return r / max(np.median(r), 1e-12)


def pivot_gnm(npz, sortie):
    """OBJ de la peau d'un modèle GNM (.npz), tous les sommets gardés.

    Yeux, dents et langue sont écartés : leurs UV recouvrent celles de la peau. Le fichier est lu avec pickle :
    n'utiliser que le modèle officiel, après contrôle de son empreinte.
    """
    z = np.load(npz, allow_pickle=True)
    V, T, UV = z["template_vertex_positions"], z["triangles"], z["triangle_uvs"]
    peau = z["vertex_groups"][[str(n) for n in z["vertex_group_names"]].index("skin")] > .5
    garde = peau[T].all(1)
    lignes = [f"v {x:.9g} {y:.9g} {w:.9g}" for x, y, w in V]
    lignes += [f"vt {u:.9g} {v:.9g}" for u, v in UV[garde].reshape(-1, 2)]
    lignes += [f"f {a + 1}/{3 * i + 1} {b + 1}/{3 * i + 2} {c + 1}/{3 * i + 3}" for i, (a, b, c) in enumerate(T[garde])]
    with Path(sortie).open("x", encoding="utf-8") as f:
        f.write("\n".join(lignes) + "\n")


def faces_internes(topologie, masque):
    """triangles dont le centre tombe sur du noir dans le masque peint sur les UV de la topologie."""
    uv = read_mesh(topologie, uv=True)[2].mean(1) % 1
    image = np.asarray(Image.open(masque).convert("L"))
    h, w = image.shape
    return image[((1 - uv[:, 1]) * (h - 1)).astype(int), (uv[:, 0] * (w - 1)).astype(int)] < 128


def suivre(deplacement, faces, libres):
    """les sommets `libres` prennent un déplacement lisse, tiré de celui de leurs voisins."""
    tenus = sparse.diags((~libres) * 1e3 + 1e-9)
    lisse = splu((tenus + laplacian(faces, len(libres))).tocsc()).solve(tenus @ deplacement)
    return np.where(libres[:, None], lisse, deplacement)


def relief(origine, colle, faces):
    """details fins de la topologie que le collage sur le pivot efface : partie rapide de (origine - colle)."""
    s, R, t = similarity(origine, colle)
    d = s * origine @ R + t - colle
    return d - splu((sparse.identity(len(d)) + 10 * laplacian(faces, len(d))).tocsc()).solve(d)


def seulement(faces, interne, n):
    """sommets qui n'appartiennent qu'à des faces internes."""
    libres = np.zeros(n, bool)
    libres[faces[interne]] = True
    libres[faces[~interne]] = False
    return libres


def squelette(topologie, pivot):
    """articulations de même nom dans les deux fichiers « nom x y z »."""
    a, b = ({t[0]: [float(v) for v in t[1:4]] for t in (ligne.split() for ligne in Path(f).read_text(encoding="utf-8-sig").splitlines()) if t}
            for f in (topologie, pivot))
    communs = sorted(a.keys() & b.keys())
    if len(communs) < 4:
        raise SystemExit("moins de quatre articulations de même nom dans les deux fichiers")
    return np.array([a[n] for n in communs]), np.array([b[n] for n in communs])


def enregistrer(bib, nom, topologie, pivot, paires=None, points=None, masque=None):
    """colle la topologie sur le pivot et l'ajoute à la bibliothèque ; rend les mesures de qualité."""
    V, F = read_mesh(topologie)
    P, G = read_mesh(pivot)
    interne = faces_internes(topologie, masque) if masque else np.zeros(len(F), bool)
    peau = F[~interne]  # seules ces faces cherchent le pivot
    pose = place(V, P, paires, points=points)[0]
    colle = fit(pose, peau, P, G, paires)
    if interne.any():
        colle = pose + suivre(colle - pose, F, seulement(F, interne, len(V)))
    diagonale = np.linalg.norm(np.ptp(colle, axis=0))
    d, e = ecarts(colle[np.unique(peau)], P, G), etirement(V, colle, peau)  # sommets sans face ignorés
    rapport = dict(nom=nom, sommets=len(V), ecart_median=float(np.median(d) / diagonale),
                   ecart_95=float(np.quantile(d, .95) / diagonale),
                   etirement_5=float(np.quantile(e, .05)), etirement_95=float(np.quantile(e, .95)))
    bib.mkdir(parents=True, exist_ok=True)
    write_obj(topologie, colle, bib / f"{nom}.obj")  # n'écrase pas une topologie déjà enregistrée
    np.save(bib / f"{nom}.relief.npy", relief(V, colle, F))
    if interne.any():
        np.save(bib / f"{nom}.interne.npy", interne)
    else:
        (bib / f"{nom}.interne.npy").unlink(missing_ok=True)
    (bib / f"{nom}.json").write_text(json.dumps(rapport, indent=1), encoding="utf-8")
    return rapport


def chemin(bib, nom):
    p = bib / f"{nom}.obj"
    if not p.is_file():
        connus = ", ".join(sorted(q.stem for q in bib.glob("*.obj"))) or "aucune"
        raise SystemExit(f"topologie « {nom} » non enregistrée (enregistrées : {connus})")
    return p


def diviser(V, F, UV, materiaux, interne):
    """coupe chaque triangle en quatre au milieu des arêtes ; les nouveaux sommets suivent les anciens."""
    aretes = np.sort(F[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), 1)
    uniques, place_ = np.unique(aretes, axis=0, return_inverse=True)
    coins = np.c_[F, len(V) + place_.reshape(-1, 3)]
    choix = [[0, 3, 5], [3, 1, 4], [5, 4, 2], [3, 4, 5]]
    UV = np.concatenate([UV, (UV + np.roll(UV, -1, 1)) / 2], 1)[:, choix].reshape(-1, 3, 2)
    return (np.r_[V, V[uniques].mean(1)], coins[:, choix].reshape(-1, 3), UV,
            np.repeat(materiaux, 4), np.repeat(interne, 4))


def ecrire(sortie, V, F, UV, materiaux):
    lignes = [f"v {x:.9g} {y:.9g} {z:.9g}" for x, y, z in V] + [f"vt {u:.9g} {v:.9g}" for u, v in UV.reshape(-1, 2)]
    courant = ""
    for i, ((a, b, c), m) in enumerate(zip(F, materiaux)):
        if m != courant:
            courant = m
            lignes.append(f"usemtl {m}")
        lignes.append(f"f {a + 1}/{3 * i + 1} {b + 1}/{3 * i + 2} {c + 1}/{3 * i + 3}")
    with Path(sortie).open("x", encoding="utf-8") as f:
        f.write("\n".join(lignes) + "\n")


def internes(bib, nom, n):
    f = bib / f"{nom}.interne.npy"
    return np.load(f) if f.is_file() else np.zeros(n, bool)


def convertir_maillage(bib, de, vers, forme, sortie, distance=0.02, divisions=0, avec_relief=False):
    """reporte la forme (topologie `de`) sur la topologie `vers` ; rend la part des sommets couverts."""
    A, F = read_mesh(chemin(bib, de))
    B, G = read_mesh(chemin(bib, vers))
    S, H = read_mesh(forme)
    if len(S) != len(A) or not {tuple(f) for f in F} <= {tuple(f) for f in H}:  # forme complète admise
        raise SystemExit(f"{Path(forme).name} : pas la topologie « {de} » ({len(S)} sommets, {len(A)} attendus)")
    echelle, R, decalage = similarity(S, A)
    interne_vers, anciens = internes(bib, vers, len(G)), len(B)
    if divisions:
        UV, materiaux = read_mesh(chemin(bib, vers), uv=True)[2:]  # il faut des UV pour réécrire la cible
        for _ in range(divisions):
            B, G, UV, materiaux, interne_vers = diviser(B, G, UV, materiaux, interne_vers)
    deplacement = echelle * S @ R + decalage - A  # forme ramenée dans le repère du pivot
    peau = F[~internes(bib, de, len(F))]
    d, bary, face = nearest(A[peau], B, vertex_normals(B, G))
    poids = np.nan_to_num(fade(d, distance * np.linalg.norm(np.ptp(B, axis=0))))
    poids[seulement(G, interne_vers, len(B))] = 0  # cavités : elles suivent leurs voisins
    if not (poids > 0).any():
        raise SystemExit(f"« {de} » et « {vers} » ne se recouvrent pas")
    voulu = (bary[..., None] * deplacement[peau[face]]).sum(1)
    if divisions:  # les sommets ajoutés se posent sur la surface source, pas sur la corde des anciens
        neufs = (np.arange(len(B)) >= anciens) & (poids > .5)
        B = np.where(neufs[:, None], (bary[..., None] * A[peau[face]]).sum(1), B)
    # les sommets sans vis-à-vis suivent leurs voisins (déplacement harmonique)
    systeme = (sparse.diags(poids + 1e-9) + .05 * laplacian(G, len(B))).tocsc()
    D = splu(systeme).solve(poids[:, None] * voulu)
    D = poids[:, None] * voulu + (1 - poids[:, None]) * D
    if avec_relief:
        f = bib / f"{vers}.relief.npy"
        if divisions or not f.is_file():
            raise SystemExit("--relief : sans --divisions, et la cible doit être réenregistrée si son relief manque")
        D = D + np.load(f)
    resultat = (B + D - decalage) @ R.T / echelle
    if divisions:
        ecrire(sortie, resultat, G, UV, materiaux)
    else:
        write_obj(chemin(bib, vers), resultat, sortie)
    return float((poids > .5).mean())


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bibliotheque", type=Path, default=Path(os.environ.get("ATELIER_RACINE", ".")) / "topologies")
    sous = ap.add_subparsers(dest="action", required=True)
    e = sous.add_parser("enregistrer")
    for n in ("nom", "topologie", "pivot"):
        e.add_argument(n)
    e.add_argument("--paires")
    e.add_argument("--squelette", nargs=2, metavar=("TOPOLOGIE", "PIVOT"), help="articulations « nom x y z », appariées par nom")
    e.add_argument("--masque", help="image peinte sur les UV : noir = face interne (orbites, bouche) à écarter")
    t = sous.add_parser("texture")
    t.add_argument("de")
    t.add_argument("vers")
    m = sous.add_parser("maillage")
    for n in ("de", "vers", "forme", "sortie"):
        m.add_argument(n)
    m.add_argument("--distance", type=float, default=0.02)
    m.add_argument("--divisions", type=int, default=0, choices=(0, 1, 2), help="subdivise la cible : 4 fois plus de triangles par niveau")
    m.add_argument("--relief", action="store_true", help="garde les détails fins propres à la cible")
    sous.add_parser("liste")
    g = sous.add_parser("pivot")
    g.add_argument("npz")
    g.add_argument("sortie")
    a, reste = ap.parse_known_args(argv)
    if reste and a.action != "texture":
        ap.error(f"arguments inconnus : {' '.join(reste)}")
    bib = a.bibliotheque
    if a.action == "pivot":
        pivot_gnm(a.npz, a.sortie)
    elif a.action == "enregistrer":
        paires = np.loadtxt(a.paires, dtype=int, ndmin=2) if a.paires else None
        points = squelette(*a.squelette) if a.squelette else None
        print(json.dumps(enregistrer(bib, a.nom, a.topologie, a.pivot, paires, points, a.masque), ensure_ascii=False))
    elif a.action == "texture":
        exclus = bib / f"{a.de}.interne.npy"
        if exclus.is_file():
            reste += ["--exclure-source", str(exclus)]
        texture_transfer.main([str(chemin(bib, a.de)), str(chemin(bib, a.vers)), *reste])
    elif a.action == "maillage":
        couverts = convertir_maillage(bib, a.de, a.vers, a.forme, a.sortie, a.distance, a.divisions, a.relief)
        print(json.dumps(dict(couverts=round(couverts, 3))))
    else:
        for p in sorted(bib.glob("*.json")):
            print(p.read_text(encoding="utf-8").replace("\n", ""))


if __name__ == "__main__":
    main()
