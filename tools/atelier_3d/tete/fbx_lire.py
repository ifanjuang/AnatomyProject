"""Lecteur minimal de FBX binaire, pour le gabarit MetaHuman fourni par l'utilisateur : maillage, UV, pose de liaison."""
import struct, zlib
from pathlib import Path

import numpy as np

SIMPLES = {'C': '?', 'B': 'B', 'Y': 'h', 'I': 'i', 'F': 'f', 'D': 'd', 'L': 'q'}
TABLEAUX = {'f': '<f4', 'd': '<f8', 'l': '<i8', 'i': '<i4', 'b': '?', 'c': 'u1'}


def arbre(chemin):
    """noeuds (nom, proprietes, enfants) du fichier"""
    b = Path(chemin).read_bytes()
    if b[:18] != b'Kaydara FBX Binary': raise ValueError(f'{Path(chemin).name} : FBX binaire attendu (pas ASCII)')
    h = struct.Struct('<QQQB' if struct.unpack_from('<I', b, 23)[0] >= 7500 else '<IIIB')

    def noeud(o):
        fin, n, _, ln = h.unpack_from(b, o); o += h.size
        if not fin: return None, o
        nom = b[o:o + ln].decode(); o += ln; props = []
        for _ in range(n):
            t = chr(b[o]); o += 1
            if t in SIMPLES: props.append(struct.unpack_from('<' + SIMPLES[t], b, o)[0]); o += struct.calcsize(SIMPLES[t])
            elif t in 'SR':
                long = struct.unpack_from('<I', b, o)[0]; o += 4; props.append(b[o:o + long]); o += long
            else:
                nb, code, long = struct.unpack_from('<III', b, o); o += 12; d = b[o:o + long]; o += long
                props.append(np.frombuffer(zlib.decompress(d) if code else d, TABLEAUX[t], nb))
        enfants = []
        while o < fin:
            e, o = noeud(o)
            if e is None: break
            enfants.append(e)
        return (nom, props, enfants), fin

    racines, o = [], 27
    while o + h.size <= len(b):
        e, o = noeud(o)
        if e is None: break
        racines.append(e)
    return racines


def enfants(n, nom): return [c for c in n[2] if c[0] == nom]


def un(n, nom):
    e = enfants(n, nom)
    if not e: raise ValueError(f'FBX : « {nom} » absent')
    return e[0]


def texte(n): return n[1][1].split(b'\0')[0].decode(errors='replace')


def lire(chemin):
    """V (cm, repere du fichier), F triangles, UV par coin, articulations {nom : position de liaison}"""
    objets = next((n for n in arbre(chemin) if n[0] == 'Objects'), None)
    geos = [g for g in enfants(objets, 'Geometry') if g[1][-1] == b'Mesh'] if objets else []
    if len(geos) != 1: raise ValueError(f'{Path(chemin).name} : un seul maillage attendu, {len(geos)} trouvé(s)')
    g = geos[0]; V = un(g, 'Vertices')[1][0].reshape(-1, 3).astype(float); P = un(g, 'PolygonVertexIndex')[1][0].astype(np.int64)
    fins = np.flatnonzero(P < 0)
    if not len(fins) or (np.diff(np.r_[-1, fins]) != 3).any(): raise ValueError(f'{Path(chemin).name} : maillage triangulé attendu (export FBX d’Unreal)')
    F = np.where(P < 0, -P - 1, P).reshape(-1, 3)
    u = un(g, 'LayerElementUV'); uv = un(u, 'UV')[1][0].reshape(-1, 2).astype(float)
    iuv = un(u, 'UVIndex')[1][0] if enfants(u, 'UVIndex') else np.arange(len(P))
    noms = {n[1][0]: texte(n) for n in enfants(objets, 'Model')}; J = {}
    for pose in enfants(objets, 'Pose'):
        for p in enfants(pose, 'PoseNode'):
            i = un(p, 'Node')[1][0]
            if i in noms: J[noms[i]] = un(p, 'Matrix')[1][0].reshape(4, 4)[3, :3].astype(float)
    return {'V': V, 'F': F, 'UV': uv[iuv].reshape(-1, 3, 2), 'articulations': J}
