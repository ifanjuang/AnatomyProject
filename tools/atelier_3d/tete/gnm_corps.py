"""Corps GNM Body (Google, Apache-2.0) ajuste sur les mesures au ruban de la personne. worker, numpy + scipy.
usage : gnm_corps.py <dossier tete> <dossier de sortie> [--regularisation x] [--composantes n]
Ecrit corps_gnm.obj (pose en A, metres, Y vers le haut, UV) et corps_gnm.json (mesures visees / obtenues).
Aucune photo n'est lue : deux personnes de memes mesures ont le meme corps. La tete GNM du corps n'est pas celle de la personne.
Les tours sont pris sur l'enveloppe convexe d'une coupe horizontale sans les bras ; la masse vient du volume (densite supposee 1000 kg/m3)."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, json, argparse, numpy as np
from pathlib import Path
from scipy.spatial import ConvexHull
sys.path.insert(0, str(Path(__file__).parent))
import mesures
from openxr import telecharge

DOSSIER = Path(RAC) / 'models/gnm/v4_0'
URL = 'https://huggingface.co/google/gnm-v4/resolve/main/v4_0/'
EMPREINTE = {'gnm_body.npz': '262c7a3ff1a3b28926b3b251324a58c465eace7a8d1950c9da28f41db3556353'}
TOLERANCE = {'stature_cm': .5, 'masse_kg': 1.5, 'tour_poitrine_cm': 1., 'tour_taille_cm': 1., 'tour_hanches_cm': 1., 'longueur_bras_cm': 1.5, 'entrejambe_cm': 1.5}
DENSITE = 1000.
BRAS = ('arm', 'elbow', 'hand', 'thumb', 'index', 'middle', 'ring', 'pinky')


class Corps:
    def __init__(s, z):
        s.V0 = z['template_vertex_positions'].astype(np.float64); s.B = z['vertex_identity_basis'].astype(np.float64)
        s.J0 = z['template_joint_positions'].astype(np.float64); s.BJ = z['joint_identity_basis'].astype(np.float64)
        s.noms = [str(x) for x in z['identity_names']]; s.joints = [str(x) for x in z['joint_names']]; s.z = z
        peau = z['vertex_groups'][[str(x) for x in z['vertex_group_names']].index('skin')] > .5
        T = z['triangles']; s.T = T[peau[T].all(1)]
        W = z['skinning_weights']; dom = W.argmax(0); bras = np.array([any(k in n for k in BRAS) for n in s.joints])[dom]
        s.tronc = s.T[~bras[s.T].any(1)]; s.peau = peau

    def forme(s, b): return s.V0 + np.tensordot(b, s.B, 1), s.J0 + np.tensordot(b, s.BJ, 1)

    def j(s, J, n): return J[s.joints.index(n)]

    def tour(s, V, y):
        """perimetre (m) de l'enveloppe convexe de la coupe du tronc a la hauteur y"""
        t = s.tronc; h = V[t, 1] - y; t, h = t[(h.min(1) < 0) & (h.max(1) > 0)], None
        if len(t) < 3: return 0.
        P = []
        for a, b in ((0, 1), (1, 2), (2, 0)):
            p, q = V[t[:, a]], V[t[:, b]]; m = (p[:, 1] - y) * (q[:, 1] - y) < 0; p, q = p[m], q[m]; P.append(p + (q - p) * ((y - p[:, 1]) / (q[:, 1] - p[:, 1]))[:, None])
        return float(ConvexHull(np.concatenate(P)[:, [0, 2]]).area)          # en 2D, « area » est le perimetre

    def mesure(s, b, cles):
        V, J = s.forme(b); j = lambda n: s.j(J, n); R = {}
        def zone(k):                                                      # (tour retenu, bas, haut) ; hauteurs prises sur le squelette
            if k == 'tour_hanches_cm': return max, j('left_leg')[1] - .04, j('hips')[1] + .05
            s2, s3 = j('spine_2')[1], j('spine_3')[1]
            return (max, s2 + .6 * (s3 - s2), s3 + .06) if k == 'tour_poitrine_cm' else (min, j('spine_1')[1], s2 + .5 * (s3 - s2))
        for k in cles:
            if k == 'stature_cm': R[k] = 100 * float(V[:, 1].max() - V[:, 1].min())
            elif k == 'masse_kg': a, c, d = (V[s.T[:, i]] for i in range(3)); R[k] = DENSITE * abs(float(np.einsum('ij,ij->i', a, np.cross(c, d)).sum()) / 6)
            elif k.startswith('tour_'): f, y0, y1 = zone(k); R[k] = 100 * f(s.tour(V, y) for y in np.linspace(y0, y1, 5))
            elif k == 'longueur_bras_cm': R[k] = 100 * float(np.linalg.norm(j('left_arm') - j('left_elbow')) + np.linalg.norm(j('left_elbow') - j('left_hand')))
            elif k == 'entrejambe_cm':
                m = s.peau & (np.abs(V[:, 0]) < .012) & (V[:, 1] > j('left_knee')[1]) & (V[:, 1] < j('hips')[1])
                R[k] = 100 * float(V[m, 1].min() - V[:, 1].min())
        return R


