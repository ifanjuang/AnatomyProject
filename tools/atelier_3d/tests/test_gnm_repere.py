"""Tests CPU synthétiques : GNM, tête de référence et GLB sans modification des UV."""
import json, struct, sys
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tete'))
from gnm_repere import aligne_glb, ajuste, attribut, lire_glb


def test_recalage_gnm_similitude():
    rng=np.random.default_rng(42); A=rng.normal(size=(80,3))*.035
    R=np.array([[0,1,0],[-1,0,0],[0,0,1.]])
    B=A@(1.2*R)+[.1,-.03,.4]; B[-10:]+=.1
    M,t,rapport=ajuste(A,B)
    np.testing.assert_allclose(M,1.2*R,atol=1e-10)
    np.testing.assert_allclose(t,[.1,-.03,.4],atol=1e-10)
    assert np.linalg.det(M)>0 and abs(rapport['echelle']-1.2)<1e-10


def test_glb_gnm_aligne_sans_recuire(tmp_path):
    V=np.array([[0,0,0],[.04,0,0],[0,.05,0],[0,0,.06],[.01,.02,.03]])
    F=np.array([[0,1,2],[0,2,3],[0,3,1],[1,2,3],[1,3,4]])
    TU=np.full(len(F),1001)
    Q=np.array([[0,0,1],[0,1,0],[-1,0,0.]])
    P=(V[F].reshape(-1,3)@Q+[.2,.3,.4]).astype('<f4')
    N=np.tile([0,1,0],(len(P),1)).astype('<f4')
    UV=np.arange(len(P)*2,dtype='<f4').reshape(-1,2)
    chunks=[P.tobytes(),N.tobytes(),UV.tobytes()]
    J={'asset':{'version':'2.0'},'meshes':[{'primitives':[{'attributes':{'POSITION':0,'NORMAL':1,'TEXCOORD_0':2},'material':0}]}], 'materials':[{'name':'peau'}], 'bufferViews':[{'buffer':0,'byteOffset':sum(map(len,chunks[:i])),'byteLength':len(x)} for i,x in enumerate(chunks)],'accessors':[{'bufferView':i,'componentType':5126,'count':len(P),'type':'VEC3' if i<2 else 'VEC2'} for i in range(3)]}
    payload=json.dumps(J).encode(); payload+=b' '*(-len(payload)%4); bin_=b''.join(chunks)
    src=tmp_path/'raw.glb'; out=tmp_path/'aligned.glb'
    src.write_bytes(struct.pack('<III',0x46546c67,2,28+len(payload)+len(bin_))+struct.pack('<II',len(payload),0x4e4f534a)+payload+struct.pack('<II',len(bin_),0x004e4942)+bin_)
    before=src.read_bytes()
    M=np.diag([1.2,1.2,1.2]); t=np.array([.01,.02,.03])
    aligne_glb(src,out,V,F,TU,V,V@M+t)
    b,j,d0=lire_glb(out); np.testing.assert_allclose(attribut(b,j,d0,0),V[F].reshape(-1,3)@M+t,atol=1e-6)
    np.testing.assert_allclose(attribut(b,j,d0,1),N,atol=1e-6)
    assert bytes(b[d0+sum(map(len,chunks[:2])):])==chunks[2] and src.read_bytes()==before
