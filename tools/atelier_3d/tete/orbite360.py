"""Orbite 360 : une photo -> tour complet genere (MiniMax H3, LoRA ORB360, par ComfyUI local) -> splats (InfiniSplat v3). worker, -I.
usage : orbite360.py tour <entrees> <sortie> [reglages json]      photo_000.png -> <sortie>/recadre.png, tour/*.png
        orbite360.py video <photo> <sortie> [reglages json]       tour genere -> orbite.mp4, images/000.jpg..., orbite.json ; reglages : avant, apres (degres), taille (px), style, turbo, texte, dos (photo de dos), sans_fond, agrandi (methode video de agrandir.py)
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
STYLES = {'orb360': dict(modeles=MODELES, texte=TEXTE, entree='ref', turbo='minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors'),
          'fige': dict(modeles={**FL2VA, 'loras': 'minimax_h3_flf2v_lora_v1.safetensors'}, texte=FIGE, entree='bornes', envers=True, turbo='minimax_h3_fl2v_turbo_4step_v1.0_768p_comfyui_bf16.safetensors'),
          'face_dos': dict(modeles={k: v for k, v in FL2VA.items() if k != 'loras'}, texte=FACE_DOS, entree='dos', turbo='minimax_h3_fl2v_turbo_4step_v1.0_768p_comfyui_bf16.safetensors')}


def manque(style='orb360', turbo=False):
    """ce qui manque pour lancer, en clair"""
    import comfy_local
    m = STYLES[style]; F = [*m['modeles'].items()] + [('loras', m['turbo'])] * bool(turbo)
    a = comfy_local.absents(); return a or [f'modèle absent : {d}/{f}' for d, f in F if not comfy_local.cherche(d, f)]


def cadre(L, l, h):
    """carre (x0, y0, cote) autour de la tete et des epaules, dans l'image. L : reperes du visage, px"""
    b, t = L[:, 1].max(), L[:, 1].min(); c = min(3. * (b - t), l, h); x, y = L[:, 0].mean(), (b + t) / 2
    return round(float(np.clip(x - c / 2, 0, l - c))), round(float(np.clip(y - .47 * c, 0, h - c))), int(c)


def graphe(v, photo, noms, dos=None):
    """noms : {dossier de modeles: fichier}, plus 'turbo' s'il est demande"""
    N = lambda c, **i: {'class_type': c, 'inputs': i}; m = STYLES[v.get('style', 'orb360')]; texte = ' '.join(x for x in (str(v.get('texte') or '').strip(), m['texte']) if x) if m['entree'] != 'ref' else m['texte']
    if m['entree'] == 'ref' and str(v.get('texte') or '').strip(): texte = texte.replace('\n\noverall_soundscape:', '\n\nThe scene: ' + str(v['texte']).strip() + '\n\noverall_soundscape:', 1)
    g = {'1': N('UNETLoader', unet_name=noms['diffusion_models'], weight_dtype='default'), '2': N('CLIPLoader', clip_name=noms['text_encoders'], type='minimax', device='default'), '3': N('VAELoader', vae_name=noms['vae']), '4': N('LoadImage', image=photo)}
    commun = {'clip': ['2', 0], 'vae': ['3', 0], 'prompt': texte, 'width': COTE, 'height': COTE, 'length': IMAGES}; M, C_ = ['1', 0], ['5', 0]
    if m['entree'] == 'ref': g['5'] = N('MiniMaxH3ReferenceToVideo', **commun, **{'ref_image_size': 'match', 'ref_images.ref_image_0': ['4', 0]})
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