def ajuste(corps, cibles, regularisation=.35, composantes=40, iterations=8, dire=lambda x: None):
    """moindres carres regularises (Gauss-Newton) sur les coefficients de squelette et de corps"""
    libres = [i for i, n in enumerate(corps.noms) if n.startswith('skel') and '_hand_' not in n] + [i for i, n in enumerate(corps.noms) if n.startswith('body_')][:composantes]
    cles = list(cibles); b = np.zeros(len(corps.noms))
    ecart = lambda b: np.array([(v - cibles[k]) / TOLERANCE[k] for k, v in corps.mesure(b, cles).items()])
    cout = lambda b, r: float(r @ r + (regularisation * b[libres]) @ (regularisation * b[libres]))
    r = ecart(b); amorti = 1e-2
    for it in range(iterations):
        Jm = np.zeros((len(cles), len(libres)))
        for c, i in enumerate(libres): d = b.copy(); d[i] += .25; Jm[:, c] = (ecart(d) - r) / .25
        A = np.concatenate([Jm, regularisation * np.eye(len(libres))]); y = -np.concatenate([r, regularisation * b[libres]])
        for _ in range(6):
            pas = np.linalg.solve(A.T @ A + amorti * np.eye(len(libres)), A.T @ y); n = b.copy(); n[libres] = np.clip(b[libres] + pas, -4, 4); rn = ecart(n)
            if cout(n, rn) < cout(b, r): b, r, amorti = n, rn, amorti / 3; break
            amorti *= 10
        else: break
        dire(f'iteration {it + 1} : ecart moyen {np.abs(r).mean():.2f} tolerance')
    return b


def ecrit_obj(chemin, V, z):
    Q = z['quads']; UV = z['quad_uvs'].reshape(-1, 2); uniq, inv = np.unique(np.round(UV, 6), axis=0, return_inverse=True); inv = inv.reshape(-1, 4)
    with open(chemin, 'w', encoding='utf-8') as f:
        f.writelines(f'v {x:.6f} {y:.6f} {w:.6f}\n' for x, y, w in V)
        f.writelines(f'vt {u:.6f} {v:.6f}\n' for u, v in uniq)
        f.writelines('f ' + ' '.join(f'{Q[q, k] + 1}/{inv[q, k] + 1}' for k in range(4)) + '\n' for q in range(len(Q)))


