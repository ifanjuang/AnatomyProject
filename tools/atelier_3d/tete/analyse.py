"""Analyse de photos et de videos : masques, zones, detourage, profondeur, normales, courbure, sol et camera, reperes du visage. worker, -I.
usage : analyse.py <travail.json>
travail.json : {"sources": [fichiers], "moteurs": [cles de MOTEURS], "mots": ["person", ...], "seuil": .5, "debut": s, "duree": s, "ips": images par seconde, "taille": px, "brut": bool, "sortie": dossier}
Ecrit, par moteur : une image par photo ou une video .mp4 a regarder, les donnees brutes si demandees (.npz), et resume.json. Rien n'est envoye dehors ; les originaux ne sont pas modifies.
Une video est vue image par image : seuls les masques sont suivis (place et taille d'une image a la suivante)."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); import rbsm; from chemins import CH, RAC, moteur; _sys.path.pop()
import csv, json, os, re, subprocess, sys, time
from pathlib import Path
import numpy as np
T = Path(__file__).parent; IMAGES, VIDEOS = {'.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tif', '.tiff'}, {'.mp4', '.mov', '.m4v', '.mkv', '.webm', '.avi'}; IMAGES_MAX = 300
# cle : (nom, ce que ca donne)
MOTEURS = {'sam3': ('Objets par mots (SAM 3.1)', 'Un masque par objet nommé, suivi d’une image à l’autre'), 'zones': ('Zones du corps (Sapiens2 5B)', 'Peau, cheveux, lèvres, habits, membres'), 'detourage': ('Détourage fin (Sapiens2 1B)', 'La personne sans le fond, cheveux compris'),
           'profondeur': ('Profondeur (Depth Pro 2)', 'Toute la scène, en mètres estimés, et la focale'), 'relief': ('Profondeur de la personne (Sapiens2 5B)', 'Plus fine sur le visage et le corps, sans le fond'), 'normales': ('Normales (Sapiens2 5B)', 'Orientation de la surface, comme une normal map'),
           'courbure': ('Courbure (normales Sapiens2 5B)', 'Bosses en orange, creux en bleu, plat en gris'), 'scene': ('Sol et caméra (Depth Pro 2)', 'Sol quadrillé tous les 50 cm, hauteur et mouvement de l’appareil, en mètres estimés'),
           'reperes': ('Repères du visage (MediaPipe)', '478 points par visage')}


MOTEURS.update({m: (n, 'Surface mammaire 3D estimée · vidéo entière · six repères manuels') for m, (n, _, _) in rbsm.MODELES.items()})


def etat():
    """ce que la page propose, avec ce qui manque sur ce poste"""
    import sam3_local
    dp = [] if (Path(moteur('DepthPro2')) / 'poids/DepthPro2-L').is_dir() else ['DepthPro2 absent']; manque = {'sam3': sam3_local.absents(), 'profondeur': dp, 'scene': dp, 'reperes': [] if Path(CH['MP_PYTHON']).is_file() else ['MediaPipe absent']}
    manque.update({m: rbsm.absents(m) for m in rbsm.MODELES})
    return [{'cle': k, 'videoSeule': k in rbsm.MODELES, 'nom': n, 'texte': t, 'manque': manque.get(k, [])} for k, (n, t) in MOTEURS.items()]


def valide(j):
    """demande de la page -> travail ; tout ce qui sort des bornes est refuse ou ramene"""
    M = [m for m in MOTEURS if m in (j.get('moteurs') or [])]
    if not M: raise ValueError('choisis au moins une analyse')
    mots = [m for m in (re.sub(r'[^\w\- ]', '', str(x)).strip()[:60] for x in (j.get('mots') or [])) if m][:12]
    if 'sam3' in M and not mots: raise ValueError('écris au moins un mot à chercher (en anglais), par exemple : person, hair')
    b = lambda k, d, a, z: min(max(float(j.get(k) if j.get(k) not in (None, '') else d), a), z)
    return {**(rbsm.reglages(j) if set(M) & rbsm.MODELES.keys() else {}), 'moteurs': M, 'mots': mots, 'seuil': b('seuil', .5, .1, .95), 'debut': b('debut', 0, 0, 36000), 'duree': b('duree', 10, .2, 600), 'ips': b('ips', 6, .2, 60), 'taille': int(b('taille', 1536, 512, 4096)), 'brut': bool(j.get('brut')), 'finesse': b('finesse', 1.2, .4, 5), 'camera': j.get('camera') if j.get('camera') in ('auto', 'fixe', 'mobile') else 'auto'}


def reduit(im, taille):
    from PIL import Image
    s = min(1., taille / max(im.size)); return im if s == 1 else im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)


def lit_video(f, debut, duree, ips, taille):
    """[(instant, image PIL)], tournees comme a la lecture"""
    import av
    L = []; prochain = debut
    with av.open(str(f)) as c:
        v = c.streams.video[0]; v.thread_type = 'AUTO'
        if debut > 1: c.seek(int((debut - 1) * av.time_base), backward=True)
        for x in c.decode(v):
            t = float(x.time or 0)
            if t < prochain - 1e-3: continue
            if t > debut + duree or len(L) >= IMAGES_MAX: break
            im = x.to_image(); r = int(getattr(x, 'rotation', 0) or 0)
            if r % 360: im = im.rotate(r, expand=True)
            L.append((t, reduit(im, taille))); prochain = max(prochain + 1 / ips, t + .5 / ips)
    if not L: raise ValueError('aucune image lue dans cette partie de la vidéo')
    return L


def ecrit_video(f, A, ips):
    """images (h, w, 3) uint8 -> .mp4 lisible par le navigateur"""
    import av
    from fractions import Fraction
    h, w = (x - x % 2 for x in A[0].shape[:2])
    with av.open(str(f), 'w', options={'movflags': 'faststart'}) as c:
        s = c.add_stream('libx264', rate=Fraction(ips).limit_denominator(1000)); s.width, s.height, s.pix_fmt, s.options = w, h, 'yuv420p', {'crf': '18', 'preset': 'fast'}
        for a in A: c.mux(s.encode(av.VideoFrame.from_ndarray(np.ascontiguousarray(a[:h, :w]), format='rgb24')))
        c.mux(s.encode())


def teinte(i):
    """couleur nette et stable pour l'objet numero i"""
    import colorsys
    return np.array(colorsys.hsv_to_rgb((i * .618034 + .05) % 1, .75, 1.)) * 255


