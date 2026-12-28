"""Expressions GNM traduites en controles MetaHuman. usage (python avec numpy et scipy) : expressions_mh.py <dossier tete>
Entree : studio/expressions_gnm.npz de la tete. Sortie : studio/expressions_metahuman.json {expression: {controle: valeur 0-1}, mesures}.
Le rig (SKM_Face.dna) est lu dans Unreal deja installe, rien d'Epic n'est copie. Methode, ecrite d'apres l'idee de Bankai-Facial-Bridge
(sans son code) : la reponse de chaque controle donne les reperes (bord des levres = machoire, bord des paupieres = clignement), un collage
souple relie les deux visages, puis : machoire lue sur les dents du bas, paupieres reglees au taux d'ouverture, le reste en moindres carres
bornes 0-1. Le regard et la langue ne sont pas traduits. Le rig est celui du visage type, pas celui de la personne."""
import json, struct, sys, time
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
from scipy import sparse; from scipy.optimize import lsq_linear; from scipy.spatial import cKDTree; from scipy.spatial.transform import Rotation as Ro
PEAU, DENTS = 'head_lod0_mesh', 'teeth_lod0_mesh'


class Dna:
    """lecteur du format DNA (binaire, gros-boutiste)"""
    def __init__(s,f):
        s.b=open(f,'rb').read(); assert s.b[:3]==b'DNA'; s.p=3; s.v=(s.u16(),s.u16()); s.t={}
        for _ in range(s.u32()):
            i=s.b[s.p:s.p+4].decode(); s.p+=4; ve=(s.u16(),s.u16()); s.t[i,ve]=(s.u32(),s.u32())
    def u16(s): x=struct.unpack_from('>H',s.b,s.p)[0]; s.p+=2; return x
    def u32(s): x=struct.unpack_from('>I',s.b,s.p)[0]; s.p+=4; return x
    def a(s,t): n=s.u32(); d=np.dtype('>'+t); x=np.frombuffer(s.b,d,n,s.p).astype(d.newbyteorder('=')); s.p+=n*d.itemsize; return x
    def s_(s): n=s.u32(); x=s.b[s.p:s.p+n].decode(); s.p+=n; return x
    def L(s,f): return [f() for _ in range(s.u32())]
    def v3(s): return np.stack([s.a('f4') for _ in 'xyz'],1)
    def lod(s): return s.a('u2'),s.L(lambda:s.a('u2'))
    def va(s,i): s.p=next(o for (k,_),(o,n) in s.t.items() if k==i)
    def defn(s):
        s.va('defn'); r={'lods':[s.lod() for _ in range(4)]}
        for k in('gui','raw','joints','bs','maps','meshes'): r[k]=s.L(s.s_)
        r['meshbs']=(s.a('u2'),s.a('u2')); r['parent']=s.a('u2'); r['T']=s.v3(); r['R']=s.v3(); return r
    def cond(s): return dict(i=s.a('u2'),o=s.a('u2'),f=s.a('f4'),t=s.a('f4'),s=s.a('f4'),c=s.a('f4'))
    def bhvr(s):
        s.va('bhvr'); r={'psdn':s.u16(),'cond':s.cond(),'psd':(s.a('u2'),s.a('u2'),s.a('f4')),'rows':s.u16(),'cols':s.u16()}
        r['groups']=s.L(lambda:dict(lods=s.a('u2'),i=s.a('u2'),o=s.a('u2'),v=s.a('f4'),j=s.a('u2'))); r['bs']=(s.a('u2'),s.a('u2'),s.a('u2')); return r
    def mesh(s):
        n=s.u32(); q=s.p; r=dict(V=s.v3(),uv=np.stack([s.a('f4'),s.a('f4')],1),N=s.v3(),lay=(s.a('u4'),s.a('u4'),s.a('u4')),F=s.L(lambda:s.a('u4')),inf=s.u16())
        r['W']=s.L(lambda:(s.a('f4'),s.a('u2'))); r['bs']=s.L(lambda:dict(d=s.v3(),i=s.a('u4'),c=s.u16())); r['reste']=q+n-s.p; s.p=q+n; return r
    def geom(s): s.va('geom'); return s.L(s.mesh)


