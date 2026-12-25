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
from scipy import sparse
from scipy.sparse.linalg import splu

import texture_transfer
from daz_morph import fade, nearest, place, read_mesh, write_obj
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


def enregistrer(bib, nom, topologie, pivot, paires=None):
    """colle la topologie sur le pivot et l'ajoute à la bibliothèque ; rend les mesures de qualité."""
    V, F = read_mesh(topologie)
    P, G = read_mesh(pivot)
    colle = place(V, P, paires, (F, G))[0]
    diagonale = np.linalg.norm(np.ptp(colle, axis=0))
    d, e = ecarts(colle[np.unique(F)], P, G), etirement(V, colle, F)  # sommets sans face ignorés
    rapport = dict(nom=nom, sommets=len(V), ecart_median=float(np.median(d) / diagonale),
                   ecart_95=float(np.quantile(d, .95) / diagonale),
                   etirement_5=float(np.quantile(e, .05)), etirement_95=float(np.quantile(e, .95)))
    bib.mkdir(parents=True, exist_ok=True)
    write_obj(topologie, colle, bib / f"{nom}.obj")  # n'écrase pas une topologie déjà enregistrée
    (bib / f"{nom}.json").write_text(json.dumps(rapport, indent=1), encoding="utf-8")
    return rapport


def chemin(bib, nom):
    p = bib / f"{nom}.obj"
    if not p.is_file():
        connus = ", ".join(sorted(q.stem for q in bib.glob("*.obj"))) or "aucune"
        raise SystemExit(f"topologie « {nom} » non enregistrée (enregistrées : {connus})")
    return p


def convertir_maillage(bib, de, vers, forme, sortie, distance=0.02):
    """reporte la forme (topologie `de`) sur la topologie `vers` ; rend la part des sommets couverts."""
    A, F = read_mesh(chemin(bib, de))
    B, G = read_mesh(chemin(bib, vers))
    S, H = read_mesh(forme)
    if len(S) != len(A) or not {tuple(f) for f in F} <= {tuple(f) for f in H}:  # forme complète admise
        raise SystemExit(f"{Path(forme).name} : pas la topologie « {de} » ({len(S)} sommets, {len(A)} attendus)")
    echelle, R, decalage = similarity(S, A)
    deplacement = echelle * S @ R + decalage - A  # forme ramenée dans le repère du pivot
    d, bary, face = nearest(A[F], B, vertex_normals(B, G))
    poids = np.nan_to_num(fade(d, distance * np.linalg.norm(np.ptp(B, axis=0))))
    if not (poids > 0).any():
        raise SystemExit(f"« {de} » et « {vers} » ne se recouvrent pas")
    voulu = (bary[..., None] * deplacement[F[face]]).sum(1)
    # les sommets sans vis-à-vis suivent leurs voisins (déplacement harmonique)
    systeme = (sparse.diags(poids + 1e-9) + .05 * laplacian(G, len(B))).tocsc()
    D = splu(systeme).solve(poids[:, None] * voulu)
    D = poids[:, None] * voulu + (1 - poids[:, None]) * D
    write_obj(chemin(bib, vers), (B + D - decalage) @ R.T / echelle, sortie)
    return float((poids > .5).mean())


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bibliotheque", type=Path, default=Path(os.environ.get("ATELIER_RACINE", ".")) / "topologies")
    sous = ap.add_subparsers(dest="action", required=True)
    e = sous.add_parser("enregistrer")
    for n in ("nom", "topologie", "pivot"):
        e.add_argument(n)
    e.add_argument("--paires")
    t = sous.add_parser("texture")
    t.add_argument("de")
    t.add_argument("vers")
    m = sous.add_parser("maillage")
    for n in ("de", "vers", "forme", "sortie"):
        m.add_argument(n)
    m.add_argument("--distance", type=float, default=0.02)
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
        print(json.dumps(enregistrer(bib, a.nom, a.topologie, a.pivot, paires), ensure_ascii=False))
    elif a.action == "texture":
        texture_transfer.main([str(chemin(bib, a.de)), str(chemin(bib, a.vers)), *reste])
    elif a.action == "maillage":
        couverts = convertir_maillage(bib, a.de, a.vers, a.forme, a.sortie, a.distance)
        print(json.dumps(dict(couverts=round(couverts, 3))))
    else:
        for p in sorted(bib.glob("*.json")):
            print(p.read_text(encoding="utf-8").replace("\n", ""))


if __name__ == "__main__":
    main()
