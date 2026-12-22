"""Regard de chaque photo : direction de chaque oeil dans le repere de la tete au repos, pour que l'iris tombe la ou il est sur la photo. Le studio tourne l'iris et la cornee, rien n'est refait."""
import numpy as np


def regards(raw, vues):
    """{vue: {left: [x,y,z], right: ...}, 'repos': droit devant, a la hauteur moyenne des photos}"""
    import paupieres as pa
    from flame_outils import idx, mp
    from studio_serveur import repere
    unit = lambda x: x / np.linalg.norm(x); out, ys = {}, []
    for v in vues:
        f = raw / v / 'cam_tete_repos.npz'
        if not f.exists(): continue
        z = np.load(f); X, K = z['Xc'].astype(np.float64), z['K'].astype(np.float64); L = mp(raw / v)
        if len(L) < 478: continue
        R0 = repere(X)[1]; r = pa.viser(X, K, L, {**pa.REG, 'regard_max': 60., 'regard': 1.}); d, w = {}, {}
        for s in r:
            c = X[idx(f'{s}_eyeball')].mean(0); d[s] = r[s].apply(unit((X[pa.POLES[s]] - c) @ R0)); w[s] = max(.05, -(R0 @ unit(np.array([.35 if s == 'left' else -.35, 0, 1]))) @ unit(c)) ** 3      # l'oeil le plus de face est le plus sur
        if not d: continue
        m = unit(sum(w[s] * d[s] for s in d)); o = {}
        for s in ('left', 'right'):                                   # les deux yeux regardent presque au meme endroit : 2 degres d'ecart au plus
            q = d.get(s, m); a = np.degrees(np.arccos(np.clip(q @ m, -1, 1))); o[s] = unit(m + min(1, 2 / max(a, 1e-6)) * (q - m))
        x = np.degrees(np.arctan2(m[0], m[2]))
        if abs(x) > 40: continue
        out[v] = {s: [round(float(t), 4) for t in q] for s, q in o.items()}; ys.append(m[1])
    if ys: y = float(np.clip(np.median(ys), -.65, .1)); out['repos'] = {s: [0., round(y, 4), round(float(np.sqrt(1 - y * y)), 4)] for s in ('left', 'right')}
    return out
