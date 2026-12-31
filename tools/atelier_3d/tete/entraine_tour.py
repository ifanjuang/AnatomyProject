"""Splats d'un tour genere, affines sur toutes ses images (gsplat). worker, -I.
usage : entraine_tour.py <sortie d'Orbite 360> [pas] [--garde-tour]      lit gaussians.ply, cameras.json, tour/*.png ; reecrit gaussians.ply, garde l'ancien dans gaussians_brut.ply, ecrit entrainement.json
Personne seule : le decor genere est masque. La vraie photo (image 0) est tiree 15 % du temps. Camera et teinte de chaque image generee peuvent bouger un peu, celles de la photo jamais.
Une image sur huit n'est jamais apprise : si l'affinage n'y fait pas mieux, le nuage de depart est rendu tel quel. Aucun splat ajoute ; les cotes et l'arriere restent inventes."""
import json, shutil, sys, time
from pathlib import Path
import numpy as np
T = Path(__file__).parent; sys.path.insert(0, str(T))
C0, PHOTO, UN = .28209479177387814, .15, (1., 1., 1., 0., 0., 0.)


def partage(n):
    """(images apprises, images gardees pour juger) ; la photo, image 0, est toujours apprise"""
    J = list(range(4, n, 8)); return [i for i in range(n) if i not in J], J


def chemin(C, n):
    """cameras monde -> camera des n images, entre celles que le moteur a trouvees ; le tour se referme"""
    from scipy.interpolate import CubicSpline; from scipy.spatial.transform import Rotation, Slerp
    F = sorted(C); E = np.stack([np.linalg.inv(C[f][0]) for f in F]); x = np.r_[F, F[0] + n]; k = np.arange(n); k = np.where(k < F[0], k + n, k); W = np.tile(np.eye(4), (n, 1, 1))
    W[:, :3, :3] = Slerp(x, Rotation.from_matrix(np.r_[E[:, :3, :3], E[:1, :3, :3]]))(k).as_matrix(); W[:, :3, 3] = CubicSpline(x, np.r_[E[:, :3, 3], E[:1, :3, 3]], bc_type='periodic')(k); return np.linalg.inv(W)


def centre(V):
    """point le plus proche de tous les axes optiques"""
    W = np.linalg.inv(V); o, d = W[:, :3, 3], W[:, :3, 2]; P = np.eye(3) - d[:, :, None] * d[:, None, :]; return np.linalg.solve(P.sum(0), (P @ o[:, :, None]).sum(0))[:, 0]


def leve(V, deg):
    """cameras monde -> camera tournees autour du centre, sur leur axe horizontal (y vers le bas)"""
    from scipy.spatial.transform import Rotation
    c = centre(V); W = np.linalg.inv(V); R = Rotation.from_rotvec(-np.radians(deg) * W[:, :3, 0]).as_matrix(); X = W.copy(); X[:, :3, :3] = R @ W[:, :3, :3]; X[:, :3, 3] = (R @ (W[:, :3, 3] - c)[:, :, None])[:, :, 0] + c; return np.linalg.inv(X)


def vues(S, C, degres, essai=False):
    """Associe chaque PNG à sa caméra, sans la répétition de fin de tour."""
    import orbite360 as O
    if len(set((0, *degres))) != len(degres) + 1:
        raise ValueError('hauteur répétée')
    images, poses = [], []
    for angle in (0, *degres):
        dossier = S / (f'cv_{angle}' if angle else 'tour')
        fichiers = sorted(dossier.glob('*.png'))
        if essai or degres:
            n = O.IMAGES - 1
            if len(fichiers) not in (n, n + 1) or any(f.stem != f'{i:03d}' for i, f in enumerate(fichiers)):
                raise ValueError(f'tour incomplet ou mal numéroté : {dossier.name}')
        else:
            n = len(fichiers) - 1
            if n < 5:
                raise ValueError('tour incomplet')
        images.extend(fichiers[:n])
        poses.append(leve(poses[0], angle) if angle else chemin(C, n))
    return images, np.concatenate(poses)