class Rig:
    """controles -> correctifs -> os -> points. cm, y en haut, z devant"""
    def __init__(s, f):
        d=Dna(f); r=d.defn(); b=d.bhvr(); G=d.geom(); s.raw=r['raw']; s.nj=len(r['joints']); s.par=r['parent'].astype(int); s.joints=r['joints']
        s.cols=1+max([b['cols']-1,int(b['psd'][0].max()),int(b['psd'][1].max())]+[int(g['i'].max()) for g in b['groups'] if len(g['i'])]); s.J=np.zeros((b['rows'],s.cols),np.float32)
        for g in b['groups']:
            if len(g['v']): s.J[np.ix_(g['o'],g['i'])]=g['v'].reshape(len(g['o']),len(g['i']))
        s.psd=b['psd']; s.T0=r['T']; s.R0=Ro.from_euler('xyz',r['R'],degrees=True); s.M=dict(zip(r['meshes'],G)); s.W0=s.monde(np.zeros(s.J.shape[0])); s.inv=np.linalg.inv(s.W0)
    def monde(s,x):
        x=x.reshape(-1,9); L=np.tile(np.eye(4),(s.nj,1,1)); L[:,:3,:3]=(s.R0*Ro.from_euler('xyz',x[:,3:6],degrees=True)).as_matrix()*(1+x[:,None,6:9]); L[:,:3,3]=s.T0+x[:,:3]; W=np.zeros_like(L)
        for j,p in enumerate(s.par): W[j]=L[j] if p==j else W[p]@L[j]
        return W
    def os(s,c):
        x=np.zeros(s.cols); x[:len(c)]=np.clip(c,0,1); R,C,v=s.psd; n=R.max()+1; p=np.ones(n); vu=np.zeros(n,bool); np.multiply.at(p,R,np.clip(x[np.minimum(C,s.cols-1)]*(C<s.cols),0,1)*v); vu[R]=1; k=np.flatnonzero(vu); x[k]=np.clip(p[k],0,1); return s.J@x
    def skin(s,nom):
        m=s.M[nom]; n=max(len(w) for w,_ in m['W']); w=np.zeros((len(m['W']),n)); j=np.zeros((len(m['W']),n),int)
        for i,(a,b) in enumerate(m['W']): w[i,:len(a)]=a; j[i,:len(b)]=b
        return m['V'].astype(float),w,j
    def points(s,nom,c):
        if not hasattr(s,'S'): s.S={}
        if nom not in s.S: s.S[nom]=s.skin(nom)
        V,w,j=s.S[nom]; A=s.monde(s.os(c))@s.inv; Vh=np.c_[V,np.ones(len(V))]; return np.einsum('ij,ijkl,il->ik',w,A[j],Vh)[:,:3]


def marges(P,D,c,n=7,rx=2.2):
    """bords des paupieres lus sur le clignement : en haut ce qui descend le plus, en bas ce que le haut vient toucher"""
    r=np.linalg.norm(D,axis=1); d=P-c; pres=(np.abs(d[:,0])<rx)&(np.abs(d[:,1])<1.6)&(d[:,2]>0); top=r>.55*r[pres].max(); out=[]
    x=P[pres&top][:,0]; a,b=np.quantile(x,.12),np.quantile(x,.88)
    for q in np.linspace(a,b,n):
        w=np.flatnonzero(pres&top&(np.abs(P[:,0]-q)<.25));
        if not len(w): continue
        s=w[(P[w]+D[w])[:,1].argsort()[:6]]; u=s[P[s,2].argmax()]; f=P[u]+D[u]; k=np.flatnonzero(pres&(r<.35*r[pres].max())&(P[:,1]<P[u,1])); v=k[np.linalg.norm(P[k]-f,axis=1).argmin()]; out.append((int(u),int(v)))
    return out


def normales(V, F):
    n = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]); N = np.stack([np.bincount(F.ravel(), np.repeat(n[:, k], 3), len(V)) for k in range(3)], 1)
    N /= np.maximum(np.linalg.norm(N, axis=1), 1e-12)[:, None]; return N * np.sign((N * (V - V.mean(0))).sum())


def semblable(A, B):
    a, b = A.mean(0), B.mean(0); U, S, Vt = np.linalg.svd((B - b).T @ (A - a)); D = np.diag([1, 1, np.linalg.det(U @ Vt)]); Q = U @ D @ Vt; s = (S * np.diag(D)).sum() / ((A - a) ** 2).sum(); return s, Q, b - s * Q @ a


