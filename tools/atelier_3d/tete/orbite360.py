"""Orbite 360 : une photo -> tour complet genere (MiniMax H3, LoRA ORB360, par ComfyUI local) -> splats (InfiniSplat v3). worker, -I.
usage : orbite360.py tour <entrees> <sortie> [reglages json]      photo_000.png -> <sortie>/recadre.png, tour/*.png
        orbite360.py video <photo> <sortie> [reglages json]       tour genere -> orbite.mp4, images/000.jpg..., orbite.json ; reglages : avant, apres (degres), taille (px), style, turbo, texte, dos (photo de dos), refs (autres photos), dos_auto, sans_fond, agrandi (methode video de agrandir.py)
        orbite360.py detoure <sortie> <nombre de vues>            -> scene/images/*.png (fond blanc), masques.npz
        orbite360.py nettoie <sortie> [garde-tour]                brut/scene -> gaussians.ply, cameras.json, vues/ ; travail efface
        orbite360.py pose <dossier tete> <sortie> <depot> [nom]   -> <sortie>/tete_orbite360.ply, pose sur la tete comme FaceLift
        orbite360.py redresse <sortie> <depot>                    meme fichier, sans tete : droit, yeux ecartes de 63 mm
Seule la vue 0 est une vraie photo : les cotes et l'arriere sont generes, pas mesures."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import json, shutil, subprocess, sys
from pathlib import Path
import numpy as np
T = Path(__file__).parent; sys.path.insert(0, str(T))
IMAGES, COTE, CADRE = 124, 768, 756                                      # longueur pour laquelle le LoRA est entraine ; cadre d'InfiniSplat
MODELES = {'diffusion_models': 'minimax_h3_ref2va_pruned_int8_convrot.safetensors', 'text_encoders': 'qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors', 'vae': 'minimax_h3_video_vae_int8_convrot.safetensors', 'loras': 'minimax_h3_orb360_step1500.safetensors'}
TEXTE = """subject_definitions:
<Subject 1> is the exact same rigid subject shown in <Picture 1>. Its geometry, proportions, materials, colors, markings, and surface details remain unchanged.
<Picture 1> is the first-frame viewpoint of [Shot 1].

summary:
[reference generation] ORB360_CW. A frozen-moment 360-degree orbit of <Subject 1> in the real environment shown in <Picture 1>, like a single instant stopped in time.

retention_analysis:
<Subject 1> (appears in [Shot 1]): fully_preserved - its geometry, proportions, materials, colors, markings and surface details are retained, and it stays completely frozen.
<Picture 1> ([Shot 1] first frame and last frame): fully_preserved - the orbit starts and ends on this view, including its environment, weather and light.

detailed_description:
[Shot 1] The shot begins from <Picture 1>, with its exact environment, ground, background, weather and light. The camera performs exactly one smooth clockwise 360-degree orbit around the completely stationary <Subject 1>, at constant radius, constant elevation, constant focal length, constant speed, and constant framing, ending at the starting viewpoint. The subject remains perfectly rigid and stationary. Everything in the scene is frozen in time. No articulation, deformation, secondary motion, wind, zoom, dolly, camera roll, cuts, lighting changes, or scene changes.

All four milestones below belong to the same uninterrupted [Shot 1], not separate shots. The video runs at 24 fps. Angles describe camera motion clockwise as viewed from above, relative to the starting camera azimuth; the subject itself does not rotate. The camera moves continuously at constant angular speed between these milestones, without pausing, reversing or completing extra turns.
At 0.000000 seconds (zero-based frame 0), the camera has advanced 0 degrees clockwise from its starting azimuth; the viewpoint corresponds to <Picture 1>.
At 1.708333 seconds (zero-based frame 41), the camera has advanced 120 degrees clockwise from its starting azimuth.
At 3.416667 seconds (zero-based frame 82), the camera has advanced 240 degrees clockwise from its starting azimuth.
At 5.125000 seconds (zero-based frame 123), the camera has advanced 360 degrees clockwise from its starting azimuth; the viewpoint corresponds to <Picture 1>.

The entire subject is a single frozen three-dimensional scene throughout the shot. Every visible eyelid keeps its reference position: no blinking. Each eye keeps a fixed gaze relative to the head and never tracks the moving camera. Facial expression, mouth, head, hands and body pose remain unchanged. Hair strands, clothing and accessories are rigidly fixed in the same positions. Only the camera changes position. Camera radius, elevation, focal length and look-at point stay fixed. Lighting stays fixed in world space.

overall_soundscape:
N/A

