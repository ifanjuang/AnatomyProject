"""Epaisseur de la peau, cavites, diffusion, et textures au format MetaHuman (Unreal). Rien ici n'est mesure sur la personne : tout vient de la forme du maillage et du relief"""
import numpy as np

PLEIN = 30.                                                                # mm : au-dela, la lumiere ne traverse plus


def rayons(V, f, n=96):
    """venv Open3D. Par sommet : epaisseur en mm (rayons tires vers le dedans, dans un cone) et part du ciel visible a moins de 4 cm (rayons vers le dehors)"""
    import open3d as o3d
    V = np.asarray(V, float); a = np.cross(V[f[:, 1]] - V[f[:, 0]], V[f[:, 2]] - V[f[:, 0]]); N = np.zeros_like(V)
    for i in range(3): np.add.at(N, f[:, i], a)
    N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12); s = o3d.t.geometry.RaycastingScene(); s.add_triangles(o3d.core.Tensor(V.astype(np.float32)), o3d.core.Tensor(np.ascontiguousarray(f, np.uint32))); tir = lambda O, D: s.cast_rays(o3d.core.Tensor(np.concatenate([O, D], -1).astype(np.float32)))['t_hit'].numpy()
    if np.isfinite(tir(V + N * 2e-4, N)).mean() > .5: N = -N               # normales vers le dehors
    k = np.arange(n) + .5; ph = np.pi * (1 + 5 ** .5) * k; t = np.cross(N, np.where(abs(N[:, :1]) < .9, [[1., 0, 0]], [[0., 1, 0]])); t /= np.linalg.norm(t, axis=1, keepdims=True); b = np.cross(N, t)
    def cone(z, A): r = np.sqrt(1 - z * z); return (r * np.cos(ph))[None, :, None] * t[:, None] + (r * np.sin(ph))[None, :, None] * b[:, None] + z[None, :, None] * A[:, None]
    O = np.broadcast_to(V[:, None], (len(V), n, 3)); z = 1 - k / n * .36; d = tir(O - N[:, None] * 2e-4, cone(z, -N)) * 1000; e = np.where(np.isfinite(d), np.minimum(d * z, PLEIN), PLEIN); z = np.sqrt(1 - k / n); c = tir(O + N[:, None] * 3e-4, cone(z, N)); return np.sort(e, 1)[:, n // 8: -n // 4].mean(1).astype(np.float32), (~(c < .04)).mean(1).astype(np.float32)


def cavite(haut, ciel, pas, flou):
    """1 : peau a decouvert, 0 : creux. Le relief fin donne les pores et les plis, la forme donne les narines, les coins des yeux et l'oreille"""
    f = haut - flou(haut, .8 / pas); return np.clip(1 + np.clip(f / .05, -1, .15) * .45, 0, 1) * np.clip(.35 + .85 * ciel, 0, 1)


def diffusion(mm, at):
    """force de la diffusion sous la peau, 0 a 1 : forte la ou la peau est mince"""
    return np.clip((.36 + .6 * np.exp(-np.maximum(mm - 1, 0) / 8) + .1 * np.clip(at['levres'], 0, 1)) * (1 - .35 * np.clip(at['cuir'], 0, 1) * (1 - np.clip(at['oreilles'], 0, 1))), 0, 1)


def tuile(N=1024, mm=20., graine=7):
    """petit carre de peau qui se repete sans couture : hauteur en mm"""
    from relief_peau import reseau
    r = np.random.RandomState(graine); w = np.fft.fftfreq(N)[:, None] ** 2 + np.fft.fftfreq(N)[None] ** 2
    def b(s): s = s * N / mm; x = np.fft.ifft2(np.fft.fft2(r.standard_normal((N, N))) * np.exp(-2 * np.pi ** 2 * s * s * w)).real; return (x / x.std()).astype(np.float32)
    h = .006 * b(.5) + .004 * b(.12); a = .5 * b(2.)
    for i, (k, p, l) in enumerate(((21, .026, .16), (48, .014, .2))):
        F = reseau(N, N / k, a, 1.2 + .1 * b(2.).clip(-1, 1), graine + i, k); h = h - p * np.exp(-(F[1] - F[0]) / l)
        if not i: h = h - .04 * np.exp(-((F[2] - F[0]) / .2) ** 2) * np.clip(.3 + .6 * b(.9), 0, 1.3)
    return h


def ecrit_metahuman(D, nor, haut, cav, rough, spec, poils, scatter, ecrit):
    """mh_* : a poser dans MetaHuman Creator (Texture & Material Overrides : Basecolor = albedo.png, Normal, Cavity) ou dans un materiau de peau"""
    import cv2
    oc = lambda I: np.clip(I * 255, 0, 255).round().astype(np.uint8); png = lambda k, I: ecrit.submit(cv2.imwrite, str(D / f'mh_{k}.png'), I, [cv2.IMWRITE_PNG_COMPRESSION, 3]); dx = lambda n: oc(np.dstack([n[..., 2] * .5 + .5, -n[..., 1] * .5 + .5, n[..., 0] * .5 + .5]))      # Unreal : vert vers le bas ; cv2 ecrit bleu, vert, rouge
    png('normal', dx(nor)); png('cavity', oc(cav)); png('srmf', np.dstack([np.zeros_like(rough), rough, spec, oc(poils)])); png('scatter', oc(cv2.resize(scatter, (512, 512), interpolation=cv2.INTER_AREA)))
    h = tuile(); p = 20. / len(h); gx, gy = ((np.roll(h, -1, i) - np.roll(h, 1, i)) / (2 * p) for i in (1, 0)); n = np.dstack([-gx, gy, np.ones_like(h)]); n /= np.linalg.norm(n, axis=-1, keepdims=True); png('pores_normal', dx(n)); q = np.percentile(h, [1, 99]); png('pores_masque', oc(np.clip((h - q[0]) / (q[1] - q[0]), 0, 1)))