class Pont:
    """visage MetaHuman relie au visage GNM. clins : expression GNM du clignement gauche, puis droit"""
    def __init__(p, dna, gnm, clins):
        from scipy.sparse.linalg import splu
        r = p.rig = Rig(dna); p.noms = [x.split('.')[-1] for x in r.raw if x.startswith('CTRL_expressions')]; n0 = len(p.noms); p.V = V = r.M[PEAU]['V'].astype(float); TV = r.M[DENTS]['V'].astype(float); H, T = np.zeros((n0, *V.shape)), np.zeros((n0, *TV.shape))
        for i in range(n0): c = np.zeros(n0); c[i] = 1; H[i] = r.points(PEAU, c) - V; T[i] = r.points(DENTS, c) - TV
        p.H = H; R = p.R = lambda k: np.linalg.norm(H[p.noms.index(k)], axis=1); m = r.M[PEAU]; F = np.array([[f[0], f[i], f[i + 1]] for f in (m['lay'][0][q] for q in m['F']) for i in range(1, len(f) - 1)]).astype(int); NV = normales(V, F)
        a = np.load(gnm); g = a['vertex_group_names'].tolist(); W = a['vertex_groups'] > .5; Z = lambda k: np.flatnonzero(W[g.index(k)]); G = p.G = a['template_vertex_positions'].astype(float) * 100; FG = a['triangles'].astype(int); p.B = a['expression_basis'].astype(float) * 100; NG = normales(G, FG)
        ext = W[g.index('skin_exterior')]; Gx = np.where(ext[:, None], G, 1e3); cM = [r.M[f'eye{c}_lod0_mesh']['V'].mean(0) for c in ('Left', 'Right')]; cG = [G[Z(c + '_eye')].mean(0) for c in ('left', 'right')]
        jo = R('jawOpen'); dv = (NV[:, 2] > -.2) & (V[:, 2] > 8); lo, up = np.flatnonzero(dv & (jo > 1.6)), np.flatnonzero(dv & (jo < .5)); d, i = cKDTree(V[lo]).query(V[up]); k = d < .35; cu, cl = up[k], lo[i[k]]      # couture : ce qui suit la machoire contre ce qui reste
        uG, lG = Z('upper_lip'), Z('lower_lip'); d, i = cKDTree(G[lG]).query(G[uG]); k = d < np.quantile(d, .5); gu, gl = uG[k], lG[i[k]]; tous = np.r_[uG, lG]
        coin = [int((R('mouthCornerPull' + c) * (abs(V[:, 1] - V[cu][:, 1].mean()) < 1.2)).argmax()) for c in 'LR']; cg = [tous[G[tous][:, 0].argmax()], tous[G[tous][:, 0].argmin()]]; pM, pG = list(coin), list(cg); p.paup = []
        def station(P, ids, a_, b_, f): x = P[a_, 0] + (P[b_, 0] - P[a_, 0]) * f; q = ids[np.argsort(abs(P[ids, 0] - x))[:8]]; return q[P[q, 2].argmax()]
        for f in (.3, .5, .7):
            for A, B_ in ((cu, gu), (cl, gl)): pM.append(station(V, A, coin[1], coin[0], f)); pG.append(station(G, B_, cg[1], cg[0], f))
        for e, c in enumerate('LR'):
            mm, mg = marges(V, H[p.noms.index('eyeBlink' + c)], cM[e]), marges(Gx, np.einsum('i,ijk->jk', clins[e], p.B), cG[e]); p.paup.append((mm[1:-1], mg[1:-1]))
            for x, y in zip(mm, mg): pM += x; pG += y
        def nez(P, h, b): q = np.flatnonzero((abs(P[:, 0]) < .4) & (P[:, 1] < h) & (P[:, 1] > b)); return q[P[q, 2].argmax()]
        pM.append(nez(V, cM[0][1] - 1, V[cu][:, 1].mean() + .8)); pG.append(nez(np.where(ext[:, None], G, -1e3), cG[0][1] - 1, G[gu][:, 1].mean() + .8))
        p.s, p.Q, t = semblable(np.r_[V[pM], cM], np.r_[G[pG], cG]); Y0 = p.s * V @ p.Q.T + t; n = len(V); E = np.unique(np.sort(np.r_[F[:, :2], F[:, 1:], F[:, [0, 2]]], 1), axis=0); A = sparse.coo_matrix((np.ones(len(E)), (E[:, 0], E[:, 1])), (n, n)); A = A + A.T
        L = sparse.identity(n) - sparse.diags(1 / np.asarray(A.sum(1)).ravel()) @ A; L2 = (L.T @ L).tocsc(); X, Nx = G[ext], NG[ext]; kd = cKDTree(X); M = sparse.csr_matrix((np.ones(len(pM)), (np.arange(len(pM)), pM)), (len(pM), n)); Y = Y0
        for it, al in enumerate(np.geomspace(60, .6, 14)):
            N = normales(Y, F); dd, i = kd.query(Y, k=6); c = np.einsum('nd,nkd->nk', N, Nx[i]); j = (dd + .6 * (1 - c)).argmin(1); z = np.arange(n); i, dd, c = i[z, j], dd[z, j], c[z, j]; h = ((X[i] - Y) * Nx[i]).sum(1); ok = (c > .6) & (dd < (1.8 if it < 6 else .8)); w = ok * 1.
            Y = splu((al * L2 + sparse.diags(w + .002) + 4 * M.T @ M).tocsc()).solve(al * (L2 @ Y0) + w[:, None] * (Y + h[:, None] * Nx[i]) + .002 * Y0 + 4 * M.T @ G[pG])
        fe = FG[ext[FG].all(1)]; _, cf = cKDTree(G[fe].mean(1)).query(Y, k=12); best = np.full(n, np.inf); p.tri = np.zeros((n, 3), int); p.w = np.zeros((n, 3))
        for k in range(12):
            f = fe[cf[:, k]]; o, u, v = Y - G[f[:, 0]], G[f[:, 1]] - G[f[:, 0]], G[f[:, 2]] - G[f[:, 0]]; uu, uv, vv, ou, ov = ((x * y).sum(1) for x, y in ((u, u), (u, v), (v, v), (o, u), (o, v))); de = np.maximum(uu * vv - uv * uv, 1e-12); b1, b2 = (vv * ou - uv * ov) / de, (uu * ov - uv * ou) / de
            w = np.clip(np.stack([1 - b1 - b2, b1, b2], 1), 0, 1); w /= w.sum(1, keepdims=True); d = np.linalg.norm(np.einsum('nk,nkd->nd', w, G[f]) - Y, axis=1); q = d < best; best[q] = d[q]; p.tri[q] = f[q]; p.w[q] = w[q]
        val = ok & (best < .15); p.etat = {'reperes': len(pM), 'relies': round(float(val.mean()), 3), 'ecart_mm': round(float(10 * np.median(abs(h[ok]))), 3)}
        if val.mean() < .7: raise ValueError(f'visages mal relies ({val.mean():.0%} des points)')
        p.aire = np.bincount(F.ravel(), np.repeat(np.linalg.norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]), axis=1), 3), n); p.face = val & (V[:, 1] > V[:, 1].min() + 9); oeil = (R('eyeBlinkL') > .15) | (R('eyeBlinkR') > .15); bouche = np.linalg.norm(V - V[pM[2:8]].mean(0), axis=1) < 2.6
        p.poids = np.sqrt(p.aire / p.aire[p.face].mean()) * p.face * (1 + 2 * bouche) * ~oeil
        machoire = [p.noms.index('jaw' + x) for x in ('Open', 'Left', 'Right', 'Fwd', 'Back')]; exclu = ('eyeLook', 'eyeParallel', 'eyeBlink', 'eyeWiden', 'eyeRelax', 'eyeUpperLid', 'eyeLowerLid', 'eyeSquint', 'neck', 'head', 'ear'); f = np.linalg.norm(H, axis=2).max(1)
        p.libres = np.array([i for i, x in enumerate(p.noms) if f[i] > .02 and i not in machoire and not x.startswith(exclu) and not any(q in x for q in ('Sticky', 'TowardsTeeth', 'InwardU', 'InwardD'))]); p.machoire = machoire
        def coins(P, ids): q = P[ids]; ar = q[:, 2] < np.quantile(q[:, 2], .3); return [ids[np.argsort(q[:, 2])[-60:]], ids[ar & (q[:, 0] > 0)], ids[ar & (q[:, 0] < 0)]]      # devant, molaires gauche et droite
        p.dG = coins(G, np.flatnonzero(W[g.index('lower_teeth_and_gums')] & W[g.index('teeth')])); dM = coins(TV, np.flatnonzero(np.linalg.norm(T[machoire[0]], axis=1) > .5)); p.Jm = np.stack([np.concatenate([T[i][q].mean(0) for q in dM]) for i in machoire], 1)
        k = p.k = np.flatnonzero(p.poids > 0); p.J = (H[p.libres][:, k] * p.poids[k, None]).reshape(len(p.libres), -1); p.M = p.J @ p.J.T; p.med = np.median(np.diag(p.M)); p.L = np.linalg.cholesky(p.M + .05 * p.med * np.eye(len(p.M)))

    def points(p, z): return p.rig.points(PEAU, z)

    def traduit(p, e):
        """expression GNM (383 valeurs) -> controles 0-1, et ce qui en reste"""
        V, G, I, k = p.V, p.G, p.libres, p.k; D = np.einsum('i,ijk->jk', e, p.B); t = np.einsum('nk,nkd->nd', p.w, D[p.tri]) @ p.Q / p.s; b = (np.array([D[q].mean(0) for q in p.dG]) @ p.Q / p.s).ravel(); z = np.zeros(len(p.noms))
        z[p.machoire] = lsq_linear(np.r_[p.Jm, .25 * np.eye(5)], np.r_[b, np.zeros(5)], (0, 1)).x; z[z < .02] = 0
        for _ in range(5): d = p.points(z) - V; q = p.J @ ((t - d)[k] * p.poids[k, None]).ravel() + p.M @ z[I] - .01 * p.med; z[I] = .3 * z[I] + .7 * lsq_linear(p.L.T, np.linalg.solve(p.L, q), (0, 1), tol=1e-6).x; z[z < .01] = 0
        taux = lambda P0, P1, m: np.mean([np.linalg.norm(P1[u] - P1[v]) for u, v in m]) / np.mean([np.linalg.norm(P0[u] - P0[v]) for u, v in m]); yeux = []
        for c, (mm, mg) in zip('LR', p.paup):
            but = taux(G, G + D, mg); lu = lambda: taux(V, p.points(z), mm); ferme = but < lu(); i = p.noms.index(('eyeBlink' if ferme else 'eyeWiden') + c); a, b = 0., 1.
            for _ in range(9): z[i] = (a + b) / 2; a, b = (z[i], b) if (lu() > but) == ferme else (a, z[i])
            z[i] = (a + b) / 2 if a + b > .04 else 0; yeux.append([round(float(but), 2), round(float(lu()), 2)])
        r = np.linalg.norm(p.points(z) - V - t, axis=1); m = np.linalg.norm(t, axis=1); g = p.face & (m > .1); f = p.face
        return z, {'reproduit': round(float(1 - (p.aire * r ** 2)[f].sum() / max((p.aire * m ** 2)[f].sum(), 1e-9)), 2), 'ecart_mm': round(float(10 * np.median(r[g])) if g.any() else 0., 1), 'ouverture_yeux_voulue_obtenue': yeux}