non_diegetic_music:
N/A"""
FIGE = 'One frozen instant. Only the camera moves. In a continuous 360 orbit. Preserve every person and object in exactly the same world position, orientation, shape and pose throughout the shot. Airborne objects remain suspended at the captured height and angle: no wobbling, shaking, spinning, drifting, falling or continued action. Keep faces, hands, clothing, liquids and the background motionless while retaining their natural appearance. Camera parallax is the only source of apparent movement. No cuts, zoom, morphing or added objects.'
FACE_DOS = """integrated_multimodal_description: [Shot 1] A single continuous shot. The person shown in the first frame stands perfectly still, like a statue on a motorized turntable that is already spinning. Across the full 5 seconds the person rotates around their own vertical axis at a perfectly constant speed, exactly one complete 360-degree revolution, always turning in the same direction, and the rotation never slows down, never pauses and never stops, from the first frame to the last frame: at 1.25 seconds one side of the head faces the camera in profile, at 2.5 seconds the back of the head sweeps past the camera without stopping, exactly as in the back view keyframe, at 3.75 seconds the other side faces the camera in profile, and only at the very last frame the face looks at the camera again as in the first frame, still in motion. The person stays rigid: the expression, the eyes, the hair, the clothes and the accessories keep their shape, only the rotation moves. No blinking. The camera is locked off on a tripod at a fixed distance and height and never moves, the person stays centered and the same size in frame, even soft light.

overall_soundscape: Quiet studio room tone.

non_diegetic_music: N/A"""
# envers : ce LoRA tourne dans l'autre sens ; ses images sont relues a l'envers pour que « avant » et « apres » veuillent dire la meme chose
# une consigne par LoRA : chacun n'obeit bien qu'a la sienne. ref : la photo sert de reference ; bornes : elle est la premiere et la derniere image ; dos : une vraie photo de dos est fixee au milieu
FL2VA = {**MODELES, 'diffusion_models': 'minimax_h3_fl2va_pruned_int8_convrot.safetensors'}
# cote, images : format d'entrainement du LoRA (ORB360 : 800 px x 124, fond gris uni, 1 a 4 photos etiquetees avec leur angle ; 360 Orbit : 768 px x 73)
STYLES = {'orb360': dict(modeles=MODELES, texte=TEXTE, entree='ref', cote=800, turbo='minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors'),
          'fige': dict(modeles={**FL2VA, 'loras': 'minimax_h3_flf2v_lora_v1.safetensors'}, texte=FIGE, entree='bornes', envers=True, images=73, turbo='minimax_h3_fl2v_turbo_4step_v1.0_768p_comfyui_bf16.safetensors'),
          'face_dos': dict(modeles={k: v for k, v in FL2VA.items() if k != 'loras'}, texte=FACE_DOS, entree='dos', turbo='minimax_h3_fl2v_turbo_4step_v1.0_768p_comfyui_bf16.safetensors')}


GRIS, REFS = 128, 3                                                       # fond uni de l'entrainement ; photos ajoutees au plus
DOS = 'Show the exact same person of image 1 photographed from directly behind, back of the head to the camera, no face visible. The person fills exactly the dark silhouette of image 2: same outline, same size, same position. Same hair color, length and cut, same clothes, same soft light, plain grey background.'


def manque(style='orb360', turbo=False):
    """ce qui manque pour lancer, en clair"""
    import comfy_local
    m = STYLES[style]; F = [*m['modeles'].items()] + [('loras', m['turbo'])] * bool(turbo)
    a = comfy_local.absents(); return a or [f'modèle absent : {d}/{f}' for d, f in F if not comfy_local.cherche(d, f)]


def cadre(L, l, h):
    """carre (x0, y0, cote) autour de la tete et des epaules, dans l'image. L : reperes du visage, px"""
    b, t = L[:, 1].max(), L[:, 1].min(); c = min(3. * (b - t), l, h); x, y = L[:, 0].mean(), (b + t) / 2
    return round(float(np.clip(x - c / 2, 0, l - c))), round(float(np.clip(y - .47 * c, 0, h - c))), int(c)


