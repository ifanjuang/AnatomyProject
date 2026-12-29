"""Corps Anny (Naver, code Apache 2.0, donnees CC0) regle par des curseurs, a la place de SAM-3D-Body.

usage : anny_corps.py --installer                                    worker : cree <ATELIER_RACINE>/Engines/anny/venv
        anny_corps.py <config.json> <sortie> [--stature-cm 175]       venv Anny : corps_anny.obj, .npz et .json
        anny_corps.py --raccord <sortie> <dossier corps> <dossier tete>   worker : corps.glb dans le repere de la tete

Adultes seulement : l'age d'Anny descend jusqu'au nourrisson, le curseur est donc donne en annees, a partir de
18, parce que l'atelier pose sous la tete d'une personne un corps nu. Avec --stature-cm, le curseur « taille » est calcule
pour atteindre cette stature.
"""
import argparse, json, os, subprocess, sys
from pathlib import Path

T = Path(__file__).parent; sys.path.insert(0, str(T))
from chemins import RAC, moteur

ENV = Path(moteur('anny')) / 'venv'; MARQUE = ENV / 'atelier-installe'
os.environ.setdefault('ANNY_CACHE_DIR', RAC + '/models/anny')      # donnees du modele : avec les autres poids, pas dans le profil Windows
TORCH = ['torch==2.7.1']; INDEX = 'https://download.pytorch.org/whl/cpu'
PAQUETS = ['anny==0.6.2', 'numpy==2.2.6', 'packaging==25.0', 'roma==1.8.1', 'warp-lang==1.9.1', 'pillow==11.3.0', 'pyyaml==6.0.2', 'requests==2.32.5', 'safetensors==0.6.2', 'trimesh==4.8.3']
# age en annees -> curseur d'Anny (reperes du modele : anny.shape_distribution, 0.67 y vaut 16 ans, 0.77 vaut 18)
ANS, AGE = (18, 64, 110), (.77, .83, 1.)
# curseur -> (nom Anny, minimum, maximum, depart)
# 0 a 1 = plage du modele ; de -0.5 a 1.5 le modele extrapole (extrapolate_phenotypes). Age : jamais sous 18 ans.
CURSEURS = {'anny_genre': ('gender', -.5, 1.5, .5), 'anny_age': ('age', 18, 110, 25), 'anny_muscle': ('muscle', -.5, 1.5, .5), 'anny_poids': ('weight', -.5, 1.5, .5),
            'anny_taille': ('height', -.5, 1.5, .5), 'anny_proportions': ('proportions', -.5, 1.5, .5), 'anny_poitrine': ('cupsize', -.5, 1.5, .5), 'anny_fermete': ('firmness', -.5, 1.5, .5),
            'anny_afrique': ('african', 0, 1, .5), 'anny_asie': ('asian', 0, 1, .5), 'anny_europe': ('caucasian', 0, 1, .5)}

# retouches du visage (etape Conversion) : curseur -> reglage local d'Anny, de -1 a 1, 0 = rien
VISAGE = {'anny_nez_largeur': 'nose-scale-horiz-incr', 'anny_nez_longueur': 'nose-scale-vert-incr', 'anny_nez_saillie': 'nose-scale-depth-incr', 'anny_nez_bosse': 'nose-hump-incr',
          'anny_bouche_largeur': 'mouth-scale-horiz-incr', 'anny_levre_sup': 'mouth-upperlip-volume-incr', 'anny_levre_inf': 'mouth-lowerlip-volume-incr', 'anny_front': 'forehead-trans-forward',
          'anny_menton_saillie': 'chin-prominent-incr', 'anny_menton_largeur': 'chin-width-incr', 'anny_menton_hauteur': 'chin-height-incr', 'anny_machoire': 'chin-bones-incr'}


# squelettes proposes a l'export (memes sommets pour les trois) : nom Anny -> libelle
RIGS = {'anny': 'Anny', 'mixamo': 'Mixamo', 'game_engine': 'moteur de jeu'}


def python():
    return ENV / ('Scripts/python.exe' if sys.platform == 'win32' else 'bin/python')


def pret():
    return MARQUE.is_file() and python().is_file()