def tour(E, S, v):
    import comfy_local; from facelift_tete import reperes; from memoire import ram; from PIL import Image
    v = {'seed': 4, 'etapes': 20, 'force': 1., 'style': 'orb360', 'turbo': False, 'dos': '', **v}
    if v['style'] not in STYLES: raise ValueError('style d’orbite inconnu')
    if a := manque(v['style'], v['turbo']): raise ValueError(' ; '.join(a))
    m = STYLES[v['style']]; p = E / 'photo_000.png'; j = S / 'reperes.json'; j.write_text(json.dumps({'entree': {'photo': p.as_posix(), 'dossier': S.as_posix()}}), encoding='utf-8')
    r = subprocess.run([RAC + '/Face3D/venv-mp/Scripts/python.exe', '-I', str(T / 'mp_vue.py'), str(j)], capture_output=True, text=True, errors='replace')
    if not (S / 'mp.json').is_file(): raise ValueError('visage non repéré sur la photo : ' + (r.stdout + r.stderr)[-200:])
    with Image.open(p) as im: x, y, c = cadre(reperes(S / 'mp.json'), *im.size); im = im.convert('RGB').crop((x, y, x + c, y + c)).resize((COTE, COTE), Image.LANCZOS)
    im.save(S / 'recadre.png'); (S / 'mp.json').unlink()
    if m['entree'] == 'dos':
        if not v['dos'] or not Path(v['dos']).is_file(): raise ValueError('ce style demande une photo de dos')
        cadre_dos(v['dos'], im).save(S / 'dos.png')
    def veille():
        if (ram(True)[1] or 1e9) < 3000: raise ValueError('mémoire vive presque pleine : fermer des programmes puis relancer')
    with comfy_local.Comfy(options=('--cache-none',)) as C:
        shutil.copy2(S / 'recadre.png', C.D / 'entree/photo.png'); noms = {d: comfy_local.cherche(d, f) for d, f in m['modeles'].items()} | ({'turbo': comfy_local.cherche('loras', m['turbo'])} if v['turbo'] else {})
        if m['entree'] == 'dos': shutil.copy2(S / 'dos.png', C.D / 'entree/dos.png')
        L = C.execute(C.complete(graphe(v, 'photo.png', noms, 'dos.png')), '13', veille); (S / 'tour').mkdir()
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
    E = S / 'entrees'; E.mkdir(parents=True); droite(P).save(E / 'photo_000.png'); tour(E, S, {k: v[k] for k in ('seed', 'etapes', 'force', 'style', 'turbo', 'texte', 'dos') if k in v}); L = sorted((S / 'tour').glob('*.png')); L = L[::-1] if STYLES[v.get('style', 'orb360')].get('envers') else L; A = arc(len(L), av, ap); (S / 'images').mkdir()
    I = [Image.open(L[i]).convert('RGB') for i, _ in A]
    if v.get('sans_fond'): I = seule(I)
    if (g := v.get('agrandi')) and t > COTE: import agrandir; I = agrandir.images(I, g, t / COTE, t, .5, video=True)
    w = imageio_ffmpeg.write_frames(str(S / 'orbite.mp4'), (t, t), fps=24, codec='libx264', quality=8, macro_block_size=2, output_params=['-movflags', '+faststart']); w.send(None)
    for k, im in enumerate(I):
        im = im if im.size == (t, t) else im.resize((t, t), Image.LANCZOS); im.save(S / f'images/{k:03d}.jpg', quality=95); w.send(im.tobytes())
    w.close(); (S / 'orbite.json').write_text(json.dumps({'images': len(A), 'angles': [a for _, a in A], 'taille': t, 'genere': COTE, **{k: x for k, x in v.items() if k != 'dos'}}), encoding='utf-8'); shutil.rmtree(S / 'tour'); shutil.rmtree(E); print(f'OK orbite : {len(A)} images', flush=True)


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
    from facelift_tete import leve
    V, K = cameras(json.loads((S / 'cameras.json').read_text(encoding='utf-8')))[0]; k = COTE / CADRE; return leve(S, S / 'recadre.png', S / 'gaussians.ply', V, np.diag(K)[:2] * k, K[:2, 2] * k)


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