def consigne(angles, gris):
    """texte d'ORB360 dans la forme de son entrainement. angles : degres horaires des photos 2, 3... ; gris : fond uni, sinon le decor de la photo"""
    s = TEXTE
    if gris:
        s = s.replace('A frozen-moment 360-degree orbit of <Subject 1> in the real environment shown in <Picture 1>, like a single instant stopped in time.', 'A turntable-style 360-degree camera orbit of <Subject 1> in front of a plain grey seamless backdrop.').replace('ends on this view, including its environment, weather and light.', 'ends on this view.')
        s = s.replace(', with its exact environment, ground, background, weather and light. The camera', '. The background is a plain, evenly lit grey seamless backdrop. The camera')
    if not angles: return s
    k = lambda a: round(a / 360 * (IMAGES - 1)); P = [f'<Picture {i + 1}>' for i in range(len(angles) + 1)]; s = s.replace('shown in <Picture 1>. Its', f"shown in {', '.join(P)}. Its")
    i = s.index('\n\ndetailed_description'); s = s[:i] + ''.join(f'\n{p} ([Shot 1] keyframe at {k(a) / 24:.6f} seconds): fully_preserved - the camera passes through this exact view.' for p, a in zip(P[1:], angles)) + s[i:]
    L = sorted([(0, 0, P[0]), (41, 120, ''), (82, 240, ''), (IMAGES - 1, 360, P[0])] + [(k(a), a, p) for p, a in zip(P[1:], angles)]); a, b = s.index('At 0.000000 seconds'), s.index('\n\nThe entire subject')
    J = '\n'.join(f"At {f / 24:.6f} seconds (zero-based frame {f}), the camera has advanced {g:g} degrees clockwise from its starting azimuth{f'; the viewpoint corresponds to {p}' if p else ''}." for f, g, p in L)
    return (s[:a] + J + s[b:]).replace('All four milestones', f'All {len(L)} milestones')


