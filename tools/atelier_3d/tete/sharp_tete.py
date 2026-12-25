"""Splats SHARP de la tete, cales sur la tete FLAME. A lancer avec le venv SHARP (.sharp2-worker, lecture seule).
usage : sharp_tete.py <travail.json>
travail.json : {"photo", "cam": cam_tete.npz (Xc, K, uv), "focale": px, "sortie": dossier, "marge": 0.25, "conformer": 0..1, "scene": false,
                "vues": [{"nom", "photo", "cam", "focale"}, ...]  (facultatif : toutes les photos, la premiere = principale)}
SHARP predit les splats de toute la photo (focale donnee, centre optique au milieu) ; on garde ceux de la tete (silhouette FLAME
elargie) et on les cale le long des rayons (calage_rayons.py). De face, la focale ne se voit pas ;
de cote elle change le relief (nez trop long si elle est trop longue) : photos_outils.py s'en sert pour l'essai de focale. SHARP seul ne la mesure pas ; il exagere le relief d'un visage (x1.3).
Avec "vues" : chaque photo donne ses splats dans sa camera ; ils sont ramenes dans le repere de la tete (meme repere FLAME pour toutes
les photos, la forme est commune), puis dans la camera de la principale. Chaque splat est garde dans la photo qui regarde le plus en face
la direction ou il se trouve (partage par directions depuis le centre de la tete, petite marge de recouvrement aux raccords).
RESULTAT (2026-12-18, sujet 2, 3 photos de face, sujet 1, 4 photos dont une a 39 deg) : PAS d'amelioration. Sujet 2 : +5 % de splats seulement ;
Sujet 1 : la peau des autres photos ne colle pas (relief SHARP x0.87 a x1.44 selon la photo, raccords a ~15 mm), coiffure et vetements
changent d'une photo a l'autre. Option experimentale, desactivee par defaut ; pour le non vu, le complement FLAME texture reste meilleur.
Ecrit tete_sharp_brut.ply, tete_sharp.ply (principale), vues/tete_sharp_<vue>.ply, tete_sharp_multi.ply (fusion), controle_sharp.json.
Splats 3DGS standard, couleurs sRGB, repere camera OpenCV (de la principale) en metres."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, json, time
from pathlib import Path
import numpy as np, torch
from PIL import Image, ImageOps
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation
sys.path.insert(0, str(Path(__file__).parent))
from calage_rayons import TeteFlame, caler, ecrire_ply, repere
from photos_outils import decor_flou
from sharp.models import PredictorParams, create_predictor
from sharp.cli.predict import predict_image
from sharp.utils.gaussians import save_ply
from sharp.utils import color_space as cs

J = json.load(open(sys.argv[1], encoding='utf-8')); O = Path(J['sortie']); O.mkdir(parents=True, exist_ok=True)
CKPT = Path((RAC + '/models/torch/hub/checkpoints/sharp_2572gikvuh.pt'))
if not CKPT.exists(): CKPT = Path.home() / '.cache/torch/hub/checkpoints/sharp_2572gikvuh.pt'
dev = torch.device('cuda'); t0 = time.time()
model = create_predictor(PredictorParams()); model.load_state_dict(torch.load(CKPT, weights_only=True)); model.eval().to(dev)
conf = float(J.get('conformer', 0.0)); marge = J.get('marge', .25)


def une_photo(photo, cam, f, scene=None):
    img = np.asarray(ImageOps.exif_transpose(Image.open(decor_flou(photo))).convert('RGB')); H, W = img.shape[:2]
    C = np.load(cam); tete = TeteFlame(C['Xc'], C['uv'], marge)
    with torch.inference_mode(): g = predict_image(model, img, f, dev)
    m = g.mean_vectors[0].double().cpu().numpy(); op = g.opacities[0].double().cpu().numpy().ravel()
    u = np.stack([f * m[:, 0] / m[:, 2] + W / 2, f * m[:, 1] / m[:, 2] + H / 2], 1)
    z = np.where(op > .05, m[:, 2], -1.0)                  # splats presque transparents ignores
    c = caler(tete, u, z, conf)
    keep = c['dedans'] & (np.abs(c['z'] - tete.zc) < .15)
    col = cs.linearRGB2sRGB(g.colors[0]).clamp(0, 1).double().cpu().numpy()[keep]
    sv = g.singular_values[0].double().cpu().numpy()[keep]; q = g.quaternions[0].double().cpu().numpy()[keep]
    out = {}
    for nom, zz in (('brut', c['z_brut']), ('cale', c['z'])):
        k_ = zz[keep] / m[keep, 2]; out[nom] = (m[keep] * k_[:, None], col, op[keep], sv * k_[:, None], q)
    if scene: save_ply(g, f, (H, W), scene)
    st = dict(photo=Path(photo).name, focale_px=f, echelle=c['echelle'], relief_sur_flame=c['relief'], conformer=conf,
              splats_tete=int(keep.sum()), **c['stats'])
    return out, st, C['Xc']


# photo principale (comme avant)
vues = J.get('vues') or [dict(nom='principale', photo=J['photo'], cam=J['cam'], focale=J['focale'])]
res, st0, Xr = une_photo(vues[0]['photo'], vues[0]['cam'], float(vues[0]['focale']), O / 'scene_sharp.ply' if J.get('scene') else None)
ecrire_ply(O / 'tete_sharp_brut.ply', *res['brut']); ecrire_ply(O / 'tete_sharp.ply', *res['cale'])
r = dict(**st0, note="relief_sur_flame > 1 : SHARP exagere le relief ; ecarts le long des rayons apres echelle ; controle, pas une mesure")

if len(vues) > 1:
    o_r, R_r = repere(Xr); CENTRE = np.array([0., 0.02, -0.09])          # centre approximatif de la tete dans le repere tete (m)
    paquets, par_vue = [], []
    for k, v in enumerate(vues):
        if k == 0: out, st, Xn = res, st0, Xr
        else:
            try: out, st, Xn = une_photo(v['photo'], v['cam'], float(v['focale']))
            except Exception as e: par_vue.append(dict(vue=v['nom'], erreur=f'{type(e).__name__}: {e}')); continue
        o_n, R_n = repere(Xn)
        P, col, op, sv, q = out['cale']
        Ph = (P - o_n) @ R_n                                            # repere tete
        A = R_r @ R_n.T                                                 # rotation camera vue -> camera principale (vecteurs colonnes)
        Pr = Ph @ R_r.T + o_r
        qr = (Rotation.from_matrix(A) * Rotation.from_quat(q[:, [1, 2, 3, 0]])).as_quat()[:, [3, 0, 1, 2]]
        cam_h = (-o_n) @ R_n; dc = cam_h - CENTRE; dc /= np.linalg.norm(dc)
        (O / 'vues').mkdir(exist_ok=True); ecrire_ply(O / 'vues' / f"tete_sharp_{v['nom']}.ply", Pr, col, op, sv, qr)
        paquets.append(dict(vue=v['nom'], Ph=Ph, Pr=Pr, col=col, op=op, sv=sv, q=qr, dc=dc))
        par_vue.append(dict(vue=v['nom'], **{x: st[x] for x in ('photo', 'focale_px', 'relief_sur_flame', 'splats_tete', 'ecart_mm_avant', 'ecart_mm_apres')}))
    # fusion : chaque direction (vue depuis le centre de la tete) revient a la photo qui la regarde le plus en face ; la principale
    # a un avantage `avantage` (cosinus) : elle garde le visage, une autre photo ne prend que ce qu'elle voit nettement mieux (cotes, profil).
    # Avant le partage, chaque autre photo est recalee sur la principale (distance au centre, lissee sur la sphere ; gain de couleur par
    # canal sur les points a la meme profondeur).
    def dirs(P): r_ = np.linalg.norm(P - CENTRE, axis=1); return (P - CENTRE) / r_[:, None], r_
    D = np.stack([p['dc'] for p in paquets]); bonus = np.zeros(len(paquets)); bonus[0] = float(J.get('avantage', .25)); mg = float(J.get('recouvrement', .02))
    dr, rr = dirs(paquets[0]['Ph']); t0_ = cKDTree(dr); refc = paquets[0]['col']
    for k in range(1, len(paquets)):
        p = paquets[k]; dk, rk = dirs(p['Ph']); dd, ii = t0_.query(dk); co = dd < .01
        if co.sum() >= 200:
            delta = rr[ii[co]] - rk[co]; med = float(np.median(delta))
            dist, idx = cKDTree(dk[co]).query(dk, k=32, distance_upper_bound=.35)
            w = np.where(np.isfinite(dist), np.exp(-(np.nan_to_num(dist, posinf=9) / .12) ** 2), 0.); dl = np.r_[delta, 0.][np.minimum(idx, len(delta))]
            corr = ((w * dl).sum(1) + .05 * med) / (w.sum(1) + .05)
            p['Ph'] = CENTRE + dk * (rk + corr)[:, None]; p['Pr'] = p['Ph'] @ R_r.T + o_r
            ok = np.abs(delta - corr[co]) < .004
            gain = np.clip(np.median(refc[ii[co]][ok], 0) / np.maximum(np.median(p['col'][co][ok], 0), 1e-3), .75, 1.33) if ok.sum() > 100 else np.ones(3)
            p['col'] = np.clip(p['col'] * gain, 0, 1)
            p['recalage_mm'] = dict(median=round(1000 * med, 1), p90_abs=round(float(1000 * np.percentile(np.abs(corr), 90)), 1), gain_couleur=np.round(gain, 3).tolist())
    # les autres photos (souvent d'un autre jour : coiffure, vetements differents) ne donnent que la PEAU FLAME (visage, oreilles, cou)
    import calage_rayons as _cr
    Fh = (Xr - o_r) @ R_r; zone = np.unique(np.concatenate([np.asarray(_cr._MK[k_]).astype(int) for k_ in ('face', 'left_ear', 'right_ear', 'neck') if k_ in _cr._MK]))
    tz = cKDTree(Fh[zone]); peau = [tz.query(p['Ph'])[0] < float(J.get('peau_mm', 12)) / 1000 for p in paquets]
    garde, n_vue = [], {}
    for k, p in enumerate(paquets):
        d = dirs(p['Ph'])[0]; sc = d @ D.T + bonus
        gagne = sc[:, k] >= sc.max(1) - mg
        g_ = (gagne | ~peau[k]) if k == 0 else (gagne & peau[k])        # principale : tout sauf la peau mieux vue ailleurs
        garde.append(g_); n_vue[p['vue']] = int(g_.sum())
    # coherence aux raccords : sur les directions communes a deux photos, ecart de distance au centre de la tete
    rac = {}
    for k, p in enumerate(paquets):
        for j, q_ in enumerate(paquets):
            if j <= k: continue
            a, b = p['Ph'][garde[k]], q_['Ph'][garde[j]]
            if not len(a) or not len(b): continue
            da = (a - CENTRE) / np.linalg.norm(a - CENTRE, axis=1, keepdims=True); db = (b - CENTRE) / np.linalg.norm(b - CENTRE, axis=1, keepdims=True)
            dd, ii = cKDTree(db).query(da); co = dd < .01                 # meme direction (a 0.6 deg pres)
            if co.sum() > 50:
                ra, rb = np.linalg.norm(a[co] - CENTRE, axis=1), np.linalg.norm(b[ii[co]] - CENTRE, axis=1)
                rac[f"{p['vue']}-{q_['vue']}"] = dict(directions_communes=int(co.sum()), ecart_radial_mm_median=round(float(1000 * np.median(np.abs(ra - rb))), 2))
    cat = lambda key: np.concatenate([p[key][g_] for p, g_ in zip(paquets, garde)])
    ecrire_ply(O / 'tete_sharp_multi.ply', cat('Pr'), cat('col'), cat('op'), cat('sv'), cat('q'))
    np.save(O / 'tete_sharp_multi_vue.npy', np.concatenate([np.full(g_.sum(), k, np.uint8) for k, g_ in enumerate(garde)]))
    for pv in par_vue:
        pk = next((p for p in paquets if p['vue'] == pv['vue']), {}); pv['recalage_radial_mm'] = pk.get('recalage_mm')
    r['multi'] = dict(vues=par_vue, splats_gardes=n_vue, total=int(sum(n_vue.values())), raccords=rac,
                      note='splats de chaque photo ramenes dans la camera de la principale ; tete_sharp_multi_vue.npy = indice de photo par splat')
r['secondes'] = round(time.time() - t0, 1)
json.dump(r, open(O / 'controle_sharp.json', 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
print('OK sharp', json.dumps(r, ensure_ascii=False))