def sans_doubles(L):
    """deux masques du meme mot presque identiques : le mieux note reste"""
    G = []
    for a in sorted(L, key=lambda o: -o['score']):
        if not any(a['mot'] == b['mot'] and (a['masque'] & b['masque']).sum() > .7 * min(a['masque'].sum(), b['masque'].sum()) for b in G): G.append(a)
    return G


def ressemble(a, b):
    """0 a 1 : meme mot, taille voisine, centre deplace de moins d'une demi-taille d'objet"""
    if a['mot'] != b['mot']: return 0.
    (na, ca), (nb, cb) = ((int(m.sum()), np.argwhere(m).mean(0) if m.any() else np.zeros(2)) for m in (a['petit'], b['petit']))
    return 0. if not na or not nb or min(na, nb) < .4 * max(na, nb) else max(0., 1 - float(np.linalg.norm(ca - cb)) / (.5 * max(na, nb) ** .5 + 2))


def relie(avant, L, compte, oubli=5):
    """meme numero pour l'objet deja vu ; un objet cache quelques images garde le sien. -> objets a chercher dans l'image suivante"""
    P = sorted(((ressemble(a, b), i, k) for i, a in enumerate(L) for k, b in enumerate(avant)), reverse=True); pris, vus = set(), set()
    for r, i, k in P:
        if r > 0 and i not in vus and k not in pris: L[i]['id'] = avant[k]['id']; vus.add(i); pris.add(k)
    for i, a in enumerate(L):
        a['absent'] = 0
        if i not in vus: a['id'] = compte[0]; compte[0] += 1
    return [*L, *({**b, 'absent': b['absent'] + 1} for k, b in enumerate(avant) if k not in pris and b['absent'] < oubli)]


def peint(a, masque, c, force=.5):
    """voile de couleur et contour fin"""
    import cv2
    a[masque] = (a[masque] * (1 - force) + c * force).astype(np.uint8); K, _ = cv2.findContours(masque.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE); cv2.drawContours(a, K, -1, c.tolist(), 1, cv2.LINE_AA)