def installer(lance=subprocess.run):
    MARQUE.unlink(missing_ok=True)
    for c in ([sys.executable, '-m', 'venv', str(ENV)], [str(python()), '-m', 'pip', 'install', '--index-url', INDEX, *TORCH], [str(python()), '-m', 'pip', 'install', *PAQUETS]):
        print('$ ' + subprocess.list2cmdline(c), flush=True)
        if lance(c).returncode: sys.exit('installation d’Anny interrompue : voir le message ci-dessus, puis relancer')
    ENV.mkdir(parents=True, exist_ok=True); MARQUE.write_text(' '.join(TORCH + PAQUETS), encoding='utf-8'); print('OK Anny installe')


def reglages(valeurs):
    """valeurs de l'etape Conversion (corps et visage), bornees ; une cle inconnue est refusee"""
    bornes = {**{k: v[1:3] for k, v in CURSEURS.items()}, **{k: (-1, 1) for k in VISAGE}}
    if inconnues := set(valeurs or {}) - set(bornes): raise ValueError(f'reglage inconnu : {sorted(inconnues)[0]}')
    return {k: min(max(float(v), bornes[k][0]), bornes[k][1]) for k, v in (valeurs or {}).items()}


def phenotypes(config):
    """curseurs de la page, bornes, l'age converti des annees vers l'echelle d'Anny"""
    p = {nom: min(max(float(config.get(k, d)), mi), ma) for k, (nom, mi, ma, d) in CURSEURS.items()}
    i = 0 if p['age'] <= ANS[1] else 1
    p['age'] = AGE[i] + (AGE[i + 1] - AGE[i]) * (p['age'] - ANS[i]) / (ANS[i + 1] - ANS[i])
    return p


def genere(config, sortie, stature_cm=None, rig=False):
    """rig=True (etape Conversion) : yeux, retouches du visage, squelette et poids en plus"""
    import numpy as np, torch, anny, anny.anthropometry
    m = anny.Anny(phenotypes='all', local_changes=list(VISAGE.values()) if rig else 'none', extrapolate_phenotypes=True)
    mesure = anny.anthropometry.Anthropometry(m); p = phenotypes(config)
    visage = {nom: min(max(float(config.get(k, 0)), -1), 1) for k, nom in VISAGE.items()} if rig else {}
    t = lambda d: {k: torch.tensor([v], dtype=torch.float32) for k, v in d.items()}

    def corps(p, v=None): return m(phenotype_kwargs=t(p), **({'local_changes_kwargs': t(v)} if v else {}))
    if stature_cm:                                                  # la stature croit avec le curseur : dichotomie
        a, b = CURSEURS['anny_taille'][1:3]
        for _ in range(15):
            p['height'] = (a + b) / 2
            h = 100 * float(mesure(corps(p)['rest_vertices'])['height'])
            a, b = (p['height'], b) if h < stature_cm else (a, p['height'])
    ref = corps(p); o = corps(p, visage) if rig else ref; V0 = o['rest_vertices'][0]; mes = {k: float(v) for k, v in mesure(o['rest_vertices']).items()}
    haut = lambda v: np.asarray(v, float)[..., [0, 2, 1]] * [1, 1, -1]            # Anny : z en haut, visage vers -y
    V = haut(V0.numpy()); os_ = {n: haut(o['rest_bone_heads'][0, i].numpy()) for i, n in enumerate(m.bone_labels)}
    T_ = m.faces.numpy(); UVt = m.texture_coordinates.numpy()[m.face_texture_coordinate_indices.numpy()]
    yeux = (os_['eye.L'] + os_['eye.R']) / 2; taille = mes['height'] / 1.7
    # bouche : sommet le plus en avant, au milieu, 7 cm sous les yeux (l'atelier place l'origine entre yeux et levres)
    zone = (np.abs(V[:, 0]) < .012 * taille) & (np.abs(V[:, 1] - (yeux[1] - .07 * taille)) < .015 * taille)
    bouche = V[zone][V[zone, 2].argmax()] if zone.any() else yeux - [0, .07 * taille, 0]
    S = Path(sortie); S.mkdir(parents=True, exist_ok=True)
    plus = {}
    if rig:
        def squelette(m, o):
            M = o['rest_bone_poses'][0].numpy().astype(float); base = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], float)
            M[:, :3] = base @ M[:, :3]                              # os dans le meme repere que les sommets
            return dict(M=M, parents=np.array(m.bone_parents), os=np.array(m.bone_labels), poids=m.vertex_bone_weights.numpy(), indices=m.vertex_bone_indices.numpy())
        plus = dict(Vref=haut(ref['rest_vertices'][0].numpy()), **squelette(m, o))      # recalage : toujours sur le rig d'Anny
        choix = config.get('rig', 'anny')
        if choix not in RIGS: raise ValueError(f'squelette inconnu : {choix}')
        if choix != 'anny':
            m2 = anny.Anny(rig=choix, phenotypes='all', local_changes=list(VISAGE.values()), extrapolate_phenotypes=True)
            o2 = m2(phenotype_kwargs=t(p), local_changes_kwargs=t(visage))
            if not np.allclose(haut(o2['rest_vertices'][0].numpy()), V, atol=1e-6): raise ValueError(f'le rig {choix} ne suit pas les memes sommets')
            plus |= {'exp_' + k: v for k, v in squelette(m2, o2).items()}
    np.savez(S / 'corps_anny.npz', V=V, T=T_, UVt=UVt, cou=os_['neck01'][1], origine=(yeux + bouche) / 2, yeux=np.stack([os_['eye.L'], os_['eye.R']]), **plus)
    lignes = [f'v {x:.6f} {y:.6f} {z:.6f}' for x, y, z in V - [0, V[:, 1].min(), 0]] + [f'vt {u:.6f} {v:.6f}' for u, v in UVt.reshape(-1, 2)]
    lignes += [f'f {a + 1}/{3 * i + 1} {b + 1}/{3 * i + 2} {c + 1}/{3 * i + 3}' for i, (a, b, c) in enumerate(T_)]
    (S / 'corps_anny.obj').write_text('\n'.join(lignes) + '\n', encoding='utf-8')
    bilan = {'curseurs': p, 'stature_cm': round(100 * mes['height'], 1), 'masse_kg': round(mes['mass'], 1), 'tour_taille_cm': round(100 * mes['waist_circumference'], 1)}
    (S / 'corps_anny.json').write_text(json.dumps(bilan, indent=1), encoding='utf-8')
    return bilan


