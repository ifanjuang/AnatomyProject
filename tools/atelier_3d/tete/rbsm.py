"""Reconstruction par vidéo entière, dans les environnements externes des auteurs."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import numpy as np
from chemins import CH

MODELES = {
    'irbsm': ('iRBSM', 'irbsm_256.pth', 'deep_sdf_256.yaml'),
    'lirbsm': ('Local iRBSM (liRBSM)', 'lirbsm_576.pth', 'local_ensembled_deep_sdf_576.yaml'),
}
ETAPES = ('extract_frames', 'run_sfm', 'pick_2d_landmarks', 'align_and_prune')


def absents(m):
    local = Path(CH['LIRBSM'])
    racine = Path(CH[m.upper()])
    _, poids, config = MODELES[m]
    fichiers = [local / 'video_to_3d' / (e + '.py') for e in ETAPES]
    fichiers.append(local / 'video_to_3d/vggsfm_runner.py')
    fichiers += [racine / 'reconstruct.py', racine / 'checkpoints' / poids, racine / 'configs' / config]
    manque = [k for k in dict.fromkeys(('LIRBSM_PYTHON', m.upper() + '_PYTHON')) if not Path(CH[k]).is_file()]
    if not shutil.which('conda'): manque.append('Conda (VGGSfM)')
    return manque + [p.name for p in fichiers if not p.is_file()]


def execute(m, script, *args):
    print(f'{m} · {script}', flush=True)
    subprocess.run([CH[m.upper() + '_PYTHON'], '-u', script, *map(str, args)],
                   cwd=CH[m.upper()], check=True)


def prepare(video, dossier):
    def etape(n, *args):
        execute('lirbsm', 'video_to_3d/' + ETAPES[n] + '.py', *args)
    etape(0, video, dossier)
    etape(1, dossier)
    print('Place les six repères dans la fenêtre locale puis valide avec Entrée.', flush=True)
    etape(2, dossier / 'images')
    reperes = list(dossier.glob('*.txt'))
    if len(reperes) != 1:
        raise ValueError('Sélection annulée ou fichier de repères ambigu')
    etape(3, dossier, reperes[0])
    return reperes[0]


def reconstruit(m, dossier, cible, j):
    from plyfile import PlyData
    points = dossier / 'aligned_landmarks_3d.ply'
    options = []
    if m == 'irbsm':
        # Le modèle global lit quatre points en CSV, dans le même ordre initial.
        v = PlyData.read(str(points))['vertex']
        xyz = np.column_stack([v[c] for c in 'xyz'])
        if xyz.shape != (6, 3) or not np.isfinite(xyz).all():
            raise ValueError('Six repères 3D valides attendus')
        points = dossier / 'global.csv'
        np.savetxt(points, xyz[:4], delimiter=',')
    else:
        options = ['--latent_weight', '0.1', '--anchor_weight', '0.1']
        if j['metrique']:
            options.append('--metrical')
            if j['distanceMm']:
                options.extend(['--nipple_to_nipple_dist', j['distanceMm']])
    options.extend(['--voxel_resolution', j['resolutionRbsm']])
    sortie = dossier / m
    sortie.mkdir()
    execute(m, 'reconstruct.py', dossier / 'aligned_pt_pruned.ply', '--landmarks', points,
            '--output_dir', sortie, *options)
    mesh = sortie / 'reconstruction.ply'
    couleur = m == 'lirbsm' and j['colorise']
    if couleur:
        # Le script officiel colore en place à la racine de la scène.
        mesh = mesh.replace(dossier / mesh.name)
        if j['metrique']:
            attendu = dossier / 'scaled_aligned_landmarks_3d.ply'
            # Certaines versions ajoutent une seconde extension .ply.
            f = sortie / attendu.name
            if not f.exists(): f = sortie / (attendu.name + '.ply')
            f.replace(attendu)
        execute('lirbsm', 'video_to_3d/colorize_mesh.py', dossier)
    ply = PlyData.read(str(mesh))
    if couleur and not {'red', 'green', 'blue'} <= set(ply['vertex'].data.dtype.names):
        raise ValueError('Couleurs absentes du maillage')
    if not ply['vertex'].count or not ply['face'].count:
        raise ValueError('Maillage vide')
    mesh.replace(cible)


def analyse_video(video, moteurs, sortie, nom, j):
    resultats = []
    with tempfile.TemporaryDirectory(dir=sortie) as tmp:
        dossier = Path(tmp).resolve()
        try:
            fichier_points = prepare(video.resolve(), dossier)
            apercu = nom + '_reperes.png'
            annote(dossier, fichier_points, sortie / apercu)
        except Exception as exc:
            return [dict(moteur=m, source=video.name, erreur=f'Préparation vidéo : {exc}'[:300]) for m in moteurs]
        for m in moteurs:
            fichier = f'{nom}_{m}.ply'
            s = dict(moteur=m, source=video.name, reperes=apercu)
            try:
                reconstruit(m, dossier, sortie / fichier, j)
                echelle = 'échelle non calibrée'
                if m == 'lirbsm' and j['metrique']:
                    echelle = f"échelle selon {j['distanceMm']:g} mm" if j['distanceMm'] else 'échelle métrique estimée'
                couleur = 'colorisé' if m == 'lirbsm' and j['colorise'] else 'sans couleur'
                s.update(maillage=True, donnees=[fichier], info=f"{j['resolutionRbsm']}³ · {echelle} · {couleur}")
            except Exception as exc:
                s.update(erreur=f'{type(exc).__name__} : {exc}'[:300])
            resultats.append(s)
    return resultats


def reglages(j):
    resolution = int(j.get('resolutionRbsm', 256))
    if resolution not in (128, 256, 384, 512):
        raise ValueError('Résolution RBSM invalide')
    local = 'lirbsm' in j['moteurs']
    metrique = local and bool(j.get('metrique'))
    distance = float(j.get('distanceMm') or 0) if metrique else 0
    if not 0 <= distance <= 1000:
        raise ValueError('Distance en mm invalide')
    return dict(resolutionRbsm=resolution, metrique=metrique, distanceMm=distance,
                colorise=local and bool(j.get('colorise')))


def annote(dossier, fichier, cible):
    from PIL import Image, ImageDraw, ImageFont
    camera = fichier.name.removesuffix('_landmarks.txt')
    image = next(p for p in (dossier / 'images').iterdir()
                 if p.stem == camera and p.suffix.lower() in ('.jpg', '.png'))
    xy = np.loadtxt(fichier, delimiter=',')
    with Image.open(image) as original:
        im = original.convert('RGB')
    if xy.shape != (6, 2) or not ((xy >= 0) & (xy < im.size)).all():
        raise ValueError('Six repères dans l’image sont nécessaires')
    taille = im.size
    im.thumbnail((1200, 1200))
    dessin = ImageDraw.Draw(im)
    police = ImageFont.load_default(size=18)
    for i, (x, y) in enumerate(xy * np.array(im.size) / taille, 1):
        dessin.ellipse((x-5, y-5, x+5, y+5), fill='#ffcd38', outline='black')
        dessin.text((x+7, y-10), str(i), font=police, fill='white', stroke_width=2, stroke_fill='black')
    im.save(cible)