def graphe(v, photo, noms, dos=None, refs=()):
    """noms : {dossier de modeles: fichier}, plus 'turbo' s'il est demande ; refs : [(angle horaire, image)] pour ORB360"""
    N = lambda c, **i: {'class_type': c, 'inputs': i}; m = STYLES[v.get('style', 'orb360')]; texte = ' '.join(x for x in (str(v.get('texte') or '').strip(), m['texte']) if x) if m['entree'] != 'ref' else consigne([a for a, _ in refs], v.get('gris'))
    if m['entree'] == 'ref' and str(v.get('texte') or '').strip(): texte = texte.replace('\n\noverall_soundscape:', '\n\nThe scene: ' + str(v['texte']).strip() + '\n\noverall_soundscape:', 1)
    g = {'1': N('UNETLoader', unet_name=noms['diffusion_models'], weight_dtype='default'), '2': N('CLIPLoader', clip_name=noms['text_encoders'], type='minimax', device='default'), '3': N('VAELoader', vae_name=noms['vae']), '4': N('LoadImage', image=photo)}
    commun = {'clip': ['2', 0], 'vae': ['3', 0], 'prompt': texte, 'width': m.get('cote', COTE), 'height': m.get('cote', COTE), 'length': m.get('images', IMAGES)}; M, C_ = ['1', 0], ['5', 0]
    if m['entree'] == 'ref': g['5'] = N('MiniMaxH3ReferenceToVideo', **commun, **{'ref_image_size': 'match', 'ref_images.ref_image_0': ['4', 0]}, **{f'ref_images.ref_image_{i + 1}': [f'2{i}', 0] for i in range(len(refs))}); g |= {f'2{i}': N('LoadImage', image=f) for i, (_, f) in enumerate(refs)}
    else: g['5'] = N('MiniMaxH3ImageToVideo', **commun, first_frame=['4', 0], **({'last_frame': ['4', 0]} if m['entree'] == 'bornes' else {}))
    if m['entree'] == 'dos': g |= {'14': N('LoadImage', image=dos), '15': N('MiniMaxH3AddGuide', positive=['5', 0], vae=['3', 0], latent=['5', 1], image=['14', 0], frame_idx=IMAGES // 2)}; C_ = ['15', 0]
    if 'loras' in noms: g['6'] = N('LoraLoaderModelOnly', model=M, lora_name=noms['loras'], strength_model=float(v['force'])); M = ['6', 0]
    if noms.get('turbo'): g |= {'16': N('LoraLoaderModelOnly', model=M, lora_name=noms['turbo'], strength_model=1.), '17': N('MiniMaxH3SigmaShift', model=['16', 0], shift_video=6., shift_audio=3.)}; M = ['17', 0]
    return g | {'7': N('RandomNoise', noise_seed=int(v['seed'])), '8': N('BasicGuider', model=M, conditioning=C_), '9': N('KSamplerSelect', sampler_name='res_multistep'),
            '10': N('BasicScheduler', model=M, scheduler='simple', steps=4 if noms.get('turbo') else int(v['etapes']), denoise=1.), '11': N('SamplerCustomAdvanced', noise=['7', 0], guider=['8', 0], sampler=['9', 0], sigmas=['10', 0], latent_image=['5', 1]),
            '12': N('VAEDecode', samples=['11', 0], vae=['3', 0]), '13': N('SaveImage', images=['12', 0], filename_prefix='tour')}


def cadre_dos(p, face):
    """photo de dos au cadre de la photo de face : meme hauteur de personne, meme sommet du crane, centree"""
    from analyse import Analyse; from photos_outils import droite; from PIL import Image
    d = droite(p).convert('RGB'); d.thumbnail((2048, 2048)); A = [personne(np.asarray(a, np.float32)) > .5 for a in Analyse({}, None).alphas('dos', [face, d])]
    def boite(a):
        y = np.flatnonzero(a.any(1)); h = y[0] + int(.12 * a.shape[0]); x = np.flatnonzero(a[y[0]:h].any(0)); return y[0], x[0], x[-1]      # sommet et largeur du crane, sans les epaules
    (y0, a0, b0), (y1, a1, b1) = map(boite, A); k = (b1 - a1) / max(b0 - a0, 1); c = k * COTE; x, y = (a1 + b1) / 2 - (a0 + b0) / 2 * k, y1 - y0 * k
    return d.crop((round(x), round(y), round(x + c), round(y + c))).resize((COTE, COTE), Image.LANCZOS)


def tete_de_face(w, l, h):
    """478 reperes (x, y, z en px) de la photo de face -> tete en metres, 18 cm du front au menton ; la focale exacte importe peu pour un angle"""
    f = 1.6 * max(l, h); Z = f * .18 / np.linalg.norm(w[10, :2] - w[152, :2]); z = Z + w[:, 2] * Z / f; return np.c_[(w[:, :2] - [l / 2, h / 2]) / f * z[:, None], z]


def angles(face, photos, S):
    """[(tour de la tete en degres, reperes 2D, image)] des photos ou le visage est lu et ressemble a celui de face"""
    import banc, relief_photos as RP; from photos_outils import droite, grand, visages
    a = droite(face); a.thumbnail((2048, 2048)); w = grand(visages([a])[0]); R = []
    if w is None: raise ValueError('visage non repéré sur la photo de face')
    Q = tete_de_face(w, *a.size)
    for i, p in enumerate(photos):
        try: q, (h, l) = banc.temoin_reperes(Path(p), S / f'ref_{i}'); M = RP.mesure(Q, [{'L': q, 'taille': (l, h), 'f': None}])
        except ValueError: print(f'photo {i + 2} ignorée : visage non lu', flush=True); continue
        finally: shutil.rmtree(S / f'ref_{i}', ignore_errors=True)
        if M['reste_avant'][0] > RP.MAUVAIS: print(f'photo {i + 2} ignorée : ne correspond pas au visage de face', flush=True); continue
        R.append((M['tours'][0], np.asarray(q, float)[:, :2], droite(p)))
    return R


def choix_refs(L, n, ecart=20.):
    """n photos les plus de profil, separees d'au moins `ecart` degres entre elles et de la face ; L : [(tour, ...)]"""
    R = []
    for x in sorted(L, key=lambda x: -abs(x[0])):
        if len(R) < n and abs(x[0]) >= ecart and all(abs(x[0] - y[0]) >= ecart for y in R): R.append(x)
    return R


def recadre(im, w, part, cote):
    """carre `part` fois plus haut que le visage, comme la photo de face ; hors de l'image : gris"""
    from PIL import Image
    b, t = w[:, 1].max(), w[:, 1].min(); c = part * (b - t); x, y = w[:, 0].mean() - c / 2, (b + t) / 2 - .47 * c; o = Image.new('RGB', (round(c),) * 2, (GRIS,) * 3); o.paste(im.convert('RGB'), (-round(x), -round(y))); return o.resize((cote, cote), Image.LANCZOS)


def peau(im, w):
    """couleur mediane du visage, en lumiere lineaire"""
    import cv2; a = np.asarray(im.convert('RGB')); m = np.zeros(a.shape[:2], np.uint8); cv2.fillConvexPoly(m, cv2.convexHull(np.float32(w[:, :2])).astype(np.int32), 1); return np.median((a[m > 0] / 255.) ** 2.2, 0)


def accorde(im, w, cible):
    """la photo ramenee a la teinte de peau de la face, sans quoi sa lumiere colore le tour genere ; un gain par canal, borne"""
    g = np.clip(cible / np.maximum(peau(im, w), 1e-3), .4, 2.5); a = (np.asarray(im.convert('RGB')) / 255.) ** 2.2 * g; from PIL import Image; return Image.fromarray((np.clip(a, 0, 1) ** (1 / 2.2) * 255).round().astype(np.uint8))


def visage_au_dos(I, A):
    """numeros des images de l'arriere (plus de 115 degres de la face) ou un visage se lit : une reference y est reapparue"""
    from photos_outils import visages
    k = [i for i, a in enumerate(A) if abs((a + 180) % 360 - 180) > 115][::3]; return [i for i, v in zip(k, visages([I[i] for i in k])) if len(v)]


def sur_gris(I):
    """(images, masques) : la personne seule sur le fond gris de l'entrainement"""
    import cv2; from analyse import Analyse; from PIL import Image
    M = [cv2.resize(personne(np.asarray(m, np.float32)), i.size) for i, m in zip(I, Analyse({}, None).alphas('refs', I))]; return [Image.fromarray((np.asarray(i, np.float32) * m[..., None] + GRIS * (1 - m[..., None])).round().astype(np.uint8)) for i, m in zip(I, M)], M


def contour_suivi(im, m):
    """part commune entre la personne generee (tout ce qui differe du fond) et la silhouette demandee"""
    a = np.asarray(im.convert('RGB'), float); c = np.r_[a[:20, :20].reshape(-1, 3), a[:20, -20:].reshape(-1, 3)]; d = np.abs(a - np.median(c, 0)).max(2) > 22; return float((d & m).sum() / max((d | m).sum(), 1))


def dos_inverse(face, masque, graine=4):
    """image de dos inventee : le contour de face retourne guide FLUX 3 Klein. (image, contour suivi) ; None si le modele manque ou si le contour n'est pas tenu.
    Le miroir n'est exact que si l'appareil est loin : c'est une bonne approximation, pas une mesure"""
    import agrandir as A, comfy_local; from PIL import Image
    n = A.poids('klein3'); N = lambda c, **i: {'class_type': c, 'inputs': i}; m = masque[:, ::-1] > .5
    if comfy_local.absents() or not all(n[d] for d in ('diffusion_models', 'text_encoders', 'vae')): print('dos non généré : FLUX 3 Klein absent', flush=True); return None
    with comfy_local.Comfy('seedvr2') as C:
        face.save(C.D / 'entree/face.png'); Image.fromarray(np.where(m, 40, GRIS).astype(np.uint8)).convert('RGB').save(C.D / 'entree/contour.png'); R = []
        for g in (graine, graine + 1):
            G = {'1': N('UNETLoader', unet_name=n['diffusion_models'], weight_dtype='default'), '2': N('CLIPLoader', clip_name=n['text_encoders'], type='flux3', device='default'), '3': N('VAELoader', vae_name=n['vae']), '4': N('LoadImage', image='face.png'), '5': N('LoadImage', image='contour.png'),
                 '6': N('CLIPTextEncode', clip=['2', 0], text=DOS), '7': N('ConditioningZeroOut', conditioning=['6', 0]), '8': N('ReferenceMultiLatent', **{'positive': ['6', 0], 'negative': ['7', 0], 'vae': ['3', 0], 'resolution': 'keep resolution', 'images.image0': ['4', 0], 'images.image1': ['5', 0]}),
                 '9': N('KSampler', model=['1', 0], positive=['8', 0], negative=['8', 1], latent_image=['8', 2], seed=g, steps=16, cfg=1., sampler_name='euler', scheduler='simple', denoise=1.), '10': N('VAEDecode', samples=['9', 0], vae=['3', 0]), '11': N('SaveImage', images=['10', 0], filename_prefix='dos')}
            with Image.open(C.execute(C.complete(G), '11')[0]) as o: o = o.convert('RGB').resize(face.size, Image.LANCZOS)
            R.append((o, contour_suivi(o, m)))
            if R[-1][1] > .9: break
    o, k = max(R, key=lambda x: x[1]); print(f'dos généré : contour suivi à {100 * k:.0f} %' + ('' if k > .8 else ', trop peu : écarté'), flush=True); return (o, k) if k > .8 else None


def prepare_refs(face, w, part, photos, dos, dos_auto, S):
    """(face sur gris, [(angle horaire, image)]) ; une vraie photo de dos passe avant le dos invente"""
    L = choix_refs(angles(S / 'entree_face.png', photos, S), REFS - bool(dos or dos_auto)); cote = face.size[0]; from photos_outils import droite; cible = peau(droite(S / 'entree_face.png'), w); I, M = sur_gris([face] + [recadre(accorde(im, q, cible), q, part, cote) for _, q, im in L]); R = [((-t) % 360, i) for (t, _, _), i in zip(L, I[1:])]
    if dos: R.append((180., sur_gris([cadre_dos(dos, face).resize((cote, cote))])[0][0]))
    elif dos_auto and (x := dos_inverse(I[0], M[0])): R.append((180., x[0]))
    R.sort(key=lambda x: x[0])                                             # numerotees dans l'ordre du tour, comme a l'entrainement
    (S / 'refs').mkdir(exist_ok=True); [i.save(S / f'refs/{round(a):03d}.png') for a, i in R]; print('références : ' + (', '.join(f'{a:.0f}°' for a, _ in R) or 'aucune'), flush=True); return I[0], R


PENCHE = 45     # au-dela, le tour genere puis la pose echouent


def penche(w):
    """inclinaison de la ligne des yeux sur l'image, en degres ; 0 : tete droite"""
    from facelift_tete import YEUX
    d, g = (w[i, :2].mean(0) for i in YEUX); return float(np.degrees(np.arctan2(g[1] - d[1], g[0] - d[0])))


def tour(E, S, v):
    """E : photo_000.png, la face ; les autres photo_*.png deviennent des references"""
    import comfy_local; from facelift_tete import reperes; from memoire import ram; from PIL import Image
    v = {'seed': 4, 'etapes': 20, 'force': 1., 'style': 'orb360', 'turbo': False, 'dos': '', 'refs': [], 'dos_auto': False, 'gris': False, **v}
    if v['refs'] == 'photos': v['refs'] = [f.as_posix() for f in sorted(E.glob('photo_*.png'))[1:]]
    if v['style'] not in STYLES: raise ValueError('style d’orbite inconnu')
    if a := manque(v['style'], v['turbo']): raise ValueError(' ; '.join(a))
    m = STYLES[v['style']]; p = E / 'photo_000.png'; j = S / 'reperes.json'; j.write_text(json.dumps({'entree': {'photo': p.as_posix(), 'dossier': S.as_posix()}}), encoding='utf-8')
    r = subprocess.run([RAC + '/Face3D/venv-mp/Scripts/python.exe', '-I', str(T / 'mp_vue.py'), str(j)], capture_output=True, text=True, errors='replace')
    if not (S / 'mp.json').is_file(): raise ValueError('visage non repéré sur la photo : ' + (r.stdout + r.stderr)[-200:])
    cote = m.get('cote', COTE); w = reperes(S / 'mp.json'); R = []
    with Image.open(p) as im: x, y, c = cadre(w, *im.size); im = im.convert('RGB').crop((x, y, x + c, y + c)).resize((cote, cote), Image.LANCZOS)
    (S / 'mp.json').unlink()
    if abs(a := penche(w)) > PENCHE: raise ValueError(f'visage penché de {abs(a):.0f}° : redresser la photo, la tête doit être droite')
    im.save(S / 'recadre.png')
    if m['entree'] == 'ref' and (v['refs'] or v['dos'] or v['dos_auto'] or v['gris']):
        shutil.copy2(p, S / 'entree_face.png'); im, R = prepare_refs(im, w, c / np.ptp(w[:, 1]), v['refs'], v['dos'], v['dos_auto'], S); v['gris'] = True; (S / 'entree_face.png').unlink(); import gc, torch; gc.collect(); torch.cuda.empty_cache()
    if m['entree'] == 'dos':
        if not v['dos'] or not Path(v['dos']).is_file(): raise ValueError('ce style demande une photo de dos')
        cadre_dos(v['dos'], im).save(S / 'dos.png')
    def veille():
        if (ram(True)[1] or 1e9) < 3000: raise ValueError('mémoire vive presque pleine : fermer des programmes puis relancer')
    with comfy_local.Comfy(options=('--cache-none',)) as C:
        im.save(C.D / 'entree/photo.png'); F = [(a, f'ref{i}.png') for i, (a, _) in enumerate(R)]; [i.save(C.D / 'entree' / f) for (_, i), (_, f) in zip(R, F)]; noms = {d: comfy_local.cherche(d, f) for d, f in m['modeles'].items()} | ({'turbo': comfy_local.cherche('loras', m['turbo'])} if v['turbo'] else {})
        if m['entree'] == 'dos': shutil.copy2(S / 'dos.png', C.D / 'entree/dos.png')
        for g in (v['seed'], v['seed'] + 1) if R else (v['seed'],):
            L = C.execute(C.complete(graphe({**v, 'seed': g}, 'photo.png', noms, 'dos.png', F)), '13', veille)
            if not R or not visage_au_dos([Image.open(f).convert('RGB') for f in L], [k / (len(L) - 1) * 360 for k in range(len(L))]): break
            print('un visage est apparu au dos de la tête : ' + ('autre tirage' if g == v['seed'] else 'abandon'), flush=True)
        else: raise ValueError('une photo de référence est réapparue au dos de la tête : retirer une photo ou le dos inventé')
        (S / 'tour').mkdir()
        for i, f in enumerate(L): shutil.move(f, S / f'tour/{i:03d}.png')
    print(f'OK tour : {len(L)} images', flush=True)


def arc(n, avant, apres):
    """images du tour entre -avant et +apres degres, la photo etant a 0 ; la derniere image du tour refait la premiere"""
    m = n - 1; a, b = round(-min(avant, 360) / 360 * m), round(min(apres, 360) / 360 * m); b = min(b, a + m - 1) if b - a >= m else b
    return [(i % m, round(i / m * 360, 2)) for i in range(a, b + 1)]


def seule(I):
    """personne seule sur fond blanc, image par image : le decor invente ne trompe plus les moteurs 3D"""
    from analyse import Analyse; from facelift_tete import sur_blanc; from PIL import Image
    M = Analyse({}, None).alphas('orbite', I); return [Image.fromarray(sur_blanc(np.asarray(i, np.float32), personne(np.asarray(m, np.float32)))) for i, m in zip(I, M)]


def video(P, S, v):
    """video et images d'un arc choisi. Le tour entier est toujours genere : le modele ne sait faire que lui"""
    import imageio_ffmpeg; from PIL import Image; from photos_outils import droite; v = {k: x for k, x in v.items() if x not in ('', None)}
    av, ap, t = float(v.get('avant', 180)), float(v.get('apres', 180)), int(v.get('taille', COTE)) // 2 * 2
    if not (0 <= av <= 360 and 0 <= ap <= 360 and av + ap >= 3 and 256 <= t <= 2048): raise ValueError('angles ou taille hors limites')
    E = S / 'entrees'; E.mkdir(parents=True); droite(P).save(E / 'photo_000.png'); tour(E, S, {k: v[k] for k in ('seed', 'etapes', 'force', 'style', 'turbo', 'texte', 'dos', 'refs', 'dos_auto') if k in v} | {'gris': bool(v.get('sans_fond'))}); L = sorted((S / 'tour').glob('*.png')); L = L[::-1] if STYLES[v.get('style', 'orb360')].get('envers') else L; A = arc(len(L), av, ap); (S / 'images').mkdir()
    I = [Image.open(L[i]).convert('RGB') for i, _ in A]
    if v.get('sans_fond'): I = seule(I)
    if (g := v.get('agrandi')) and t > I[0].width: import agrandir; I = agrandir.images(I, g, t / I[0].width, t, .5, video=True)
    w = imageio_ffmpeg.write_frames(str(S / 'orbite.mp4'), (t, t), fps=24, codec='libx264', quality=8, macro_block_size=2, output_params=['-movflags', '+faststart']); w.send(None)
    for k, im in enumerate(I):
        im = im if im.size == (t, t) else im.resize((t, t), Image.LANCZOS); im.save(S / f'images/{k:03d}.jpg', quality=95); w.send(im.tobytes())
    w.close(); (S / 'orbite.json').write_text(json.dumps({'images': len(A), 'angles': [a for _, a in A], 'taille': t, 'genere': Image.open(L[0]).width, 'references': [int(f.stem) for f in sorted((S / 'refs').glob('*.png'))], **{k: x for k, x in v.items() if k not in ('dos', 'refs')}}), encoding='utf-8'); shutil.rmtree(S / 'tour'); shutil.rmtree(E); print(f'OK orbite : {len(A)} images', flush=True)


def choisies(n, k):
    """k images reparties sur le tour ; la derniere refait la premiere, elle est ecartee"""
    return np.linspace(0, n - 1, k + 1).round().astype(int)[:k]


def personne(m):
    """le plus grand morceau du masque : une personne derriere ne reste pas"""
    from facelift_tete import morceau; import cv2
    n, l, s, _ = cv2.connectedComponentsWithStats((m > .5).astype(np.uint8))
    if n < 2: raise ValueError('personne introuvable sur une vue générée')
    y, x = np.argwhere(l == 1 + s[1:, 4].argmax())[0]; return morceau(m, (x, y))


def detoure(S, k):
    from analyse import Analyse; from facelift_tete import sur_blanc; from PIL import Image
    L = sorted((S / 'tour').glob('*.png')); F = choisies(len(L), k); D = S / 'scene/images'; D.mkdir(parents=True); I = [Image.open(L[f]).convert('RGB').resize((CADRE, CADRE), Image.LANCZOS) for f in F]
    M = [personne(np.asarray(m, np.float32)) for m in Analyse({}, None).alphas('tour', I)]
    for f, i, m in zip(F, I, M): Image.fromarray(sur_blanc(np.asarray(i, np.float32), m)).save(D / f'{f:04d}.png')
    np.savez_compressed(S / 'masques.npz', images=F, m=np.uint8(np.stack(M) * 255)); print(f'OK {len(F)} vues detourees', flush=True)


def cameras(j):
    """{image: (monde -> camera, K)} ; InfiniSplat ecrit camera -> monde"""
    K = {int(x['camera_id']): np.array(x['matrix'], float) for x in j['intrinsics']}; return {int(x['camera_id']): (np.linalg.inv(np.array(x['matrix'], float)), K[int(x['camera_id'])]) for x in j['extrinsics']}


def dehors(X, C, F, M, marge=4):
    """nombre de vues ou chaque point tombe sur le fond, a plus de `marge` px de la personne"""
    import cv2
    n, vu = np.zeros((2, len(X)), int); u8 = np.ones((2 * marge + 1,) * 2, np.uint8)
    for f, m in zip(F, M):
        V, K = C[int(f)]; q = X @ V[:3, :3].T + V[:3, 3]; h, l = m.shape; z = q[:, 2]; u = q[:, :2] / np.maximum(z, 1e-6)[:, None] * [K[0, 0], K[1, 1]] + K[:2, 2]; i = np.floor(u).astype(int); d = (z > 0) & np.all((i >= 0) & (i < [l, h]), 1); i = np.clip(i, 0, [l - 1, h - 1])
        fond = cv2.dilate(m, u8)[i[:, 1], i[:, 0]] < 77; n += d & fond; vu += d & ~fond
    return n, vu


def gardes(X, C, F, M, marge=12, colle=.005):
    """noyau : moins de trois vues sur le fond a `marge` px pres. S'y ajoutent les splats vus sur le fond dans moins de la moitie des vues s'ils touchent
    le noyau (`colle` : part de la taille du sujet) : sans eux le visage est troue, les vues generees ne se superposant pas exactement ; sans la distance, des copies decalees restent."""
    from scipy.spatial import cKDTree
    k = len(F) / 2; n, vu = dehors(X, C, F, M); n2, vu2 = dehors(X, C, F, M, marge); g = (n2 < 3) & (vu2 >= k); e = np.flatnonzero(~g & (n < k) & (vu >= k))
    if g.any() and len(e): N = X[g]; T = np.linalg.norm(np.percentile(N, 95, 0) - np.percentile(N, 5, 0)); g[e[cKDTree(N).query(X[e], workers=-1)[0] < colle * T]] = True
    return g


def nettoie(S, garde_tour=False):
    """retire le fond blanc reconstruit : voir gardes()"""
    from plyfile import PlyData, PlyElement; from PIL import Image
    B = S / 'brut/scene'; v = PlyData.read(str(B / 'gaussians.ply'), mmap=False)['vertex'].data; C = cameras(json.loads((B / 'cameras.json').read_text(encoding='utf-8')))
    with np.load(S / 'masques.npz') as z: F, M = z['images'], z['m']
    g = gardes(np.c_[v['x'], v['y'], v['z']].astype(float), C, F, M)
    if g.sum() < 20000: raise ValueError('presque tous les splats sont hors de la personne : le tour généré n’est pas cohérent, changer la graine')
    PlyData([PlyElement.describe(v[g].copy(), 'vertex')]).write(str(S / 'gaussians.ply')); shutil.copy2(B / 'cameras.json', S / 'cameras.json'); (S / 'vues').mkdir()
    for f in F: Image.open(S / f'tour/{f:03d}.png').convert('RGB').save(S / f'vues/{f:03d}.jpg', quality=94)
    for d in ('brut', 'scene', 'tour')[:2 if garde_tour else 3]: shutil.rmtree(S / d)      # l'entrainement relit le tour, puis l'efface
    print(f'OK {int(g.sum())} splats gardes sur {len(g)}', flush=True)


def visage(S, depot=None):
    """comme facelift_tete.visage, dans la camera de la vue 0, celle de la vraie photo"""
    from facelift_tete import leve; from PIL import Image
    V, K = cameras(json.loads((S / 'cameras.json').read_text(encoding='utf-8')))[0]; k = Image.open(S / 'recadre.png').width / CADRE; return leve(S, S / 'recadre.png', S / 'gaussians.ply', V, np.diag(K)[:2] * k, K[:2, 2] * k)


def principal(a):
    import facelift_tete as f; nom = 'tete_orbite360'
    if a[0] == 'tour': tour(Path(a[1]), Path(a[2]), json.loads(a[3]) if len(a) > 3 else {})
    elif a[0] == 'video': video(Path(a[1]), Path(a[2]), json.loads(a[3]) if len(a) > 3 else {})
    elif a[0] == 'detoure': detoure(Path(a[1]), int(a[2]))
    elif a[0] == 'nettoie': nettoie(Path(a[1]), a[2:] == ['garde-tour'])
    elif a[0] == 'pose': f.pose(Path(a[1]), Path(a[2]), None, a[4] if len(a) > 4 else nom + '.ply', visage, 'Orbite 360')
    elif a[0] == 'redresse': f.redresse(Path(a[1]), None, visage, nom, 'Orbite 360')
    else: sys.exit(__doc__)


if __name__ == '__main__':
    try: principal(sys.argv[1:] or [''])
    except ValueError as x: sys.exit(f'Orbite 360 : {x}')