def tete_du_corps(z):
    """triangles de la peau (sans yeux, dents ni langue : la tete de la personne a les siens) et masque de la tete d'Anny"""
    import numpy as np
    from conversion_anny import composantes
    V, F = z['V'], z['T']; c = composantes(F, len(V)); peau = c == np.bincount(c).argmax()
    return F[peau[F].all(1)], peau & (V[:, 1] > float(z['cou']) + .02) & (np.abs(V[:, 0]) < .2)      # au-dessus du cou, pres de l'axe (pas les bras)


def raccord(sortie, dossier, tete):
    import numpy as np, raccord_cou
    z = np.load(Path(sortie) / 'corps_anny.npz'); F, t = tete_du_corps(z)
    raccord_cou.ecrit(dossier, tete, z['V'], F, t, list(z['yeux']), 'anny')


def principal(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('entrees', nargs='*'); ap.add_argument('--installer', action='store_true'); ap.add_argument('--raccord', action='store_true'); ap.add_argument('--stature-cm', type=float); ap.add_argument('--rig', action='store_true')
    a = ap.parse_args(argv)
    if a.installer: return installer()
    if len(a.entrees) != (3 if a.raccord else 2): ap.error('--raccord : corps, dossier de sortie, tete ; sinon deux chemins')
    if a.raccord: raccord(*a.entrees); return print('OK raccord Anny')
    b = genere(json.loads(Path(a.entrees[0]).read_text(encoding='utf-8')), a.entrees[1], a.stature_cm, a.rig)
    print(f"stature {b['stature_cm']} cm, masse estimee {b['masse_kg']} kg, tour de taille {b['tour_taille_cm']} cm\nOK corps Anny")


if __name__ == '__main__':
    principal()
