"""Corps Anny (Naver, code Apache 2.0, donnees CC0) regle par des curseurs, a la place de SAM-3D-Body.

usage : anny_corps.py --installer                                    worker : cree <ATELIER_RACINE>/anny/venv
        anny_corps.py <config.json> <sortie> [--stature-cm 175]       venv Anny : corps_anny.obj, .npz et .json
        anny_corps.py --raccord <sortie> <dossier corps de la tete>   worker : corps.glb dans le repere de la tete

Adultes seulement : l'age d'Anny descend jusqu'au nourrisson, le curseur est donc donne en annees, a partir de
18, parce que l'atelier pose sous la tete d'une personne un corps nu. Avec --stature-cm, le curseur « taille » est calcule
pour atteindre cette stature.
"""
import argparse, json, subprocess, sys
from pathlib import Path

T = Path(__file__).parent; sys.path.insert(0, str(T))
from chemins import RAC

ENV = Path(RAC) / 'anny' / 'venv'; MARQUE = ENV / 'atelier-installe'
TORCH = ['torch==2.7.1']; INDEX = 'https://download.pytorch.org/whl/cpu'
PAQUETS = ['anny==0.6.2', 'numpy==2.2.6', 'roma==1.8.1', 'warp-lang==1.9.1', 'pillow==11.3.0', 'pyyaml==6.0.2', 'requests==2.32.5', 'safetensors==0.6.2', 'trimesh==4.8.3']
# age en annees -> curseur d'Anny (reperes du modele : anny.shape_distribution, 0.67 y vaut 16 ans, 0.77 vaut 18)
ANS, AGE = (18, 64, 110), (.77, .83, 1.)
# curseur -> (nom Anny, minimum, maximum, depart)
CURSEURS = {'anny_genre': ('gender', 0, 1, .5), 'anny_age': ('age', 18, 110, 25), 'anny_muscle': ('muscle', 0, 1, .5), 'anny_poids': ('weight', 0, 1, .5),
            'anny_taille': ('height', 0, 1, .5), 'anny_proportions': ('proportions', 0, 1, .5), 'anny_poitrine': ('cupsize', 0, 1, .5), 'anny_fermete': ('firmness', 0, 1, .5),
            'anny_afrique': ('african', 0, 1, .5), 'anny_asie': ('asian', 0, 1, .5), 'anny_europe': ('caucasian', 0, 1, .5)}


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


def phenotypes(config):
    """curseurs de la page, bornes, l'age converti des annees vers l'echelle d'Anny"""
    p = {nom: min(max(float(config.get(k, d)), mi), ma) for k, (nom, mi, ma, d) in CURSEURS.items()}
    i = 0 if p['age'] <= ANS[1] else 1
    p['age'] = AGE[i] + (AGE[i + 1] - AGE[i]) * (p['age'] - ANS[i]) / (ANS[i + 1] - ANS[i])
    return p


def genere(config, sortie, stature_cm=None):
    import numpy as np, torch, anny, anny.anthropometry
    m = anny.Anny(phenotypes='all'); mesure = anny.anthropometry.Anthropometry(m); p = phenotypes(config)

    def corps(p): return m(phenotype_kwargs={k: torch.tensor([v], dtype=torch.float32) for k, v in p.items()})
    if stature_cm:                                                  # la stature croit avec le curseur : dichotomie
        a, b = 0., 1.
        for _ in range(14):
            p['height'] = (a + b) / 2
            h = 100 * float(mesure(corps(p)['rest_vertices'])['height'])
            a, b = (p['height'], b) if h < stature_cm else (a, p['height'])
    o = corps(p); V0 = o['rest_vertices'][0]; mes = {k: float(v) for k, v in mesure(o['rest_vertices']).items()}
    haut = lambda v: np.asarray(v, float)[..., [0, 2, 1]] * [1, 1, -1]            # Anny : z en haut, visage vers -y
    V = haut(V0.numpy()); os_ = {n: haut(o['rest_bone_heads'][0, i].numpy()) for i, n in enumerate(m.bone_labels)}
    T_ = m.faces.numpy(); UVt = m.texture_coordinates.numpy()[m.face_texture_coordinate_indices.numpy()]
    yeux = (os_['eye.L'] + os_['eye.R']) / 2; taille = mes['height'] / 1.7
    # bouche : sommet le plus en avant, au milieu, 7 cm sous les yeux (l'atelier place l'origine entre yeux et levres)
    zone = (np.abs(V[:, 0]) < .012 * taille) & (np.abs(V[:, 1] - (yeux[1] - .07 * taille)) < .015 * taille)
    bouche = V[zone][V[zone, 2].argmax()] if zone.any() else yeux - [0, .07 * taille, 0]
    S = Path(sortie); S.mkdir(parents=True, exist_ok=True)
    np.savez(S / 'corps_anny.npz', V=V, T=T_, UVt=UVt, cou=os_['neck01'][1], origine=(yeux + bouche) / 2)
    lignes = [f'v {x:.6f} {y:.6f} {z:.6f}' for x, y, z in V - [0, V[:, 1].min(), 0]] + [f'vt {u:.6f} {v:.6f}' for u, v in UVt.reshape(-1, 2)]
    lignes += [f'f {a + 1}/{3 * i + 1} {b + 1}/{3 * i + 2} {c + 1}/{3 * i + 3}' for i, (a, b, c) in enumerate(T_)]
    (S / 'corps_anny.obj').write_text('\n'.join(lignes) + '\n', encoding='utf-8')
    bilan = {'curseurs': p, 'stature_cm': round(100 * mes['height'], 1), 'masse_kg': round(mes['mass'], 1), 'tour_taille_cm': round(100 * mes['waist_circumference'], 1)}
    (S / 'corps_anny.json').write_text(json.dumps(bilan, indent=1), encoding='utf-8')
    return bilan


def raccord(sortie, dossier):
    import numpy as np
    from gnm_corps import ecrit_raccord
    z = np.load(Path(sortie) / 'corps_anny.npz'); V, T_, cou = z['V'], z['T'], float(z['cou'])
    tete = (V[:, 1] > cou + .02) & (np.abs(V[:, 0]) < .2)                        # au-dessus du cou, pres de l'axe (pas les bras)
    ecrit_raccord(dossier, V, T_, z['UVt'], ~tete[T_].all(1), z['origine'], 'anny')


def principal(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('entrees', nargs='*'); ap.add_argument('--installer', action='store_true'); ap.add_argument('--raccord', action='store_true'); ap.add_argument('--stature-cm', type=float)
    a = ap.parse_args(argv)
    if a.installer: return installer()
    if len(a.entrees) != 2: ap.error('deux chemins attendus')
    if a.raccord: raccord(*a.entrees); return print('OK raccord Anny')
    b = genere(json.loads(Path(a.entrees[0]).read_text(encoding='utf-8')), a.entrees[1], a.stature_cm)
    print(f"stature {b['stature_cm']} cm, masse estimee {b['masse_kg']} kg, tour de taille {b['tour_taille_cm']} cm\nOK corps Anny")


if __name__ == '__main__':
    principal()