def ecrit_mot(a, t, xy, c):
    import cv2
    e = max(a.shape) / 1600; p = (int(max(xy[0], 4)), int(max(xy[1], 26 * e))); cv2.putText(a, t, p, cv2.FONT_HERSHEY_SIMPLEX, .7 * e, (0, 0, 0), max(int(4 * e), 2), cv2.LINE_AA); cv2.putText(a, t, p, cv2.FONT_HERSHEY_SIMPLEX, .7 * e, c.tolist(), max(int(1.6 * e), 1), cv2.LINE_AA)


def couleurs_profondeur(D, M=None):
    """proche = clair ; memes bornes pour toutes les images d'une video"""
    import cv2
    V = [1 / np.maximum(d, 1e-3) for d in D]; e = np.concatenate([(v if M is None else v[M[i]] if M[i].any() else v)[..., ::7].ravel() if M is None else (v[M[i]] if M[i].any() else v.ravel())[::7] for i, v in enumerate(V)]); lo, hi = np.percentile(e, [2, 98]); S = []
    for i, v in enumerate(V):
        a = cv2.applyColorMap((np.clip((v - lo) / max(hi - lo, 1e-9), 0, 1) * 255).astype(np.uint8), cv2.COLORMAP_INFERNO)[..., ::-1].copy()
        if M is not None: a[~M[i]] = 24
        S.append(a)
    return S, 1 / hi, 1 / max(lo, 1e-9)