def principal(tete):
    from chemins import CH
    t0 = time.time(); f = Path(tete) / 'studio/expressions_gnm.npz'; dna = Path(CH['METAHUMAN_DNA']); gnm = Path(CH['GNM_TETE'])
    for x, q in ((f, 'expressions GNM de cette tete'), (dna, 'rig du visage MetaHuman (Unreal, module MetaHumanCoreTechLib)'), (gnm, 'modele GNM Head')):
        if not x.is_file(): sys.exit(f'Absent : {q}')
    x = np.load(f); noms = x['noms'].tolist(); C = x['C'].astype(float)
    try: clins = [C[noms.index('cligner ' + c)] for c in ('gauche', 'droit')]
    except ValueError: sys.exit('Le clignement manque dans les expressions de cette tete : refaire les expressions')
    p = Pont(dna, gnm, clins); R = {}
    for n, e in zip(noms, C): z, m = p.traduit(e); R[n] = {'controles': {p.noms[i]: round(float(z[i]), 3) for i in np.argsort(-z) if z[i] > .01}, **m}
    (Path(tete) / 'studio/expressions_metahuman.json').write_text(json.dumps({'correspondance': p.etat, 'expressions': R}, ensure_ascii=False, indent=1), encoding='utf-8')
    print('OK expressions MetaHuman', json.dumps({**p.etat, 'expressions': len(R), 'secondes': round(time.time() - t0, 1)}), flush=True)


if __name__ == '__main__': principal(sys.argv[1])
