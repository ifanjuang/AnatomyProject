"""Maillages source pour MetaHuman Creator, outil From Custom Mesh, mode Head And Body (UE 5.8 ou plus). worker.
usage : export_metahuman.py <dossier tete> <nom> ; demande un corps (tete.py --corps). Ecrit <tete>/metahuman/ : tete.glb, corps.glb (metres, y en haut, debout, pose en A, meme repere), controle.json"""
import sys, json, struct, numpy as np
from pathlib import Path
from PIL import Image
from scipy import sparse
from scipy.sparse.csgraph import connected_components
T = Path(__file__).parent; sys.path.insert(0, str(T)); import chemins
from cils import unit, glb
R, nom = Path(sys.argv[1]), sys.argv[2]; CO, O = R / 'corps', R / 'metahuman'
if not (CO / 'corps.json').exists(): sys.exit('pas de corps pour cette tete : relancer avec --corps')
if not (CO / 'corps.npz').exists(): sys.exit('export MetaHuman : le corps doit venir de SAM-3D-Body (les corps GNM et Anny ne sont pas encore pris en charge)')
O.mkdir(exist_ok=True); J = json.loads((CO / 'corps.json').read_text()); D = np.array(J['rotation']); B = np.load(CO / 'corps.npz'); FD = np.load(chemins.CH['FLAME_ASSETS']); fF, uF = FD['faces'].astype(int), FD['uv_faces'].astype(int)
import zones; DZ = zones.decalage(R, json.loads(sys.argv[3])) if len(sys.argv) > 3 else None      # curseurs de forme de l'atelier, sans les expressions
H = np.load(CO / 'tete_col.npz'); Vt, dep = (H['V'] + (0 if DZ is None else DZ)) @ D.T, H['deplacement']; Vc, fc = B['V'] @ D.T, B['f'].astype(int); sol = np.array([0, Vc[np.unique(fc), 1].min(), 0]); Vt, Vc = Vt - sol, Vc - sol      # pieds au sol
def normales(V, f): t = V[f]; n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]); N = np.zeros_like(V); [np.add.at(N, f[:, k], n) for k in range(3)]; return unit(N)
if ((normales(Vt, fF)) * (Vt - Vt.mean(0))).sum(1).mean() < 0: fF, uF = fF[:, ::-1], uF[:, ::-1]
g = (dep < .0015)[fF].all(1); fH, uH = fF[g], uF[g]                     # sans le col range sous la peau : le cou s'arrete a la jointure
def ecrit(p, V, f, uv, cle, coul, nrm, rug):
    un, inv = np.unique(np.stack([f.ravel(), cle.ravel()], 1), axis=0, return_inverse=True); N = normales(V, f); q = O / '_mr.png'; r_ = np.asarray(Image.open(rug).convert('L').resize((1024, 1024))); mr = np.zeros((1024, 1024, 3), np.uint8); mr[..., 1] = r_; Image.fromarray(mr).save(q)
    c = O / f'{p}_couleur.png'; Image.open(coul).convert('RGB').save(c); glb(O / f'{p}.glb', V[un[:, 0]], N[un[:, 0]], uv[un[:, 1]], inv.reshape(-1, 3), c, nrm, q, p); q.unlink()
    b = (O / f'{p}.glb').read_bytes(); n_ = struct.unpack('<I', b[12:16])[0]; j = json.loads(b[20:20 + n_]); j['materials'][0].update(alphaMode='OPAQUE', doubleSided=False); s = json.dumps(j).encode(); s += b' ' * (-len(s) % 4); (O / f'{p}.glb').write_bytes(struct.pack('<III', 0x46546C67, 2, 20 + len(s) + len(b) - 20 - n_) + struct.pack('<II', len(s), 0x4E4F534A) + s + b[20 + n_:])
tx = R / 'textures'; ecrit('tete', Vt, fH, np.asarray(FD['uvs'], float), uH, CO / 'tete_albedo.png', tx / 'normal.png', tx / 'roughness.png')
uvb = B['uv'].reshape(-1, 2); uvb = np.stack([uvb[:, 0], 1 - uvb[:, 1]], 1); ku, kc = np.unique(np.round(uvb, 6), axis=0, return_inverse=True); ecrit('corps', Vc, fc, ku, kc.reshape(-1, 3), CO / 'corps_couleur.png', CO / 'corps_normal.png', CO / 'corps_roughness.png')
def bilan(V, f):                                                       # ce que le solveur ne repare pas : morceaux separes, bords ouverts, aretes a plus de 2 faces
    e = np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), 1); u, c = np.unique(e, axis=0, return_counts=True); n, l = connected_components(sparse.coo_matrix((np.ones(len(u)), (u[:, 0], u[:, 1])), shape=(len(V),) * 2), directed=False); k = np.bincount(l[np.unique(f)], minlength=n); bo = u[c == 1]; nb, lb = connected_components(sparse.coo_matrix((np.ones(len(bo)), (bo[:, 0], bo[:, 1])), shape=(len(V),) * 2), directed=False); bb = np.bincount(lb[np.unique(bo)], minlength=nb) if len(bo) else np.array([]); return dict(triangles=len(f), morceaux=sorted(k[k > 0].tolist(), reverse=True), bords_ouverts=sorted(bb[bb > 0].tolist(), reverse=True), aretes_fautives=int((c > 2).sum()), degeneres=int((np.linalg.norm(np.cross(V[f[:, 1]] - V[f[:, 0]], V[f[:, 2]] - V[f[:, 0]]), axis=1) < 1e-12).sum()))
K = dict(tete=bilan(Vt, fH), corps=bilan(Vc, fc), hauteur_m=float(Vt[np.unique(fH), 1].max())); (O / 'controle.json').write_text(json.dumps(K, indent=1)); print(json.dumps(K)); print('OK metahuman :', O)