def ecrit_raccord(dossier, V, T, UVt, garde, origine, moteur):
    """corps.glb dans le repere de la tete (origine entre les yeux et la bouche), sans les faces de la tete (garde).

    Jonction non fondue, pas de texture, ni habits, ni poils du corps.
    """
    from PIL import Image
    from cils import glb
    Tg, UVg = T[garde], UVt[garde]
    paire, inv = np.unique(np.c_[Tg.reshape(-1), np.round(UVg.reshape(-1, 2) * 1e5)], axis=0, return_inverse=True)
    i, U, F = paire[:, 0].astype(int), paire[:, 1:] / 1e5, inv.reshape(-1, 3); P = V[i] - origine
    N = np.zeros_like(V); fn = np.cross(V[Tg[:, 1]] - V[Tg[:, 0]], V[Tg[:, 2]] - V[Tg[:, 0]])
    for k in range(3): np.add.at(N, Tg[:, k], fn)
    N = N[i] / np.maximum(np.linalg.norm(N[i], axis=1, keepdims=True), 1e-12)
    D = Path(dossier); D.mkdir(parents=True, exist_ok=True)
    for nom, c in (('gnm_rgba.png', (168, 160, 152, 255)), ('gnm_n.png', (128, 128, 255)), ('gnm_mr.png', (255, 170, 0))): Image.new('RGBA' if len(c) == 4 else 'RGB', (8, 8), c).save(D / nom)
    glb(D / 'corps.glb', P, N, U, F, D / 'gnm_rgba.png', D / 'gnm_n.png', D / 'gnm_mr.png', nom='corps', alpha='OPAQUE')
    (D / 'corps.json').write_text(json.dumps({'moteur': moteur, 'rotation': np.eye(3).tolist(), 'habits': {}}), encoding='utf-8')
    return P


def raccord(corps, b, dossier):
    """corps GNM : la tete GNM est retiree au-dessus du cou, la tete de la personne prend sa place"""
    V, J = corps.forme(b); z = corps.z; G = z['vertex_groups']; g = lambda n: G[[str(x) for x in z['vertex_group_names']].index(n)]
    yeux = (corps.j(J, 'left_eye') + corps.j(J, 'right_eye')) / 2; w = g('upper_lip') + g('lower_lip'); bouche = (w[:, None] * V).sum(0) / w.sum()
    T = z['triangles']; garde = ~((g('head') > .5)[T].all(1) & (V[T, 1].mean(1) > corps.j(J, 'neck')[1] + .02))
    return ecrit_raccord(dossier, V, T, z['triangle_uvs'], garde, (yeux + bouche) / 2, 'gnm')


def principal(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument('tete'); ap.add_argument('sortie'); ap.add_argument('--regularisation', type=float, default=.35); ap.add_argument('--composantes', type=int, default=40); ap.add_argument('--raccord', help='dossier corps de la tete : y ecrire corps.glb')
    a = ap.parse_args(argv); m = mesures.lire(a.tete); cibles = {k: float(m[k]) for k in TOLERANCE if m.get(k)}
    if 'stature_cm' not in cibles: raise SystemExit('renseigner au moins la stature dans les mesures de la personne (etape Corps)')
    print('GNM Body : modele (79 Mo au premier usage)', flush=True)
    p = telecharge(DOSSIER, URL, EMPREINTE)[0]; corps = Corps(dict(np.load(p, allow_pickle=True)))       # empreinte verifiee avant lecture
    b = ajuste(corps, cibles, a.regularisation, a.composantes, dire=lambda x: print(x, flush=True)); obtenu = corps.mesure(b, list(cibles))
    S = Path(a.sortie); S.mkdir(parents=True, exist_ok=True); ecrit_obj(S / 'corps_gnm.obj', corps.forme(b)[0], corps.z)
    if a.raccord: raccord(corps, b, a.raccord)
    tab = {k: {'vise': v, 'obtenu': round(obtenu[k], 1)} for k, v in cibles.items()}
    (S / 'corps_gnm.json').write_text(json.dumps({'modele': 'google/gnm-v4 gnm_body.npz (preview)', 'mesures': tab, 'identite': {corps.noms[i]: round(float(x), 4) for i, x in enumerate(b) if x},
                                                  'note': 'ajuste sur les seules mesures ; repere des tours choisi par l’atelier, a comparer au ruban'}, ensure_ascii=False, indent=1), encoding='utf-8')
    for k, v in tab.items(): print(f'{k} : vise {v["vise"]:g}, obtenu {v["obtenu"]:g}')
    print('OK corps GNM')


if __name__ == '__main__': principal()