class Analyse:
    """une source : ses images, puis chaque moteur ; un seul modele sur la carte a la fois"""
    def __init__(self, J, O): self.J, self.O, self.alpha = J, O, {}

    def alphas(self, cle, I):
        if cle not in self.alpha:
            import torch; from sapiens2_modeles import charge, liberer
            pp, net, _ = charge('detourage'); L = []
            with torch.inference_mode():
                for im in I: a = pp.post_process_image_matting(net(**pp(im, return_tensors='pt').to('cuda')), target_sizes=[(im.height, im.width)])[0]['alpha']; L.append((a.float().cpu().numpy() if torch.is_tensor(a) else np.asarray(a, np.float32)).reshape(im.height, im.width))
            del pp, net; liberer(); self.alpha[cle] = L
        return self.alpha[cle]

    def sapiens(self, quoi, f, I):
        from sapiens2_modeles import charge, liberer
        m = charge(quoi); L = [f(m, im) for im in I]; del m; liberer(); return L

    def profondeurs(self, A):
        import torch, depthpro2; from depth_pro_2.model import to_normalized_tensor; from sapiens2_modeles import liberer
        M = depthpro2.charger(); D, F = [], []
        with torch.no_grad():
            for a in A: r = M.infer(to_normalized_tensor(a, device=torch.device('cuda'))); D.append(r['depth'].float().cpu().numpy().reshape(a.shape[:2])); F.append(float(r['focallength_px']))
        del M; liberer(); return D, F

    def scene(self, cle, I, A, temps):
        import cv2, scene as s
        P = [x > .1 for x in self.alphas(cle, I)]; D, F = self.profondeurs(A); f = float(np.median(F)); Pl = [s.sol(d, f, p) for d, p in zip(D, P)]
        S = s.camera([cv2.cvtColor(a, cv2.COLOR_RGB2GRAY) for a in A], D, f, P) if temps is not None else [(np.eye(3), np.zeros(3), 1., 0)]; C, G, texte = s.bilan(S, float(np.median(D[0][~P[0]])) if (~P[0]).any() else 3.); T_ = []; ici = None
        choix = self.J.get('camera', 'auto') if temps is not None else 'mobile'
        if choix == 'fixe' or (choix == 'auto' and texte.startswith('caméra fixe') and all(S)):
            alerte = '' if texte.startswith('caméra fixe') else f' ; ATTENTION, le décor semble bouger ({texte})'; S, Pl = s.fixe(D, f, P); C, G, _ = s.bilan(S, 3.); texte = ('caméra déclarée fixe' if choix == 'fixe' else 'caméra fixe') + alerte
        commun = s.sol_commun(Pl, S)
        for i, a in enumerate(A):
            if S[i] and commun:
                n, h = commun; ici = [h + float(n @ C[i]), float(np.degrees(np.arcsin(np.clip((S[i][0] @ n)[2], -1, 1))))]; s.dessine(a, Pl[i][2] if Pl[i] else None, n, h, S[i][0], S[i][1], f)
            v = lambda L, k: [round(float(x), k) if np.isfinite(x) else '' for x in L]; ok = bool(S[i] and commun)
            T_.append([i, '' if temps is None else round(temps[i], 3), *(v(ici, 3) if ok else ['', '']), *(v(C[i], 4) + v(G[i], 3) + [S[i][3] if S[i] else 0] if temps is not None else [''] * 7)])
            ecrit_mot(a, (f"{'sol' if ici[0] >= .8 else 'sol ou table ?'} a {ici[0]:.2f} m, inclinaison {ici[1]:+.0f} deg" if ok else 'sol non trouve') + ('' if temps is None else f' ; camera {100 * np.linalg.norm(C[i]):.0f} cm' if S[i] else ' ; camera perdue'), (10, 10), np.array([255., 255, 255]))
        t0 = next((x for x in T_ if x[2] != ''), None); sol = f'appareil à {t0[2]:.2f} m du sol environ' + (' (très bas : vérifier que ce n’est pas une table)' if t0[2] < .8 else '') if t0 else 'sol non trouvé'
        return A, sol + ('' if temps is None else f' ; {texte}'), {}, [['image', 'instant_s', 'hauteur_m', 'inclinaison_deg', 'x_m', 'y_m', 'z_m', 'panoramique_deg', 'bascule_deg', 'roulis_deg', 'points_suivis'], *T_]

    def courbure(self, cle, I, A, temps):
        import courbure as c; from sapiens2_modeles import charge, liberer, normales
        K = [x > .5 for x in self.alphas(cle, I)]; m = charge('normales'); H, B = [], {'courbure': [], 'normales': []}
        for im, k in zip(I, K): h, _, _, n = c.courbure(normales(m, im), k, self.J.get('finesse', 1.2)); H.append(h.astype(np.float16)); B['courbure'].append(c.petit(h)); B['normales'].append(c.petit(n))
        del m; liberer(); lim = c.borne(H); L = [c.ligne(h) for h in H]
        return [c.couleurs(a, h.astype(np.float32), lim) for a, h in zip(A, H)], 'orange bombé, bleu creux' + ('' if L[0][0] == '' else f' ; {L[0][0]:.0f} % nettement bombé et {L[0][1]:.0f} % nettement creux' + ('' if temps is None else ' au début')), B, [['image', 'instant_s', 'bombe_pourcent', 'creux_pourcent', 'mediane', 'centile_5', 'centile_95'], *([i, '' if temps is None else round(temps[i], 3), *x] for i, x in enumerate(L))]

    def fait(self, m, cle, I, temps):
        """-> (images a regarder, infos, donnees brutes {nom: tableau par image}, lignes de tableau)"""
        import cv2
        A = [np.asarray(im).copy() for im in I]
        if m == 'sam3':
            import sam3_local; from sapiens2_modeles import liberer
            M = sam3_local.charge(); avant, compte, T_, B, n = [], [0], [], [], {}
            for i, im in enumerate(I):
                L = sans_doubles(sam3_local.masques(M, im, self.J['mots'], self.J['seuil']))
                for o in L: o['petit'] = cv2.resize(o['masque'].astype(np.uint8), (160, 160), interpolation=cv2.INTER_NEAREST) > 0
                if temps is None: avant, compte = [], [0]                  # photos : pas de suivi de l'une a l'autre
                avant = relie(avant, L, compte); ids = np.zeros(A[i].shape[:2], np.uint16)
                for o in sorted(L, key=lambda o: -o['masque'].sum()):
                    peint(A[i], o['masque'], teinte(o['id'])); ids[o['masque']] = o['id'] + 1; n.setdefault(o['mot'], set()).add((i if temps is None else 0, o['id']))
                    ys, xs = np.nonzero(o['masque']); T_.append([i, '' if temps is None else round(temps[i], 3), o['mot'], o['id'], o['score'], *o['boite'], round(100 * o['masque'].mean(), 3), *((round(float(xs.mean()), 1), round(float(ys.mean()), 1)) if len(xs) else ('', ''))])
                for o in L: ecrit_mot(A[i], f"{o['mot']} {o['score']:.2f}", o['boite'][:2], teinte(o['id']))
                B.append(ids)
            del M; liberer(); absents = [x for x in self.J['mots'] if x not in n]
            return A, ', '.join(f'{k} : {len(v)}' for k, v in n.items()) + (' ; ' if n and absents else '') + (f"pas trouvé : {', '.join(absents)}" if absents else ''), {'objets': B}, [['image', 'instant_s', 'mot', 'numero', 'score', 'x0', 'y0', 'x1', 'y1', 'surface_pourcent', 'centre_x', 'centre_y'], *T_]
        if m == 'zones':
            from sapiens2_modeles import zones
            Z = self.sapiens('seg', zones, I); PAL = np.array([teinte(i) for i in range(256)])
            for a, z in zip(A, Z): k = z > 0; a[k] = (a[k] * .4 + PAL[z[k]] * .6).astype(np.uint8); a[~k] = (a[~k] * .3).astype(np.uint8)
            return A, f"{len(set(np.unique(np.concatenate([np.unique(z) for z in Z]))) - {0})} zones trouvées", {'zones': Z}, None
        if m == 'detourage':
            L = self.alphas(cle, I); return [(a * x[..., None] + np.array([38, 160, 92]) * (1 - x[..., None])).astype(np.uint8) for a, x in zip(A, L)], f'personne sur {100 * np.mean([x.mean() for x in L]):.0f} % de l’image', {'alpha': [np.uint8(np.clip(x, 0, 1) * 255) for x in L]}, None
        if m == 'profondeur':
            D, F = self.profondeurs(A); S, p, l = couleurs_profondeur(D); f = float(np.median(F)); g = max(A[0].shape[:2])
            return S, f'de {p:.2f} à {l:.2f} m environ ; focale estimée {f / g * 36:.0f} mm en plein format', {'profondeur_m': [d.astype(np.float16) for d in D]}, None
        if m in ('courbure', 'scene'): return getattr(self, m)(cle, I, A, temps)
        if m in ('relief', 'normales'):
            from sapiens2_modeles import points, normales
            K = [x > .5 for x in self.alphas(cle, I)]
            if m == 'normales':
                N = self.sapiens('normales', normales, I); return [np.where(k[..., None], np.clip((n * [.5, -.5, -.5] + .5) * 255, 0, 255), 24).astype(np.uint8) for n, k in zip(N, K)], 'x à droite, y en haut, z vers l’appareil', {'normales': [n.astype(np.float16) for n in N]}, None
            Z = [p[..., 2] for p in self.sapiens('pointmap', points, I)]
            S, p, l = couleurs_profondeur(Z, K); return S, f'de {p:.2f} à {l:.2f} m environ, sans le fond', {'profondeur_m': [z.astype(np.float16) for z in Z]}, None
        t = self.O / '_images'; t.mkdir(exist_ok=True); [im.save(t / f'{i:05d}.png') for i, im in enumerate(I)]
        r = subprocess.run([CH['MP_PYTHON'], '-I', '-X', 'utf8', str(T / 'analyse_reperes.py'), str(t)], capture_output=True, text=True, encoding='utf-8', errors='replace')
        try:
            if r.returncode: raise ValueError((r.stdout + r.stderr)[-300:])
            V = json.loads((t / 'reperes.json').read_text(encoding='utf-8'))
        finally: [x.unlink() for x in t.iterdir()]; t.rmdir()
        for a, W in zip(A, V):
            for i, w in enumerate(W): [cv2.circle(a, (round(x), round(y)), max(round(max(a.shape) / 700), 1), teinte(i).tolist(), -1, cv2.LINE_AA) for x, y, _ in w]
        return A, f'visage trouvé sur {sum(map(bool, V))} image(s) sur {len(V)}', {}, [['image', 'instant_s', 'visage', 'point', 'x', 'y', 'z'], *([i, '' if temps is None else round(temps[i], 3), k, n, *p] for i, W in enumerate(V) for k, w in enumerate(W) for n, p in enumerate(w))]

    def source(self, i, f):
        from PIL import Image, ImageOps
        J = self.J; vid = f.suffix.lower() in VIDEOS; nom = re.sub(r'[^\w\-]', '_', f.stem)[:50] + f'_{i}'
        modeles = [m for m in J['moteurs'] if m in rbsm.MODELES]
        autres = [m for m in J['moteurs'] if m not in rbsm.MODELES]
        if modeles and not vid: raise ValueError('iRBSM demande une vidéo')
        if not autres: return rbsm.analyse_video(f, modeles, self.O, nom, J)
        if vid: L = lit_video(f, J['debut'], J['duree'], J['ips'], J['taille']); temps, I = [t for t, _ in L], [x for _, x in L]; ips = max((len(temps) - 1) / (temps[-1] - temps[0]), .2) if len(temps) > 1 else J['ips']
        else:
            with Image.open(f) as im: I = [reduit(ImageOps.exif_transpose(im).convert('RGB'), J['taille'])]
            temps, ips = None, 0
        dit(f"{f.name} : {len(I)} image(s), {I[0].width} x {I[0].height}"); S = []
        for m in autres:
            t0 = time.time(); dit(f'{MOTEURS[m][0]}, {f.name}')
            try: V, info, brut, lignes = self.fait(m, nom, I, temps)
            except Exception as e:                                        # un moteur en echec n'arrete pas les autres
                import torch; torch.cuda.empty_cache(); S.append({'moteur': m, 'source': f.name, 'erreur': f'{type(e).__name__}: {e}'[:300]}); dit(f'  impossible : {e}'); continue
            v = f'{nom}_{m}' + ('.mp4' if vid else '.png'); s = {'moteur': m, 'source': f.name, 'fichier': v, 'video': vid, 'info': info, 'images': len(V), 'secondes': round(time.time() - t0, 1), 'donnees': []}
            if vid: ecrit_video(self.O / v, V, ips)
            else: Image.fromarray(V[0]).save(self.O / v)
            if m == 'detourage' and not vid: Image.fromarray(np.dstack([np.asarray(I[0]), brut['alpha'][0]])).save(self.O / f'{nom}_detoure.png'); s['donnees'].append(f'{nom}_detoure.png')
            if lignes:
                with open(self.O / f'{nom}_{m}.csv', 'w', newline='', encoding='utf-8-sig') as o: csv.writer(o, delimiter=';').writerows(lignes)
                s['donnees'].append(f'{nom}_{m}.csv')
            if J['brut'] and brut: np.savez_compressed(self.O / f'{nom}_{m}.npz', **{k: np.stack(x) for k, x in brut.items()}, **({'instants_s': np.array(temps)} if temps else {})); s['donnees'].append(f'{nom}_{m}.npz')
            S.append(s); dit(f"  {info} ({s['secondes']} s)")
        self.alpha.clear()
        if modeles: S.extend(rbsm.analyse_video(f, modeles, self.O, nom, J))
        return S


def dit(x): print(x, flush=True)


if __name__ == '__main__':
    J = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8')); O = Path(J['sortie']); O.mkdir(parents=True, exist_ok=True); sys.path.insert(0, str(T))
    os.environ.update(HF_HOME=(RAC + '/HuggingFace'), HF_HUB_CACHE=(RAC + '/HuggingFace/hub'), HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', TQDM_DISABLE='1'); A, S = Analyse(J, O), []
    for i, f in enumerate(J['sources']):
        try: S += A.source(i, Path(f))
        except Exception as e: S.append({'moteur': '', 'source': Path(f).name, 'erreur': f'{type(e).__name__}: {e}'[:300]}); dit(f'{Path(f).name} illisible : {e}')
        (O / 'resume.json').write_text(json.dumps({'date': time.time(), 'mots': J['mots'], 'moteurs': J['moteurs'], 'sorties': S}, ensure_ascii=False, indent=1), encoding='utf-8')
    if all('erreur' in s for s in S): sys.exit('aucune analyse n’a abouti : ' + S[0]['erreur'])
    dit('fini')