def scores(notes, juges, angles, n):
    """Même partage global qu'au premier essai, avec le détail par hauteur."""
    taille = n // len(angles)
    return {str(angle): round(float(np.mean([x for i, x in zip(juges, notes) if i // taille == j])), 2)
            for j, angle in enumerate(angles)}


def principal(S, pas, *, nom=None, degres=(), depuis_brut=False, ajout=None, toujours=False):
    """ajout : (images, cameras) apprises en plus du tour ; toujours : ecrire sans passer par le jugement sur les images du tour"""
    import orbite360 as O
    if pas <= 0:
        raise ValueError('nombre de pas non positif')
    if nom is None and (degres or depuis_brut):
        raise ValueError('nom requis pour un essai')
    if nom is not None and (not nom or nom.lower() == 'brut' or any(c in nom for c in '/\\:')):
        raise ValueError("nom d'essai invalide ou réservé")
    suffixe = '' if nom is None else '_' + nom
    entree = S / ('gaussians_brut.ply' if depuis_brut else 'gaussians.ply')
    sortie = S / f'gaussians{suffixe}.ply'
    if not entree.is_file():
        raise ValueError(f'nuage de départ absent : {entree.name}')
    reglages = {}
    for angle in degres:
        fiche = S / f'cv_{angle}' / 'crossview.json'
        if fiche.is_file():
            reglages[str(angle)] = json.loads(fiche.read_text(encoding='utf-8'))
    t0 = time.time()
    C = O.cameras(json.loads((S / 'cameras.json').read_text(encoding='utf-8')))
    L, poses = vues(S, C, degres, essai=nom is not None)
    tour = len(L)
    if ajout:
        L, poses = L + list(ajout[0]), np.concatenate([poses, ajout[1]])
    n, c, D = len(L), O.CADRE, 'cuda'
    angles = (0, *degres)
    import gsplat_env, torch, torch.nn.functional as Fn; from gsplat import rasterization; from PIL import Image; from plyfile import PlyData, PlyElement
    from analyse import Analyse
    I = [Image.open(f).convert('RGB').resize((c, c), Image.LANCZOS) for f in L]; A = Analyse({}, None); M = np.stack([O.personne(np.asarray(m, np.float32)) for m in A.alphas('tour', I)]); del A; import gc; gc.collect(); torch.cuda.empty_cache()
    I = torch.tensor(np.stack([np.asarray(i) for i in I])); M = torch.tensor(np.uint8(M * 255))[..., None]; V0 = torch.tensor(poses).float().to(D); K = torch.tensor(np.median([k for _, k in C.values()], 0)).float().to(D)
    v = PlyData.read(str(entree), mmap=False)['vertex'].data; lot = lambda *N: torch.tensor(np.stack([v[x] for x in N], -1).astype(np.float32), device=D)
    p0 = dict(m=lot('x', 'y', 'z'), q=lot(*[f'rot_{i}' for i in range(4)]), s=lot(*[f'scale_{i}' for i in range(3)]), o=lot('opacity')[:, 0], c=lot(*[f'f_dc_{i}' for i in range(3)]) * C0 + .5)
    apprises, juges = partage(tour); apprises += range(tour, n); taille = float(np.linalg.norm(np.percentile(p0['m'].cpu().numpy(), 95, 0) - np.percentile(p0['m'].cpu().numpy(), 5, 0))); un = torch.tensor(UN, device=D)

    def camera(V, d):
        w, o = d[:3], torch.zeros((), device=D); H = torch.stack([torch.stack([o, -w[2], w[1]]), torch.stack([w[2], o, -w[0]]), torch.stack([-w[1], w[0], o])])
        return torch.cat([torch.cat([torch.matrix_exp(H), d[3:, None]], 1), torch.eye(4, device=D)[3:]])@V

    def ssim(a, b):
        a, b = (x.permute(2, 0, 1)[None] for x in (a, b)); f = lambda x: Fn.avg_pool2d(x, 11, 1); x, y = f(a), f(b)
        return (((2 * x * y + 1e-4) * (2 * (f(a * b) - x * y) + 9e-4)) / ((x**2 + y**2 + 1e-4) * (f(a * a) - x**2 + f(b * b) - y**2 + 9e-4))).mean()

    def ecart(p, i, d, g, fond):
        r, a, _ = rasterization(p['m'], p['q'], p['s'].exp(), p['o'].sigmoid(), p['c'], camera(V0[i], d)[None], K[None], c, c, packed=True); a = a[0]; r = (r[0] + (1 - a) * fond) * g[:3] + g[3:] * a
        m = M[i].to(D).float() / 255; x = I[i].to(D).float() / 255 * m + (1 - m) * fond; return .8 * (r - x).abs().mean() + .2 * (1 - ssim(r, x)) + .1 * (a - m).abs().mean(), (((r - x)**2) * m).sum() / m.sum() / 3

    def note(p):
        """dB moyens sur les images gardees ; seules leur camera et leur teinte sont calees, pour les deux nuages pareil"""
        q = {k: x.detach() for k, x in p.items()}; N = []; noir = torch.zeros(3, device=D)
        for i in juges:
            d = torch.zeros(6, device=D, requires_grad=True); g = un.clone().requires_grad_(True); o = torch.optim.Adam([dict(params=[d], lr=1e-3), dict(params=[g], lr=5e-3)])
            for _ in range(60): o.zero_grad(); ecart(q, i, d, g, noir)[0].backward(); o.step()
            with torch.no_grad(): N.append(-10 * float(torch.log10(ecart(q, i, d, g, noir)[1])))
        return round(float(np.mean(N)), 2), scores(N, juges, angles, tour)

    avant, par_angle_avant = note(p0); p = {k: x.clone().requires_grad_(True) for k, x in p0.items()}; d = torch.zeros(n, 6, device=D, requires_grad=True); g = un.repeat(n, 1).requires_grad_(True); al = np.random.default_rng(0); torch.manual_seed(0)
    R = [(p['c'], 2.5e-3), (p['o'], 2e-2), (p['s'], 4e-3), (p['q'], 1e-3), (p['m'], 1.6e-4 * taille), (d, 3e-4), (g, 1e-3)]; o = torch.optim.Adam([dict(params=[x], lr=l) for x, l in R])
    for e in range(pas):
        for x, (_, l) in zip(o.param_groups, R): x['lr'] = l * .05**(e / pas)
        i = 0 if al.random() < PHOTO else int(al.choice(apprises)); o.zero_grad(set_to_none=True); x, _ = ecart(p, i, d[i] * (i > 0), g[i] if i else un, torch.rand(3, device=D))
        x = x + .01 * (p['s'].exp().amax(1) - .03 * taille).clamp(min=0).mean() / taille
        if not torch.isfinite(x): raise ValueError('entraînement instable : erreur non finie')
        x.backward(); o.step()
        with torch.no_grad(): p['c'].clamp_(0, 1)
        if e % 500 == 0: print(f'pas {e} / {pas}', flush=True)
    apres, par_angle_apres = note(p); mieux = toujours or apres > avant + .1
    if mieux:
        if nom is None:
            shutil.copy2(entree, S / 'gaussians_brut.ply')
        w = v.copy(); q = {k: x.detach().cpu().numpy() for k, x in p.items()}; q['c'] = (q['c'] - .5) / C0
        for k, N in (('m', ('x', 'y', 'z')), ('q', [f'rot_{i}' for i in range(4)]), ('s', [f'scale_{i}' for i in range(3)]), ('c', [f'f_dc_{i}' for i in range(3)])):
            for i, x in enumerate(N): w[x] = q[k][:, i]
        w['opacity'] = q['o']; w = w[1 / (1 + np.exp(-q['o'])) > .005]; PlyData([PlyElement.describe(w, 'vertex')]).write(str(sortie))
    elif nom is not None:
        shutil.copy2(entree, sortie)  # un ancien essai du même nom ne doit pas sembler retenu
    (S / f'entrainement{suffixe}.json').write_text(json.dumps({
        'depart': entree.name, 'crossview': reglages,
        'avant_db_par_angle': par_angle_avant, 'apres_db_par_angle': par_angle_apres,
        'pas': pas, 'avant_db': avant, 'apres_db': apres, 'garde': mieux, 'images_apprises': len(apprises), 'images_gardees': len(juges), 'secondes': round(time.time() - t0)}), encoding='utf-8')
    print(f"OK entraînement : {avant} -> {apres} dB sur {len(juges)} images jamais apprises, {'gardé' if mieux else 'pas mieux, nuage de départ gardé'}, {time.time() - t0:.0f} s", flush=True)


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sortie', type=Path)
    parser.add_argument('pas', type=int, nargs='?', default=3000)
    parser.add_argument('--garde-tour', action='store_true', help='conserver les images pour les essais en hauteur')
    args = parser.parse_args(argv)
    principal(args.sortie, args.pas)
    if not args.garde_tour:
        shutil.rmtree(args.sortie / 'tour', ignore_errors=True)


if __name__ == '__main__':
    try: main()
    except ValueError as e: sys.exit(f'Entraînement : {e}')
