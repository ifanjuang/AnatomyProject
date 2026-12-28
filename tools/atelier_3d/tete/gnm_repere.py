"""Recalage GNM -> repère de la tête de référence, sans modifier la morphologie ni les UV.
Le GNM brut reste archivé. Le GLB aligné réutilise exactement ses matériaux et textures.
"""
import json, os, struct
from pathlib import Path
import numpy as np


def similitude(A, B):
    """Points lignes : B ≈ A @ M + t ; rotation propre, échelle isotrope positive."""
    A, B = np.asarray(A, float), np.asarray(B, float)
    if A.shape != B.shape or A.ndim != 2 or A.shape[1] != 3 or len(A) < 4 or not np.isfinite(A).all() or not np.isfinite(B).all():
        raise ValueError('correspondances invalides')
    a, b = A-A.mean(0), B-B.mean(0)
    if np.linalg.matrix_rank(a) < 3: raise ValueError('correspondances dégénérées')
    U, d, Vt = np.linalg.svd(a.T @ b); e = np.ones(3); e[-1] = np.sign(np.linalg.det(U @ Vt))
    M = (d @ e) / np.sum(a*a) * (U @ np.diag(e) @ Vt)
    t = B.mean(0) - A.mean(0) @ M
    if np.linalg.det(M) <= 0 or not np.isfinite(M).all(): raise ValueError('similitude inadmissible')
    return M,t


def ajuste(A,B):
    """Robuste aux zones corrigées localement (nez, lèvres, yeux)."""
    A,B = np.asarray(A,float),np.asarray(B,float); k = np.ones(len(A),bool)
    for _ in range(4):
        M,t = similitude(A[k],B[k]); e = np.linalg.norm(A@M+t-B,axis=1)
        k = e <= max(np.quantile(e,.75), .002)
    M,t = similitude(A[k],B[k]); e = np.linalg.norm(A@M+t-B,axis=1)
    if np.median(e) > .025: raise ValueError('GNM et référence incompatibles : recalage refusé')
    return M,t,{'echelle':float(np.cbrt(np.linalg.det(M))),'mediane_mm':float(np.median(e)*1000),'p95_mm':float(np.quantile(e,.95)*1000),'points':int(k.sum())}


def lire_glb(p):
    b = bytearray(Path(p).read_bytes())
    magic,vers,longueur = struct.unpack_from('<III',b)
    n,typ = struct.unpack_from('<II',b,12)
    if magic != 0x46546c67 or vers!=2 or longueur!=len(b) or typ!=0x4e4f534a: raise ValueError('GLB GNM invalide')
    J = json.loads(b[20:20+n]); d0=28+n
    return b,J,d0


def attribut(b,J,d0,i):
    a=J['accessors'][i]; w=J['bufferViews'][a['bufferView']]
    if a['componentType']!=5126 or a['type']!='VEC3' or w.get('byteStride',12)!=12: raise ValueError('attribut GLB GNM inattendu')
    return np.frombuffer(b,'<f4',a['count']*3,d0+w.get('byteOffset',0)+a.get('byteOffset',0)).reshape(-1,3)


def aligne_glb(source,sortie,V,F,TU,A,B):
    """Déduit le repère initial depuis les positions réelles de la tuile peau.
    Ainsi les anciens GLB ne sont pas recalés deux fois, quelle que soit leur caméra.
    A/B : points anatomiques homologues GNM convertis / référence dans le repère studio.
    """
    b,J,d0=lire_glb(source); prims=J['meshes'][0]['primitives']
    q=next(p for p in prims if J['materials'][p['material']]['name']=='peau')
    g=attribut(b,J,d0,q['attributes']['POSITION']).astype(float)
    ref=np.asarray(V)[np.asarray(F)[np.asarray(TU)==1001]].reshape(-1,3)
    if len(ref)!=len(g): raise ValueError('GNM GLB et triangles source ne correspondent pas')
    pas=max(1,len(g)//20000); M0,t0=similitude(ref[::pas],g[::pas])
    if np.max(np.linalg.norm(ref[::pas]@M0+t0-g[::pas],axis=1)) > .0001: raise ValueError('le GLB ne correspond pas au GNM source')
    M1,t1,rapport=ajuste(A,B)
    M=np.linalg.solve(M0,M1); t=t1-t0@M
    N=M / np.cbrt(np.linalg.det(M))
    for k,i in {(k,p['attributes'][k]) for m in J['meshes'] for p in m['primitives'] for k in ('POSITION','NORMAL')}:
        x=attribut(b,J,d0,i); x[:]=x.astype(float) @ (M if k=='POSITION' else N) + (t if k=='POSITION' else 0)
        if k=='POSITION': J['accessors'][i].update(min=x.min(0).tolist(),max=x.max(0).tolist())
    j=json.dumps(J,separators=(',',':')).encode(); j+=b' '*(-len(j)%4)
    bin_=bytes(b[d0:]); dest=Path(sortie); tmp=dest.with_suffix('.tmp.glb')
    tmp.write_bytes(struct.pack('<III',0x46546c67,2,28+len(j)+len(bin_))+struct.pack('<II',len(j),0x4e4f534a)+j+struct.pack('<II',len(bin_),0x004e4942)+bin_); os.replace(tmp,dest)
    return rapport


def prepare(R,cam):
    """Cache aligné, recalcul CPU seulement si référence ou source change."""
    from studio_serveur import repere
    from chemins import donnee
    from gnm_flame import convertir,CORR
    from flame_outils import idx
    R=Path(R); cam=Path(cam); D=R/'gnm'; P=D/'gnm.glb'; G=D/'gnm.npz'; S=D/'gnm_aligne.glb'; J=D/'gnm_aligne.json'
    U=donnee('gnm_udim.npz')
    fichiers=[P,G,cam,CORR,U,Path(__file__)]
    cle={p.name:[p.stat().st_size,p.stat().st_mtime_ns] for p in fichiers}
    try:
        if S.is_file() and json.loads(J.read_text(encoding='utf-8'))['sources']==cle: return S
    except (OSError,ValueError,KeyError): pass
    with np.load(G) as g, np.load(CORR) as c, np.load(U) as u, np.load(cam) as d:
        V=g['vertices'][0].astype(float); F=g['triangles']; TU=u['tuiles']
        X=d['Xc'].astype(float); o,Q=repere(X); B=(X-o)@Q
        A=convertir(V,c); k=np.asarray(idx('face'),int)
        rapport=aligne_glb(P,S,V,F,TU,A[k],B[k])
    J.write_text(json.dumps({'sources':cle,'repere':'tête studio, mètres, x droite y haut z avant','alignement':rapport},indent=2),encoding='utf-8')
    return S
