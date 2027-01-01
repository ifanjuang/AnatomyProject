"""Registre des moteurs de tete : entrees, sorties, parametres (defaut, bornes) et presets ; lance aussi les moteurs externes. worker, -I.
usage : moteurs.py <dossier tete> <moteur externe, voir MOTEURS> [valeurs json] [--simuler]
Les moteurs de l'atelier (splats_choix.py) lisent leurs parametres ici. Les moteurs externes sont installes a part (chemins.py) ; leurs
sorties vont dans splats/externe/<moteur>/ et ne sont PAS calees sur la tete de l'atelier, sauf celles de POSES (FaceLift, facelift_tete.py)."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); import chemins; from chemins import CH, CUDA, RAC, WORKER; import mesures; import orbite360; import generations as registre_generations; _sys.path.pop()
import json, math, os, re, shutil, subprocess, sys, time, tempfile, threading, uuid
from pathlib import Path

PHOTOS_EXTERNES = ('principale', 'toutes')
PHOTOS_CORPS = ('corps', 'principale')                        # corps : les photos « Corps » deposees dans l'atelier
RECOLTE = {'gagavatar': 'render_results/GAGAvatar/*'}    # ces moteurs ecrivent dans leur depot


def case(cle, nom, defaut, aide=''): return {'cle': cle, 'nom': nom, 'type': 'case', 'defaut': defaut, 'aide': aide}
def choix(cle, nom, valeurs, defaut, aide=''): return {'cle': cle, 'nom': nom, 'type': 'choix', 'choix': list(valeurs), 'defaut': defaut, 'aide': aide}
def entier(cle, nom, defaut, mini, maxi, aide=''): return {'cle': cle, 'nom': nom, 'type': 'entier', 'defaut': defaut, 'min': mini, 'max': maxi, 'aide': aide}
def nombre(cle, nom, defaut, mini, maxi, aide=''): return {'cle': cle, 'nom': nom, 'type': 'nombre', 'defaut': defaut, 'min': mini, 'max': maxi, 'aide': aide}
def chemin(cle, nom, defaut='', aide=''): return {'cle': cle, 'nom': nom, 'type': 'chemin', 'defaut': defaut, 'aide': aide}


def texte_libre(cle, nom, defaut='', aide=''): return {'cle': cle, 'nom': nom, 'type': 'texte', 'defaut': defaut, 'aide': aide}


def moteur(nom, texte, entrees, sorties, duree, parametres, presets=None, externe=False, categorie='splats'):
    return {'nom': nom, 'texte': texte, 'entrees': entrees, 'sorties': sorties, 'duree': duree, 'parametres': parametres, 'presets': {'Défaut': {}, **(presets or {})}, 'externe': externe, 'categorie': categorie}


CALER = case('caler', 'Relief forcé sur notre forme (peut déchirer de côté)', False)      # point par point : note moins bien que le relief d'origine
FORCE = nombre('force_calage', 'Force du calage', .7, 0., 1., 'sans effet si le calage est décoché')
ZONES_VISAGE = (('front', 'Front'), ('yeux', 'Contour des yeux'), ('nez', 'Nez'), ('pommettes', 'Pommettes'), ('joues', 'Joues'), ('levres', 'Lèvres'), ('machoire', 'Mâchoire'), ('menton', 'Menton'))
MOTEURS = {
    'avatar': moteur('FlexAvatar', 'La plus ressemblante, cheveux compris.', 'Photos des vues de la tête (1 suffit)', 'avatar_photo.ply (splats, lumière des photos)', '2 à 4 min', [
        case('detail', 'Détail des photos sur le visage', True), case('agrandir', 'Agrandir les petites photos (détail deviné)', True),
        choix('resolution', 'Définition du détail', ('1024', '2048'), '2048', 'avec détail seulement'),
        entier('pas', 'Pas de réglage fin', 300, 0, 1000, '0 : sortie directe du réseau')],
        {'Rapide, sans détail': {'detail': False}, 'Sans détail deviné': {'agrandir': False}}),
    'sapiens': moteur('Sapiens2 5B, toutes les photos', 'Relief et couleur des photos, calés en bloc : une rotation, une échelle, une position par photo.', 'Toutes les photos (pointmaps et normales Sapiens2)', 'tete_sapiens.ply', '1 à 5 min', [
        case('affiner', 'Caler chaque photo sur la principale', True), case('image', 'Finir le calage sur les traits du visage (essai)', False, 'sourcils, yeux, nez ; accord mesuré en hausse, mais raccords parfois plus visibles'), case('contredit', 'Retirer ce qui contredit la photo principale', True),
        case('couleur', 'Accorder les couleurs entre photos', True), case('miroir', 'Côté jamais photographié : l’autre en miroir', True),
        case('normales', 'Orienter les points avec les normales 5B', True), case('fentes', 'Boucher les fentes de peau', True),
        case('definition', 'Plus de définition : 4 fois plus de points, détail deviné', False, 'environ 5 minutes ; détail inventé par l’agrandissement, jamais mesuré')],
        {'Plus de définition': {'definition': True}, 'Sans miroir': {'miroir': False}}),
    'sapiens1': moteur('Sapiens2 5B, une photo', 'La photo principale seule : très fidèle de face, vide sur les côtés. Remplace la version toutes photos.', 'Photo principale (pointmap Sapiens2) et albedo', 'tete_sapiens.ply, comble_flame.ply', '10 s', [
        CALER, case('combler', 'Combler le non-vu avec la texture', False), FORCE, entier('pas', 'Un point tous les n pixels', 2, 1, 4),
        entier('net', 'Ruptures de profondeur (fenêtre px)', 0, 0, 15, '0 : désactivé ; 1 : automatique'),
        nombre('net_saut', 'Seuil de rupture (m)', .006, .001, .03),
        case('conformer_peau_seule', 'Limiter le calage à la peau', False),
        nombre('lisse', 'Lissage par classe (pixels de grille)', 0., 0., 5.),
        nombre('rampe', 'Seuil de pente parasite (0 : désactivé)', 0., 0., 100.),
        nombre('rampe_lisse', 'Lissage du détecteur de pente', 1.5, .1, 5.),
        nombre('normale_mm', 'Lissage des normales (mm)', 0., 0., 10.),
        case('limiter_etirement', 'Limiter l’étirement des splats', False),
        nombre('etirement_max', 'Étirement maximal (empreintes pixel)', 10., 1., 100.),
        nombre('volants', 'Seuil des points volants (m ; 0 : désactivé)', 0., 0., .05),
        nombre('rasant', 'Seuil des rideaux (cosinus ; 0 : désactivé)', 0., 0., 1.),
        entier('points_comble', 'Points de comblement', 150000, 1000, 500000)],
        {'Dense, 1 point par pixel': {'pas': 1}, 'Calé et comblé (ancien réglage)': {'caler': True, 'combler': True}}),
    'sharp_natif': moteur('SHARP natif', 'Nuage natif de la photo entière : ni GNM, ni Sapiens2, ni recalage. Auto = EXIF fiable, sinon hypothèse 35 mm équiv.', 'Photo principale et focale', 'sharp_natif.ply', 'non mesurée', [texte_libre('focale', 'Focale de remplacement', '', 'vide : réglage caméra de la photo principale'), texte_libre('photo_source', 'Photo source de remplacement', '', 'vide : photo principale')], externe=True),
    'sharp': moteur('SHARP posé sur la tête', 'Une seule photo, très net de face, déformé de côté.', 'Photo principale', 'tete_sharp.ply', '20 s', [
        CALER, case('definition', 'Plus de définition : points découpés, détail de la photo', False), FORCE, nombre('marge', 'Marge autour de la tête', .25, 0., 1.)],
        {'Brut': {'caler': False}, 'Calé (ancien réglage)': {'caler': True}, 'Plus de définition': {'definition': True}}),
    'hybride': moteur('Hybride', 'Peau sur notre maillage, cheveux Sapiens2 et SHARP. Calcule aussi ces deux-là.', 'Toutes les photos, maillage et textures de la tête', 'tete_hybride.ply', '40 s', [
        case('maillage', 'Peau posée sur le maillage', True), case('cheveux_sharp', 'Cheveux SHARP au lieu de Sapiens2', False), case('couleur', 'Couleur réglée sur toutes les photos', True),
        entier('points', 'Points de peau', 800000, 100000, 2000000), nombre('dense', 'Densité près des détails', 10., 1., 30.), nombre('coque_mm', 'Coque des cheveux (mm)', 8., 0., 30.),
        entier('iterations_couleur', 'Itérations de couleur', 300, 0, 3000), nombre('lr_couleur', 'Pas d’optimisation de la couleur', .01, .0001, .1)],
        {'Léger': {'points': 400000, 'iterations_couleur': 100}, 'Cheveux SHARP': {'cheveux_sharp': True}}),
    'match': moteur('MATCH', 'Tête complète, mais plus floue et parfois tachée.', 'Toutes les photos (multi-vues)', 'tete_match.ply', '25 s', [
        case('miroir', 'Photos aussi en miroir', True)], {'Sans miroir': {'miroir': False}}),
    # melanges : partent de splats deja faits (splats_choix.SOURCES)
    'fusion': moteur('Fusion de deux splats', 'Une tête complète, avec le visage plus net d’un autre moteur.', 'Deux splats déjà créés', 'tete_fusion.ply', '30 s', [
        choix('base', 'Tête complète', ('facelift', 'avatar', 'match'), 'facelift', 'cheveux, côtés, arrière'), choix('visage', 'Visage', ('sapiens', 'sharp'), 'sapiens', 'vu de face'),
        choix('mode', 'Façon de faire', ('remplacer', 'adapter'), 'remplacer', 'adapter : les points de la tête complète restent et se déplacent'), choix('zone', 'Zone reprise', ('visage', 'visage et cheveux', 'peinte'), 'visage', 'peinte : seulement ce que le pinceau ajoute'), entier('raccord_mm', 'Largeur (mm)', 20, 1, 40), entier('decalage_mm', 'Bord rentré (mm)', 0, -8, 25), entier('douceur', 'Douceur (%)', 0, 0, 100), entier('relief', 'Relief (%)', 100, 0, 100), entier('couleur', 'Couleurs (%)', 100, 0, 100), *(entier(f'z_{z}', f'{t} (%)', 100, 0, 100, 'part prise à l’autre moteur') for z, t in ZONES_VISAGE)], categorie='mix'),
    'net': moteur('Splats plus nets', 'Détail ajouté par agrandissement (deviné), forme inchangée.', 'Des splats déjà créés, ComfyUI local', 'tete_net.ply', '2 min', [
        choix('source', 'Splats à rendre plus nets', ('fusion', 'facelift', 'avatar', 'match', 'sapiens', 'sharp'), 'facelift'), choix('modele', 'Agrandissement', ('seedvr2', 'kandinsky', 'dlss5', 'faceup', 'nomos', 'ultrasharp', 'seedvr2_7b'), 'kandinsky'),
        entier('pas', 'Pas de réglage', 500, 100, 2000)], categorie='mix'),
    'tete_corps': moteur('Tête et corps en splats', 'La tête en splats posée sur le corps, en un seul nuage.', 'Des splats de tête et le corps', 'tete_corps.ply', '30 s', [
        choix('source', 'Tête', ('avatar', 'facelift', 'fusion', 'net', 'match'), 'avatar'), case('couleur', 'Teinte du corps prise sur le cou', True), case('lumiere', 'Lumière de la photo sur le corps', True), case('habits', 'Garder les habits de la tête', False), entier('points', 'Points du corps', 700000, 100000, 2000000)], categorie='mix'),
    'uika': moteur('UIKA', 'Avatar de tête animable en une passe.', '1 à N photos sans pose ; en option une séquence de mouvement suivie par VHAP', 'uika.ply (splats au repos) ; avec un mouvement : video.mp4, frames/ RGBA, metadata.json', '1 min', [
        choix('photos', 'Photos données au moteur', PHOTOS_EXTERNES, 'toutes'), chemin('motion_dir', 'Dossier de mouvement (VHAP)', '', 'vide : la tête au repos, sans vidéo'),
        choix('camera_path', 'Caméra', ('motion', 'orbit'), 'motion'), entier('render_size', 'Taille de rendu', 512, 256, 2048), entier('render_chunk_size', 'Images par passe (0 : toutes)', 0, 0, 512, 'baisser si la mémoire manque'),
        nombre('radius_x', 'Orbite : rayon x', .35, 0., 2.), nombre('radius_y', 'Orbite : rayon y', .8, 0., 2.),
        case('save_video', 'Enregistrer la vidéo', True), case('save_frames', 'Enregistrer les images', True), case('ref_grid', 'Planche des références', False)],
        {'Tour en orbite': {'camera_path': 'orbit'}, 'Peu de mémoire': {'render_chunk_size': 16}}, externe=True),
    'facelift': moteur('FaceLift', 'Tête en splats depuis une seule photo (6 vues générées).', 'Une photo (chaque photo est traitée seule)', 'gaussians.ply, multiview.png, output.png, turntable.mp4 ; tete_facelift.ply une fois posé', '1 à 2 min', [
        choix('photos', 'Photos données au moteur', PHOTOS_EXTERNES, 'principale'), entier('seed', 'Graine', 4, 0, 2**31 - 1), nombre('guidance_scale_2D', 'Guidage des vues générées', 3., 0., 20.),
        entier('step_2D', 'Étapes de diffusion', 50, 1, 200),
        case('detourage', 'Détourer avec Sapiens2', True, 'le détourage de FaceLift garde aussi les personnes derrière'), case('poser', 'Poser sur la tête', True, 'en bloc : une rotation, une échelle, une position ; décoché, pas d’affichage ni de note')], {'Aperçu': {'step_2D': 20}, 'Poussé': {'step_2D': 75}}, externe=True),
    'orbite360': moteur('Orbite 360', 'Tour complet généré depuis une photo (H3), puis tête en splats (InfiniSplat v3). Côtés et arrière inventés.', 'Une photo de face, ComfyUI local avec MiniMax H3', 'tete_orbite360.ply, vues/ (images générées)', '4 à 6 min', [
        choix('photos', 'Photos données au moteur', PHOTOS_EXTERNES, 'principale', 'toutes : les autres photos guident le tour, chacune placée à son angle mesuré'), case('dos_auto', 'Inventer le dos depuis le contour', False, 'contour de face retourné puis FLUX 3 Klein ; utile avec une photo de profil'), entier('seed', 'Graine', 4, 0, 2**31 - 1), entier('etapes', 'Étapes de diffusion', 20, 8, 50),
        entier('vues', 'Vues gardées pour les splats', 16, 10, 24, 'au-delà de 16, une carte de 24 Go déborde et ralentit beaucoup'), nombre('force', 'Force du LoRA d’orbite', 1., 0., 1.5), choix('style', 'Style d’orbite', ('orb360', 'fige'), 'orb360', 'orb360 : tour horaire minuté ; fige : instant figé, la photo au début et à la fin'), case('turbo', 'Turbo, 4 étapes', False, 'bien plus rapide, moins régulier'), case('entrainer', 'Entraîner les splats sur tout le tour', False, 'environ 2 min de plus ; gardé seulement s’il fait mieux sur des images jamais apprises'), case('hauteurs', 'Tours d’en haut et d’en bas (±30°)', False, 'environ 20 min de plus ; bien meilleur vu de haut et de bas, rien de visible à hauteur des yeux ; inventé'), case('difix', 'Réparer les vues avec Difix', False, 'quelques minutes de plus ; nettoie surtout les yeux et le bas du visage ; peut un peu changer la forme ; recherche, non commercial')], {'Aperçu': {'etapes': 12, 'vues': 12}}, externe=True),
    'cap4d': moteur('CAP4D', 'Vues générées puis avatar animable. Long.', '1 à 100 photos ; suivi FLAME par Pixel3DMM', 'images générées, modèle d’avatar, animation et exported_animation.ply', 'des heures (annoncé par le dépôt)', [
        choix('photos', 'Photos données au moteur', PHOTOS_EXTERNES, 'toutes'),
        choix('generation', 'Vues générées', ('debug', 'low_quality', 'medium_quality', 'default'), 'default', '28, 210, 420 ou 840 images de 512 px'),
        choix('avatar', 'Entraînement de l’avatar', ('debug', 'low_quality', 'medium_quality', 'default', 'high_quality'), 'default', '1 000 à 100 000 itérations'),
        entier('batch_size', 'Taille de lot', 1, 1, 16), chemin('animation', 'Animation (fit.npz)', '', 'vide : exemple du dépôt CAP4D'), chemin('trajectoire', 'Trajectoire caméra (.npz)', '', 'vide : orbite d’exemple'),
        case('export_ply', 'Exporter le PLY animé', True), case('compress_ply', 'PLY compressé', False, 'peut provoquer un tremblement')],
        {'Essai d’installation': {'generation': 'debug', 'avatar': 'debug'}, 'Rapide': {'generation': 'low_quality', 'avatar': 'low_quality'}, 'Moyen': {'generation': 'medium_quality', 'avatar': 'medium_quality'}}, externe=True),
    'faceanything': moteur('Face Anything', 'Reconstruction par image, toutes les sorties du dépôt (l’atelier n’en prend que la profondeur).', 'Une photo, plusieurs, ou une vidéo (ici : les photos de la tête)', 'ply/ (géométrie, canonique, suivi), cameras.json, raw_predictions.npz, maps/, vidéos', 'non mesurée', [
        choix('photos', 'Photos données au moteur', PHOTOS_EXTERNES, 'toutes'),
        choix('outputs', 'Sorties', ('all', 'ply,raw', 'pointcloud,depth,normals', 'canonical,tracks'), 'all'),
        choix('process_mode', 'Traitement', ('all-at-once', 'one-by-one'), 'all-at-once', 'ensemble : plus cohérent ; une par une : plus détaillé'),
        entier('process_res', 'Définition du modèle', 504, 252, 2016), entier('render_size', 'Taille des vidéos', 1024, 256, 4096),
        choix('orbit', 'Mouvement de caméra', ('sway', 'turntable', 'none'), 'sway'), entier('orbit_amplitude', 'Amplitude (degrés)', 80, 0, 180), entier('orbit_frames', 'Images d’orbite (une seule photo)', 80, 1, 600),
        nombre('conf_percentile', 'Écarter les points peu sûrs (centile)', 0., 0., 99.), case('use_predicted_poses', 'Repère commun aux vues (poses prédites)', False), case('no_background_removal', 'Garder le fond', False),
        chemin('checkpoint', 'Poids', '', 'vide : checkpoints/checkpoint.pt du dépôt')],
        {'Géométrie seule': {'outputs': 'ply,raw'}, 'Détail, une par une': {'process_mode': 'one-by-one', 'process_res': 756}}, externe=True, categorie='visage'),
    'uvfacefusion': moteur('UVFaceFusion', 'Maillage à topologie constante depuis plusieurs vues (pas des splats).', 'Plusieurs photos (la démo en ligne en demande 16)', 'result.ply (maillage, résolution de base), cartes UV et masques du prétraitement', 'moins de 3 s annoncées, hors prétraitement', [
        choix('photos', 'Photos données au moteur', PHOTOS_EXTERNES, 'toutes')], externe=True, categorie='visage'),
    'vggtface': moteur('VGGTFace', 'Maillage à topologie constante depuis plusieurs vues ; prédécesseur d’UVFaceFusion.', 'Plusieurs photos', 'result.ply (maillage), prétraitement', 'non mesurée', [
        choix('photos', 'Photos données au moteur', PHOTOS_EXTERNES, 'toutes')], externe=True, categorie='visage'),
    'lam': moteur('LAM', 'Une photo vers une tête en splats animable.', 'Une photo ; en option une séquence de mouvement', 'lam.ply (splats au repos) ; avec un mouvement : vidéo, images', '1 min', [
        choix('photos', 'Photos données au moteur', ('principale',), 'principale'), chemin('mouvement', 'Séquence de mouvement', '', 'vide : la tête au repos, sans vidéo'),
        chemin('modele', 'Poids', '', 'vide : LAM-20K dans model_zoo/'), entier('render_fps', 'Images par seconde', 30, 1, 60), case('save_ply', 'Exporter le PLY', True)], externe=True),
    'iga': moteur('InstantGaussianAvatar', 'Une photo vers un avatar expressif, piloté par des images.', 'Une photo et un dossier d’images de pilotage', 'images animées', 'non mesurée', [
        choix('photos', 'Photos données au moteur', ('principale',), 'principale'), chemin('pilotage', 'Images de pilotage', '', 'vide : demo/motion_sequences'),
        chemin('poids', 'Dossier des poids', '', 'vide : checkpoints/'), case('legacy', 'Modèle de l’article (ancien)', False), case('cadrage_fixe', 'Même cadrage pour toutes les images de pilotage', False)],
        {'Modèle de l’article': {'legacy': True}}, externe=True),
    'gagavatar': moteur('GAGAvatar', 'Une photo vers une tête animable (2024).', 'Une photo ; en option un pilote (image ou dossier)', 'gagavatar.ply (splats au repos, première couleur du moteur) ; avec un pilote : images', '1 min', [
        choix('photos', 'Photos données au moteur', ('principale',), 'principale'), chemin('pilote', 'Image ou dossier pilote', '', 'vide : la tête au repos, sans images animées'),
        chemin('poids', 'Poids', '', 'vide : assets/GAGAvatar.pt'), case('resuivre', 'Refaire le suivi', False)], externe=True),
    'worldmirror': moteur('WorldMirror 2', 'Splats et points depuis plusieurs photos ou une vidéo, caméras trouvées seules. Garde le décor.', 'Plusieurs photos du même moment, ou une vidéo', 'gaussians.ply, points, caméras, cartes', '1 min', [
        choix('photos', 'Photos données au moteur', PHOTOS_EXTERNES, 'toutes'), entier('target_size', 'Taille de calcul', 952, 280, 952, 'côté long, en pixels ; baisser si la mémoire manque'),
        nombre('confidence_percentile', 'Points incertains retirés (%)', 0., 0., 90.), entier('compress_gs_max_points', 'Splats au plus', 5000000, 100000, 5000000)], {'Aperçu': {'target_size': 518}}, externe=True),
    'worldmirror3': moteur('WorldMirror 3', 'Points colorés depuis plusieurs photos ou une vidéo, caméras trouvées seules. Précis si la caméra tourne autour d’un sujet immobile. Pas de splats.', 'Plusieurs photos du même moment, ou une vidéo', 'pointcloud.ply (points colorés), caméras', '20 s', [
        choix('photos', 'Photos données au moteur', PHOTOS_EXTERNES, 'toutes'), nombre('voxel_size', 'Écart entre les points', .0005, .0001, .02, 'petit : plus de détail et de points'),
        entier('max_points', 'Points au plus', 1500000, 100000, 5000000), nombre('edge_threshold', 'Retrait des points au bord des objets', .03, 0., 1., '0 : aucun')], {'Aperçu': {'voxel_size': .002, 'max_points': 500000}}, externe=True),
    'safehair': moteur('SAFE-Hair', 'Mèches 3D ancrées au crâne depuis un portrait.', 'Un portrait', 'mèches .npz, .ply, .obj, .hair, .data et aperçu', 'non mesurée', [
        choix('photos', 'Photos données au moteur', ('principale',), 'principale'), choix('formats', 'Formats', ('npz,ply,obj,hair,data', 'obj,ply', 'hair'), 'npz,ply,obj,hair,data'),
        entier('iters', 'Itérations d’affinage', 500, 0, 5000), case('no_refine', 'Sans affinage', False), nombre('fill', 'Hauteur de la tête dans l’image (max)', .5, .2, .9),
        entier('seed', 'Graine (-1 : au hasard)', -1, -1, 2**31 - 1), case('save_raw', 'Garder aussi la sortie brute', False), chemin('poids', 'Poids', '', 'vide : checkpoints/safehair_hair20k.pt')],
        {'Affinage long': {'iters': 1500}, 'Réseau seul': {'no_refine': True, 'save_raw': False}}, externe=True, categorie='cheveux'),
    'lhmpp': moteur('LHM++', 'Corps animable depuis quelques photos sans pose.', 'Photos du corps', 'corps.ply (splats)', 'non mesurée', [
        choix('photos', 'Photos données au moteur', PHOTOS_CORPS, 'corps'), choix('modele', 'Modèle', ('LHMPP-700M-PixelShuffle', 'LHMPP-700M-SMPLX-FREE'), 'LHMPP-700M-PixelShuffle'),
        entier('ref_view', 'Vues de référence au plus', 8, 1, 64), chemin('pose', 'Pose SMPL-X (.json)', '', 'vide : pose en T')], {'Sans SMPL-X': {'modele': 'LHMPP-700M-SMPLX-FREE'}}, externe=True, categorie='corps'),
    'pshuman': moteur('PSHuman', 'Maillage texturé et habillé depuis une photo (6 vues générées).', 'Une photo du corps (chaque photo est traitée seule)', 'vues générées et maillage', 'non mesurée', [
        choix('photos', 'Photos données au moteur', PHOTOS_CORPS, 'corps'), entier('crop_size', 'Taille du sujet dans la vue', 740, 400, 768), entier('seed', 'Graine', 600, 0, 2**31 - 1),
        nombre('guidage', 'Guidage', 3., 0., 20.), entier('etapes', 'Étapes de diffusion', 40, 1, 200), entier('iters', 'Itérations du maillage', 700, 50, 3000),
        entier('clr_iters', 'Itérations de couleur', 200, 0, 2000), case('save_glb', 'Exporter en GLB', False), case('replace_hand', 'Remplacer les mains', False)],
        {'Aperçu': {'etapes': 20, 'iters': 300}, 'Poussé': {'iters': 1200, 'clr_iters': 400}}, externe=True, categorie='corps'),
    'realdense': moteur('RealDenseFace', 'Ajustement FLAME dense sur la photo principale ; installation déjà utilisée par rdf.py.', 'Une photo', 'paramètres FLAME (.npz) et planche de contrôle (.jpg)', 'non mesurée', [
        choix('photos', 'Photos données au moteur', ('principale',), 'principale'), choix('modele', 'Modèle', ('vitb', 'vits'), 'vitb', 'ViT-B : une image ; ViT-S : plus rapide'),
        nombre('fov', 'Champ vertical (degrés, 0 : cherché)', 0., 0., 120.), choix('expressions', 'Coefficients d’expression', ('100', '50'), '100'), nombre('alpha', 'Opacité du maillage sur la planche', .5, 0., 1.),
        case('compile', 'Compiler le modèle (plus rapide après le premier passage)', False, 'peut demander les outils Visual C++')], {'Rapide': {'modele': 'vits'}}, externe=True, categorie='visage'),
    'up2you': moteur('UP2You', 'Corps habillé et texturé depuis des photos libres (poses, cadrages et vues quelconques).', 'Plusieurs photos de la personne', 'vues redressées, normales et maillage .obj', 'non mesurée (1,5 min annoncées par les auteurs)', [
        choix('photos', 'Photos données au moteur', ('corps', 'toutes', 'principale'), 'corps'), texte_libre('base', 'Modèle de diffusion de base', 'Manojb/stable-diffusion-2-1-base'),
        texte_libre('segmentation', 'Modèle de détourage', 'ZhengPeng7/BiRefNet')], externe=True, categorie='corps'),
    'sipp': moteur('SIPP 2.0 (anatomie)', 'Corps, tissus internes et modèle OpenSim estimés depuis une photo. Résultat inféré, jamais une mesure.', 'Une photo en pied, stature, masse et sexe (mesures de la personne) ; SIPP démarré sur ce poste', 'paquet SIPP (modèle OpenSim, tissus)', 'non mesurée', [
        choix('photos', 'Photos données au moteur', PHOTOS_CORPS, 'corps'), texte_libre('url', 'Adresse de SIPP', 'http://127.0.0.1:8080', 'ce poste seulement'),
        choix('tissus', 'Modèle de tissus', ('hit', 'soma', 'smpl'), 'hit', 'smpl : sans tissus internes')], externe=True, categorie='corps'),
    'etchx': moteur('ETCH-X', 'Retrouve le corps SMPL-X sous les vêtements, à partir d’un maillage ou d’un scan habillé.', 'Maillage habillé à l’échelle du mètre (scan, ou sortie d’un autre moteur remise à l’échelle)', 'corps SMPL-X recalé', 'non mesurée', [
        chemin('maillage', 'Maillage habillé (.obj, .ply)', '', 'obligatoire'), choix('variante', 'Données d’entraînement', ('4d-dress', 'cape', 'cloth3d_amass'), '4d-dress'), case('mains', 'Ajuster aussi les mains', False),
        chemin('python2', 'Python du second environnement', '', 'obligatoire (étape de recalage)')], externe=True, categorie='corps'),
    'gsavatar': moteur('GaussianAvatar', 'Corps entier animable en splats, depuis une seule vidéo (entraînement). À ne pas confondre avec GaussianAvatars, pour la tête.', 'Dossier d’une vidéo préparée : images/, masks/, cameras.npz et poses SMPL (poses_optimized.npz)',
                        'corps.ply (splats, pose neutre) et images dans d’autres poses', 'non mesurée sur une vraie vidéo', [
        chemin('donnees', 'Dossier de la vidéo préparée', '', 'obligatoire'), choix('genre', 'Modèle SMPL', ('neutral', 'female', 'male'), 'neutral'), entier('epoques', 'Tours d’entraînement', 200, 1, 1000),
        entier('lot', 'Images par pas', 2, 1, 8), case('apparence', 'Apparence selon la pose (seconde étape)', False, 'plis et ombres qui changent avec la pose ; environ deux fois plus long'),
        entier('images_test', 'Images dans d’autres poses', 60, 1, 480)], {'Aperçu': {'epoques': 40, 'images_test': 10}}, externe=True, categorie='corps'),
    'gtavatar': moteur('GTAvatar', 'Tête animable à textures (albedo, normales) depuis une vidéo. Linux ou WSL2.', 'Vidéo monoculaire déjà prétraitée (MonoFaceCompute ou HRAvatar), pas une photo',
                        'avatar entraîné (.pt) et rendus (couleur, albedo, rugosité, spéculaire, normales)', '1 à 3 h annoncées par les auteurs', [
        chemin('donnees', 'Dossier de données prétraitées', '', 'obligatoire'), choix('type', 'Prétraitement utilisé', ('MonoFace', 'HRAvatar'), 'MonoFace'),
        entier('epochs', 'Époques', 15, 1, 100), entier('test', 'Images de test réservées (fin de vidéo)', 350, 1, 5000), entier('ips', 'Images par seconde de la vidéo', 25, 1, 120)],
        {'Aperçu': {'epochs': 5}}, externe=True, categorie='visage'),
    'persona': moteur('PERSONA', 'Corps animable avec vêtements amples, depuis une photo. Vues générées puis entraînement.', 'Une photo du corps entier',
                       'avatar entraîné, rendus, nuages de points et pose neutre', 'non mesurée (long)', [
        choix('photos', 'Photos données au moteur', PHOTOS_CORPS, 'corps')], externe=True, categorie='corps'),
    'disco4d': moteur('Disco4D', 'Corps et vêtements séparés en gaussiennes, depuis une photo.', 'Une photo du corps entier',
                       'gaussiennes du corps et des vêtements, maillages', 'non mesurée', [
        choix('photos', 'Photos données au moteur', PHOTOS_CORPS, 'corps'), case('detourer', 'Détourer et recentrer la photo', True)], externe=True, categorie='corps'),
    'spark': moteur('SPARK (MultiFLARE)', 'Avatar de visage depuis plusieurs vidéos : maillage et texture. Première étape de SPARK seulement.', 'Plusieurs vidéos prétraitées (MonoFaceCompute), pas des photos',
                     'maillage .obj avec albedo, poids entraînés', 'non mesurée', [
        chemin('donnees', 'Dossier des vidéos prétraitées', '', 'obligatoire'), texte_libre('sequences', 'Sous-dossiers d’entraînement', '1 2 3 4', 'séparés par des espaces'),
        entier('iterations', 'Itérations', 3000, 100, 20000), chemin('config', 'Configuration de base', 'configs/example.txt', 'relative à MultiFLARE/')],
        {'Aperçu': {'iterations': 600}}, externe=True, categorie='visage'),
    'webavatar': moteur('WebAvatar', 'Corps entier animable depuis une capture multivue calibrée (entraînement). Pas depuis des photos isolées.', 'Jeu multivue au format AvatarReX, ActorsHQ, TalkBody4D ou DREAMS, avec poses SMPL-X',
                         'avatar entraîné (.pth, .npz après élagage) et images de contrôle', 'environ 7 h 30 sur RTX 4090 (annoncé par les auteurs)', [
        chemin('donnees', 'Dossier du sujet (multivue)', '', 'obligatoire'), chemin('config', 'Configuration (config/…yaml)', '', 'obligatoire, relative au dépôt'),
        entier('iterations', 'Itérations', 1100000, 1000, 2000000, 'sous 800 001 : pas d’élagage, avatar inutilisable dans leur visionneuse web'),
        entier('images_test', 'Images de contrôle', 500, 1, 5000)], {'Aperçu': {'iterations': 20000, 'images_test': 20}}, externe=True, categorie='corps'),
    'orbite': moteur('Orbite H3 ControlNet', 'Vues inventées autour de la personne, guidées par le maillage de l’atelier.', 'Photo principale et export GLB de la tête (ou autre maillage) ; ComfyUI démarré', 'images, vidéo, scène COLMAP avec provenance', 'non mesurée', [
        choix('photos', 'Photos données au moteur', ('principale',), 'principale'), choix('angle', 'Angle (± degrés, ou 360)', ('15', '30', '45', '60', '75', '90', '360'), '30'),
        chemin('comfy_dir', 'Dossier de ComfyUI', '', 'obligatoire'), texte_libre('comfy', 'Adresse de ComfyUI', 'http://127.0.0.1:8188'),
        chemin('maillage', 'Maillage (.glb ou .npz)', '', 'vide : export GLB de la tête'), chemin('camera', 'Caméra du maillage (.json)', '', 'vide : celle de l’export'),
        entier('largeur', 'Largeur', 576, 64, 2048), entier('images', 'Images 17n+5 (0 : auto)', 0, 0, 600), entier('graine', 'Graine', 1, 0, 2**31 - 1),
        nombre('force', 'Force du ControlNet', 1., 0., 2.), nombre('fin', 'Part des étapes guidées', 1., 0., 1.), texte_libre('prompt', 'Description (cheveux, vêtements)'), texte_libre('refmod', 'RefMod'),
        case('turbo', 'Turbo (4 étapes)', False), case('latent', 'Agrandissement latent H3', False), case('kandinsky', 'Kandinsky 2x', False), case('crossview', 'CrossView', False),
        chemin('photo_finale', 'Seconde photo', '', 'facultative'), entier('angle_finale', 'Azimut de la seconde photo (0 : fin)', 0, 0, 360)],
        {'Aperçu turbo': {'turbo': True}, 'Haute définition': {'latent': True, 'kandinsky': True}, 'Tour complet': {'angle': '360'}}, externe=True, categorie='vues'),
    'artifixer': moteur('ArtiFixer', 'Corrige les vues d’une scène (Docker).', 'Scène COLMAP', 'vues corrigées', 'non mesurée', [
        chemin('scene', 'Scène COLMAP', '', 'vide : dernière orbite de cette personne'), chemin('donnees', 'Dossier des modèles et résultats', '', 'vide : <racine>/ArtiFixer-data'),
        choix('modele', 'Modèle', ('1.3b', '14b'), '1.3b'), entier('ancres', 'Une ancre toutes les n vues (0 : toutes)', 6, 0, 100)],
        {'14B': {'modele': '14b'}, 'Toutes les vues en ancres': {'ancres': 0}}, externe=True, categorie='vues'),
    'multivues': moteur('Multi-vues Nerfstudio', 'Splat d’un sujet immobile depuis une vidéo ou des photos autour.', 'Vidéo, dossier de photos ou panoramas 360', 'scène COLMAP, PLY', 'non mesurée', [
        chemin('source', 'Vidéo ou dossier', '', 'obligatoire'), case('equirect', 'Entrée équirectangulaire (360)', False), entier('images', 'Images tirées d’une vidéo', 300, 20, 2000), entier('iterations', 'Itérations', 30000, 1000, 100000)],
        {'Aperçu': {'images': 120, 'iterations': 7000}}, externe=True, categorie='vues'),
}


CONFIG = Path(RAC) / 'moteurs_local.json'                     # hors du depot : dossiers d'installation et presets du poste


def config():
    try: c = json.loads(CONFIG.read_text(encoding='utf-8'))
    except (OSError, ValueError): c = {}
    return {'installations': c.get('installations', {}), 'presets': c.get('presets', {}), 'historique_presets': c.get('historique_presets', {})}


VERROU_CONFIG = threading.RLock()

def ecrit_config(c):
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    fd, nom = tempfile.mkstemp(dir=CONFIG.parent, prefix=CONFIG.name + '.', suffix='.tmp')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(c, f, indent=1, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(nom, CONFIG)
    finally:
        if os.path.exists(nom): os.unlink(nom)


def presets(m): return {**MOTEURS[m]['presets'], **{n: v for n, v in config()['presets'].get(m, {}).items() if n not in MOTEURS[m]['presets']}}


def valeurs(m, o=None, preset=None):
    """defauts, puis preset, puis o ; refuse un parametre inconnu ou hors bornes"""
    M = MOTEURS[m]; P = {p['cle']: p for p in M['parametres']}
    Q = presets(m) if preset is not None else {}
    if preset is not None and preset not in Q: raise ValueError(f'preset inconnu : {preset}')
    v = {k: p['defaut'] for k, p in P.items()} | {k: x for k, x in Q.get(preset, {}).items() if k in P}
    for k, x in (o or {}).items():
        if k not in P: raise ValueError(f'parametre inconnu pour {M["nom"]} : {k}')
        v[k] = x
    for k, p in P.items():
        x, t = v[k], p['type']
        if t == 'case': v[k] = bool(x)
        elif t == 'choix':
            v[k] = str(x)
            if v[k] not in p['choix']: raise ValueError(f'{p["nom"]} : {x} hors de {p["choix"]}')
        elif t in ('chemin', 'texte'): v[k] = str(x or '').strip().strip('"') if t == 'chemin' else str(x or '').strip()
        else:
            y = float(x)
            if not math.isfinite(y) or not p['min'] <= y <= p['max'] or (t == 'entier' and y != int(y)): raise ValueError(f'{p["nom"]} : {x} hors de {p["min"]}–{p["max"]}')
            v[k] = int(y) if t == 'entier' else y
    return v


def installation(m):
    """(dossier du depot, python) d'un moteur externe : reglage du poste (atelier), sinon chemins.py"""
    if m == 'sharp_natif': return Path(__file__).parent, Path(WORKER)
    k = m.upper(); r = config()['installations'].get(m, {})
    return Path(chemins.absolu(r.get('dossier')) or CH[k]), Path(chemins.absolu(r.get('python')) or CH[k + '_PYTHON'])


def python_sur(chemin_):
    """un programme venu de la page doit etre un python"""
    if not re.fullmatch(r'python(w|\d(\.\d+)?)?(\.exe)?', Path(str(chemin_).replace('\\', '/')).name, re.I): raise ValueError('le programme doit être un python')
    return str(chemin_)


def regle_installation(m, dossier, python):
    """vide : retour a l'emplacement de chemins.py"""
    if m not in MOTEURS or not MOTEURS[m]['externe']: raise ValueError('moteur inconnu')
    dossier, python = (str(x or '').strip().strip('"') for x in (dossier, python))
    if python: python_sur(python)
    with VERROU_CONFIG:
        c = config(); c['installations'][m] = {k: chemins.relatif(x) for k, x in (('dossier', dossier), ('python', python)) if x}
        if not c['installations'][m]: del c['installations'][m]
        ecrit_config(c)


def garde_preset(m, nom, o, confirme=False):
    """Preset personnel ; remplacement et suppression exigent une confirmation."""
    nom = str(nom or '').strip()[:60]
    if m not in MOTEURS or not nom: raise ValueError('nom de preset vide' if m in MOTEURS else 'moteur inconnu')
    if nom in MOTEURS[m]['presets']: raise ValueError('ce nom est pris par un preset fourni')
    with VERROU_CONFIG:
        c = config(); L = c['presets'].setdefault(m, {})
        if nom in L:
            if confirme is not True: raise ValueError('confirmation du remplacement ou de la suppression requise')
            H = c['historique_presets'].setdefault(m, {}).setdefault(nom, [])
            H.append({'date': time.time(), 'valeurs': L[nom], 'action': 'supprimer' if o is None else 'remplacer'})
        if o is None: L.pop(nom, None)
        else: L[nom] = valeurs(m, o)
        ecrit_config(c)


def gardes(R):
    try: return json.loads((Path(R) / 'splats/moteurs.json').read_text(encoding='utf-8'))
    except (OSError, ValueError): return {}


def garde(R, m, o):
    """reglages d'une personne pour un moteur, gardes sans rien lancer"""
    g = gardes(R); g[m] = valeurs(m, o); j = Path(R) / 'splats/moteurs.json'; j.parent.mkdir(parents=True, exist_ok=True); j.write_text(json.dumps(g, indent=1, ensure_ascii=False), encoding='utf-8')


def environnement_vide(py):
    """venv cree mais sans aucun paquet : le moteur s'arreterait au premier import"""
    v = Path(py).parent.parent
    if not (v / 'pyvenv.cfg').is_file(): return False
    L = [p.name.lower() for s in (v / 'Lib/site-packages', *v.glob('lib/python*/site-packages')) if s.is_dir() for p in s.iterdir()]
    return not any(not n.startswith(('pip', 'setuptools', 'wheel', '_distutils', 'distutils', 'pkg_resources', '_virtualenv', '__pycache__')) for n in L)


def manque(m):
    if m == 'sharp_natif':
        k = Path(RAC + '/models/torch/hub/checkpoints/sharp_2572gikvuh.pt')
        h = Path.home() / '.cache/torch/hub/checkpoints/sharp_2572gikvuh.pt'
        return ([] if Path(WORKER).is_file() else ['worker SHARP absent']) + ([] if k.is_file() or h.is_file() else ['poids SHARP absents'])
    d, py = installation(m); L = [f'TETE_{m.upper()} : dossier absent ({d.as_posix()})'] if not d.is_dir() else []
    if not py.exists(): L.append(f'TETE_{m.upper()}_PYTHON : introuvable ({py.as_posix()})')
    elif environnement_vide(py): L.append(f'Environnement Python vide ({py.parent.parent.as_posix()}) : ses dépendances ne sont pas installées')
    if m == 'orbite360':
        L += orbite360.manque()
    if m == 'cap4d':
        if not Path(CH['PIXEL3DMM']).is_dir(): L.append(f'TETE_PIXEL3DMM : dossier absent ({CH["PIXEL3DMM"]})')
        if not shutil.which(CH['BASH']): L.append(f'TETE_BASH : {CH["BASH"]} introuvable (le suivi FLAME de CAP4D est un script bash)')
    return L


def supplements(v, t, S, ici):
    """etapes ajoutees au moteur Orbite 360 : chaque case cochee ajoute les siennes, aucune ne demande l'autre"""
    outil = lambda f, *a: [*t[:-1], (ici / f).as_posix(), *a]; L = []
    if v.get('hauteurs'):
        absents = manque_hauteurs()
        if absents: raise ValueError('Tours en hauteur : ' + ', '.join(absents))
        L += [('guides en hauteur', outil('tours_hauteur.py', 'guides', S, f'{S}/gaussians.ply', '30', '-30'), ici, {}),
              *[(f'tour à {d}° (H3)', outil('tours_hauteur.py', 'redessine', S, d), ici, {}) for d in ('30', '-30')],
              ('splats, trois hauteurs', outil('tours_hauteur.py', 'entraine', S, 'hauteurs', '6000', '30', '-30', '--remplace'), ici, {})]
    if v.get('difix'):
        D = Path(chemins.moteur('Difix')); py = D / 'venv/Scripts/python.exe'
        if not py.is_file() or not (D / 'weights').is_dir(): raise ValueError(f'Difix : installation absente ({D.as_posix()})')
        L += [('vues à réparer', outil('repare_vues.py', 'rendre', S), ici, {}),
              ('réparation (Difix)', [py.as_posix(), '-I', '-u', '-W', 'ignore', '-X', 'utf8', (ici / 'difix_vues.py').as_posix(), D.as_posix(), f'{S}/difix'], ici, {'HF_HUB_OFFLINE': '1'}),
              ('splats, vues réparées', outil('repare_vues.py', 'entraine', S), ici, {})]
    return L


def manque_hauteurs():
    import comfy_local, tours_hauteur
    return [f'modèle absent : loras/{f}' for f in (tours_hauteur.LORA, tours_hauteur.TURBO) if not comfy_local.cherche('loras', f)]


# poids attendus par les lanceurs : (reglage qui les remplace, chemin par defaut dans le depot). Les moteurs absents d'ici
# ne sont pas verifies : leurs scripts choisissent ou telechargent eux-memes leurs modeles.
POIDS = {
    'faceanything': [('checkpoint', 'checkpoints/checkpoint.pt')],
    'lam': [('modele', 'model_zoo/lam_models/releases/lam/lam-20k/step_045500')],
    'uika': [(None, 'model_zoo/uika/uika.safetensors'), (None, 'model_zoo/human_parametric_models/flame2023.pkl')],
    'worldmirror3': [(None, 'weights/WorldMirror-3/model.safetensors')],
    'worldmirror': [(None, 'weights/HY-WorldMirror-2.0/model.safetensors')],
    'iga': [('poids', 'checkpoints')],
    'gagavatar': [('poids', 'assets/GAGAvatar.pt')],
    'uvfacefusion': [(None, 'pretrained_weights/vggt_weights.pt'), (None, 'pretrained_weights/fusion_net.pth')],
    'safehair': [('poids', 'checkpoints/safehair_hair20k.pt'), (None, 'assets/usc_template.npz')],
    'realdense': [(None, 'weights/realdenseface/{modele}.pth')],
    'up2you': [(None, 'pretrained_models'), (None, 'human_models')],
    'webavatar': [(None, 'smpl_model/smplx/SMPLX_NEUTRAL.npz')],
    'gsavatar': [(None, f) for f in ('assets/template_mesh_smpl_uv.obj', 'assets/smpl_faces.npy', 'assets/lbs_map_smpl_512.npy', 'assets/uv_masks/uv_mask512_with_faceid_smpl.npy', 'assets/smpl_files/smpl/SMPL_{GENRE}.pkl')],      # a deposer : voir gsavatar_lance.py
}


def poids_faceanything(d):
    """dans le depot, sinon a cote comme l'installe l'atelier"""
    p = d / 'checkpoints/checkpoint.pt'; q = d.parent / 'weights/checkpoint.pt'
    return q if q.is_file() and not p.is_file() else p


def poids(m, v):
    """[{fichier, present}] ; un dossier vide compte comme absent"""
    d = installation(m)[0]; L = []
    for cle, defaut in POIDS.get(m, []):
        p = poids_faceanything(d) if m == 'faceanything' and not v.get(cle) else d / ((cle and v.get(cle)) or defaut.format(**v, GENRE=str(v.get('genre', '')).upper()))
        if m == 'gsavatar' and not p.is_file() and p.with_suffix('.npz').is_file(): p = p.with_suffix('.npz')      # SMPL existe dans les deux formats
        L.append({'fichier': p.as_posix(), 'present': p.is_file() or (p.is_dir() and any(p.iterdir()))})
    return L


# petites etapes lancees avec le python du moteur : copier des paires (source, destination), ecrire un fichier
COPIE = 'import shutil,sys,pathlib\nfor a,b in zip(sys.argv[1::2],sys.argv[2::2]):\n a,b=pathlib.Path(a),pathlib.Path(b); b.parent.mkdir(parents=True,exist_ok=True); (shutil.copytree(a,b,dirs_exist_ok=True) if a.is_dir() else shutil.copy(a,b))'
ECRIT = 'import sys,pathlib; p=pathlib.Path(sys.argv[1]); p.parent.mkdir(parents=True,exist_ok=True); p.write_text(sys.argv[2],encoding="utf-8")'


def commandes(m, v, entrees, sortie, tete=None):
    """[(etape, argv, dossier de travail, variables en plus)] d'un moteur externe ; entrees = dossier de photos png"""
    d, py = installation(m); P = py.as_posix(); E, S = Path(entrees).as_posix(), Path(sortie).as_posix(); b = lambda x: 'true' if x else 'false'
    if m == 'sharp_natif':
        if tete is None: raise ValueError('SHARP natif demande la personne et la photo principale')
        return [('SHARP natif', [P, '-I', '-u', '-X', 'utf8', str(d / 'sharp_natif.py'), str(tete), S, v['focale'], v['photo_source']], d, {})]
    # splats au repos des moteurs d'avatar ; leurs caches restent dans leur dossier
    env = {'PYTHONUTF8': '1', 'HF_HOME': str(d / 'cache/huggingface'), 'HF_HUB_CACHE': str(d / 'cache/huggingface/hub'), 'TORCH_HOME': str(d / 'cache/torch'), 'HF_HUB_OFFLINE': '1'}
    splats = [('splats au repos', [P, '-I', '-u', '-X', 'utf8', (Path(__file__).parent / 'avatars_splats.py').as_posix(), m, d.as_posix(), E, S], d, env)]
    if m == 'worldmirror3':      # sans Triton (Linux) : ni noyaux compiles, ni filtre de visibilite ; le ciel demanderait un modele de plus
        o = {'input': E, 'output': f'{S}/points', 'checkpoint': (d / 'weights/WorldMirror-3/model.safetensors').as_posix(), 'voxel-size': v['voxel_size'], 'max-points': v['max_points'], 'edge-threshold': v['edge_threshold']}
        return [('worldmirror3', [P, '-u', '-m', 'worldmirror3.pipeline', *(x for k, w in o.items() for x in (f'--{k}', str(w))), '--no-sky-filter', '--no-visibility-filter', '--export-format', 'ply'], d, {**env, 'WM_BACKEND': 'torch'})]
    if m == 'worldmirror':
        o = {'input_path': E, 'strict_output_path': S, 'pretrained_model_name_or_path': (d / 'weights').as_posix(), 'target_size': v['target_size'], 'confidence_percentile': v['confidence_percentile'], 'compress_gs_max_points': v['compress_gs_max_points']}
        return [('worldmirror', [P, '-u', '-m', 'hyworld2.worldrecon.pipeline', *(x for k, w in o.items() for x in (f'--{k}', str(w))), *(['--apply_confidence_mask'] if v['confidence_percentile'] else []), '--no_sky_mask', '--no_interactive'], d, {**env, 'PYTHONPATH': d.as_posix()})]
    if m == 'uika':
        if not v['motion_dir']: return splats
        o = {'image_input': E, 'motion_dir': Path(v['motion_dir']).as_posix(), 'output_dir': S, 'camera_path': v['camera_path'], 'render_size': v['render_size'], 'render_chunk_size': v['render_chunk_size'],
             'orbit.radius_x': v['radius_x'], 'orbit.radius_y': v['radius_y'], 'save_video': b(v['save_video']), 'save_frames': b(v['save_frames']), 'debug.ref_grid': b(v['ref_grid'])}
        return splats + [('uika', [P, '-m', 'uika.launch', 'infer.uika', '--config', 'configs/infer_uika.yaml', *(f'inference.{k}={x}' for k, x in o.items())], d, {})]
    if m == 'facelift':
        t = [sys.executable, '-I', '-X', 'utf8', (Path(__file__).parent / 'facelift_tete.py').as_posix()]; R = Path(tete).as_posix() if tete else None; ici = Path(__file__).parent; c = d / 'cache'      # leurs caches restent dans leur dossier
        env = {'USERPROFILE': str(c), 'HOME': str(c), 'U2NET_HOME': str(d / 'u2net'), 'HF_HOME': str(c / 'huggingface'), 'TORCH_HOME': str(c / 'torch')}
        seul = bool(R) and sans_maillage(R); pose = ['redresse', S, d.as_posix()] if seul else ['pose', R, S, d.as_posix()]      # sans maillage : ni masque Sapiens2, ni tete sur laquelle poser
        return ([('detourage', [*t, 'detoure', R, E], ici, {})] if R and not seul and v.get('detourage') else []) + [('facelift', [P, 'inference.py', '--input_dir', E, '--output_dir', S, '--seed', str(v['seed']), '--guidance_scale_2D', str(v['guidance_scale_2D']), '--step_2D', str(v['step_2D'])], d, env)] + ([('pose droite' if seul else 'pose sur la tete', [*t, *pose], ici, {})] if R and (seul or v.get('poser')) else [])
    if m == 'orbite360':
        t = [sys.executable, '-I', '-u', '-X', 'utf8', (Path(__file__).parent / 'orbite360.py').as_posix()]; ici = Path(__file__).parent; c = d / 'cache'
        env = {'PYTHONUTF8': '1', 'HF_HOME': str(c / 'huggingface'), 'TORCH_HOME': str(c / 'torch'), 'HF_HUB_OFFLINE': '1'}; affine = any(v.get(k) for k in ('entrainer', 'hauteurs', 'difix')); pose = ['redresse', S, d.as_posix()] if tete and sans_maillage(tete) else ['pose', Path(tete).as_posix(), S, d.as_posix()] if tete else None
        return [('tour généré (H3)', [*t, 'tour', E, S, json.dumps({k: v[k] for k in ('seed', 'etapes', 'force', 'style', 'turbo', 'dos_auto')} | {'refs': 'photos'} | ({'gris': True} if v.get('hauteurs') else {}))], ici, {}), ('détourage', [*t, 'detoure', S, str(v['vues'])], ici, {}),
                ('splats (InfiniSplat v3)', [P, 'inference.py', '--input_path', f'{S}/scene', '--mode', 'rgb', '--output_path', f'{S}/brut', '--no_depth_rgb'], d, env), ('fond retiré', [*t, 'nettoie', S, *['garde-tour'] * affine], ici, {})] + ([('entraînement', [*t[:-1], (Path(__file__).parent / 'entraine_tour.py').as_posix(), S, *['--garde-tour'] * bool(v.get('hauteurs') or v.get('difix'))], ici, {})] if affine else []) + supplements(v, t, S, ici) + ([('pose', [*t, *pose], ici, {})] if pose else [])
    if m == 'faceanything':
        o = ['--outputs', v['outputs'], '--process-mode', v['process_mode'], '--process-res', str(v['process_res']), '--render-size', str(v['render_size']), '--orbit', v['orbit'],
             '--orbit-amplitude', str(v['orbit_amplitude']), '--orbit-frames', str(v['orbit_frames']), '--conf-percentile', str(v['conf_percentile'])]
        o += [f'--{k.replace("_", "-")}' for k in ('use_predicted_poses', 'no_background_removal') if v[k]] + ['--checkpoint', (Path(v['checkpoint']) if v['checkpoint'] else poids_faceanything(d)).as_posix()]
        return [('faceanything', [P, (Path(__file__).parent / 'faceanything_complet.py').as_posix(), d.as_posix(), '--input', E, '--output', S, *o], d, {})]
    photo = f'{E}/photo_000.png'
    R = Path(tete) if tete else Path(sortie) / '../../../..'          # <tete>/splats/externe/<moteur>/sortie
    R = Path(os.path.normpath(R))
    if m == 'orbite':
        if not v['comfy_dir']: raise ValueError('Orbite : indiquer le dossier de ComfyUI')
        glb = Path(v['maillage']) if v['maillage'] else R / 'export' / f'{R.name}.glb'
        cam = Path(v['camera']) if v['camera'] else (R / 'export' / f'{R.name}_camera.json' if not v['maillage'] else None)
        if not v['maillage'] and not glb.is_file(): raise ValueError('Orbite : exporter d’abord la tête en GLB (étape Export), ou indiquer un maillage')
        o = [f'{S}/orbite', '--photo', photo, '--maillage', glb.as_posix(), *(['--camera', cam.as_posix()] if cam else []), '--comfy', v['comfy'], '--comfy-dir', Path(v['comfy_dir']).as_posix(),
             '--angle', v['angle'], '--largeur', str(v['largeur']), '--graine', str(v['graine']), '--force', str(v['force']), '--fin', str(v['fin'])]
        o += ['--images', str(v['images'])] if v['images'] else []
        for k in ('prompt', 'refmod'): o += [f'--{k}', v[k]] if v[k] else []
        o += [f'--{k}' for k in ('turbo', 'latent', 'kandinsky', 'crossview') if v[k]]
        if v['photo_finale']: o += ['--photo-finale', Path(v['photo_finale']).as_posix()] + (['--angle-finale', str(v['angle_finale'])] if v['angle_finale'] else [])
        return [('orbite', [P, 'orbit_run.py', *o], d, {})]
    if m == 'artifixer':
        scene = Path(v['scene']) if v['scene'] else R / 'splats/externe/orbite/sortie/orbite/colmap'
        if not v['scene'] and not scene.is_dir(): raise ValueError('ArtiFixer : lancer d’abord une orbite, ou indiquer une scène COLMAP')
        o = [(Path(CH['ORBITE']) / 'artifixer_run.py').as_posix(), scene.as_posix(), '--depot', d.as_posix(), '--donnees', Path(v['donnees'] or f'{chemins.moteur("ArtiFixer-data")}').as_posix(), '--ancres-toutes-les', str(v['ancres']), '--modele', v['modele']]
        return [('artifixer', [P, *o], d, {})]
    if m == 'multivues':
        if not v['source']: raise ValueError('Multi-vues : indiquer la vidéo ou le dossier de photos')
        o = ['gs_multivues.py', Path(v['source']).as_posix(), f'{S}/scene', '--images', str(v['images']), '--iterations', str(v['iterations'])] + (['--360'] if v['equirect'] else [])
        return [('multivues', [P, *o], d, {})]
    if m == 'realdense':
        o = ['--input', photo, '--output_npz', f'{S}/flame.npz', '--output_image', f'{S}/controle.jpg', '--model_config', f'configs/model/{v["modele"]}.yaml', '--model_weights', f'weights/realdenseface/{v["modele"]}.pth',
             '--num_expressions', v['expressions'], '--alpha', str(v['alpha'])]
        o += (['--fov_y_deg', str(v['fov'])] if v['fov'] else []) + ([] if v['compile'] else ['--no_compile'])
        cuda = {'CUDA_HOME': CUDA, 'CUDA_PATH': CUDA, 'PATH': CUDA + '/bin' + os.pathsep + os.environ.get('PATH', '')}      # comme rdf.bat dans tete.py
        return [('realdense', [P, 'fit_single_image.py', *o], d, cuda)]
    if m == 'up2you':
        return [('up2you', [P, 'inference_low_gpu.py', '--base_model_path', v['base'], '--segment_model_name', v['segmentation'], '--data_dir', E, '--output_dir', S], d, {})]
    if m == 'sipp':
        q = mesures.lire(R); manque_ = [n for k, n in (('stature_cm', 'stature'), ('masse_kg', 'masse'), ('sexe', 'sexe')) if not q.get(k)]
        if manque_: raise ValueError(f'SIPP : renseigner {", ".join(manque_)} dans les mesures de la personne (étape Corps)')
        o = ['--photo', photo, '--sortie', S, '--url', v['url'], '--tissus', v['tissus'], '--sexe', q['sexe'], '--masse', str(q['masse_kg']), '--taille', str(q['stature_cm'] / 100)]
        return [('sipp', [P, (Path(__file__).parent / 'sipp_client.py').as_posix(), *o], d, {})]
    if m == 'etchx':
        if not v['maillage'] or not v['python2']: raise ValueError('ETCH-X : indiquer le maillage habillé et le python du second environnement')
        o = ['--variant', v['variante'], '--input', Path(v['maillage']).as_posix(), '--output', f'{S}/etape1']
        return [('tension', [P, 'infer_stage1.py', *o], d, {}),
                ('recalage', [python_sur(v['python2']), 'infer_stage2.py', '--variant', v['variante'], '--input', f'{S}/etape1/vis', '--output', f'{S}/etape2', *(['--hand'] if v['mains'] else [])], d, {})]
    if m == 'gsavatar':
        if not v['donnees']: raise ValueError('GaussianAvatar : indiquer le dossier de la vidéo préparée')
        return [('gsavatar', [P, (Path(__file__).parent / 'gsavatar_lance.py').as_posix(), d.as_posix(), Path(v['donnees']).as_posix(), S, '--genre', v['genre'], '--epoques', str(v['epoques']), '--lot', str(v['lot']),
                              '--images', str(v['images_test']), *(['--apparence'] if v['apparence'] else [])], d, {'TORCH_HOME': str(d.parent / 'cache')})]
    if m == 'gtavatar':
        if not v['donnees']: raise ValueError('GTAvatar : indiquer le dossier de la vidéo prétraitée (MonoFaceCompute ou HRAvatar)')
        yml = f'{S}/donnees.yaml'; contenu = f'train_dirs: [{json.dumps(Path(v["donnees"]).as_posix())}]\ndataset_type: {v["type"]}\ntest_set_num: {v["test"]}\nsource_fps: {v["ips"]}\n'
        commun = ['-c', 'configs/1_default.yaml', '-i', yml, '--output_dir', S, '--run_name', 'atelier']
        return [('donnees', [P, '-c', ECRIT, yml, contenu], d, {}),
                ('entrainement', [P, 'train.py', *commun, '--epochs', str(v['epochs'])], d, {}),
                ('rendus', [P, 'render.py', *commun, '--resume_epoch', str(v['epochs']), '--render_test', '--albedo', '--roughness', '--specular', '--normals'], d, {})]
    if m == 'persona':
        if ' ' in S: raise ValueError('PERSONA : le chemin des sorties ne doit pas contenir d’espace (ses scripts ne les protègent pas)')
        sujet = f'atelier_{Path(sortie).parent.name}'.replace(' ', '_'); source = f'{S}/{sujet}'
        o = [('photo', [P, '-c', COPIE, photo, f'{source}/captured/images/0.png'], d, {}),
             ('preparation', [P, 'run_captured.py', '--root_path', source], d / 'preprocess/tools', {}),
             ('vues generees', [P, 'run_generated.py', '--root_path', source], d / 'preprocess/tools', {}),
             ('transfert', [P, '-c', COPIE, source, (d / 'avatar/data/subjects' / sujet).as_posix()], d, {})]
        poids = d / 'avatar/tools/diffused_skinning_weights'
        if not (poids / 'diffused_skinning_weights.npy').is_file(): o.append(('poids de peau', [P, 'make_skinning_weight.py'], poids, {}))
        main = d / 'avatar/main'
        return o + [('entrainement', [P, 'train.py', '--subject_id', sujet], main, {}),
                    ('rendus', [P, 'test.py', '--subject_id', sujet, '--test_epoch', '4'], main, {}),
                    ('pose neutre', [P, 'get_neutral_pose.py', '--subject_id', sujet, '--test_epoch', '4'], main, {}),
                    ('recolte', [P, '-c', COPIE, (d / 'avatar/output/model_dump' / sujet).as_posix(), f'{S}/modele', (d / 'avatar/output/result' / sujet).as_posix(), f'{S}/rendus',
                                 (main / 'neutral_pose').as_posix(), f'{S}/pose_neutre'], d, {})]
    if m == 'disco4d':
        cas = f'atelier_{Path(sortie).parent.name}'; env = {'PYTHONPATH': d.as_posix()}
        o = [('photo', [P, '-c', COPIE, photo, (d / 'data' / cas / 'img/photo.png').as_posix()], d, {}),
             ('preparation', [P, 'lib/data/data_preprocessing.py', f'data/{cas}/img', *(['--process_rgba', '--recenter'] if v['detourer'] else [])], d, env)]
        o += [(n, [P, f, '--dir', cas], d, env) for n, f in (('maillage', 'lib/mesh_utils/main_smplx.py'), ('separation', 'lib/ops/visual_hull.py'), ('gaussiennes', 'lib/gs_utils/main_smplx.py'))]
        return o + [('recolte', [P, '-c', COPIE, (d / 'logs/output' / cas).as_posix(), f'{S}/disco4d'], d, {})]
    if m == 'spark':
        if not v['donnees'] or not v['sequences'].split(): raise ValueError('SPARK : indiquer le dossier des vidéos prétraitées et ses sous-dossiers')
        mf = d / 'MultiFLARE'
        return [('avatar', [P, 'train.py', '--config', Path(v['config']).as_posix(), '--input_dir', Path(v['donnees']).as_posix(), '--train_dir', *v['sequences'].split(),
                            '--output_dir', S, '--run_name', 'atelier', '--iterations', str(v['iterations']), '--save_frequency', str(v['iterations'])], mf, {})]
    if m == 'webavatar':
        if not v['donnees'] or not v['config']: raise ValueError('WebAvatar : indiquer le dossier du sujet et sa configuration (config/…yaml du dépôt)')
        D, C = Path(v['donnees']).as_posix(), Path(v['config']).as_posix(); o = ['--config', C, '--data_dir', D]
        L = [] if Path(D, 'gaussian/lbs_weights_grid.npz').is_file() else [('poids_lbs', [P, 'script/gen_weight_volume.py', '--data_dir', D, '--smpl_path', 'smpl_model/smplx/SMPLX_NEUTRAL.npz'], d, {})]
        return L + [('entrainement', [P, 'train.py', *o, '--out_dir', f'{S}/modele', '--iterations', str(v['iterations'])], d, {}),
                    ('rendus', [P, 'test.py', f'{S}/modele', *o, '--out_dir', f'{S}/rendus', '--num_frames', str(v['images_test'])], d, {})]
    if m == 'vggtface':
        return [('pretraitement', [P, 'preprocess.py', '--image_folder', E, '--output_folder', f'{S}/pretraite'], d, {}), ('maillage', [P, 'vggtface_infer.py', '--BASE_PATHS', f'{S}/pretraite'], d, {})]
    if m == 'lam':
        if not v['mouvement']: return splats
        mouvement = Path(v['mouvement']).as_posix().rstrip('/') + '/'     # LAM lit l'avant-dernier morceau
        o = {'model_name': Path(v['modele']).as_posix() if v['modele'] else 'model_zoo/lam_models/releases/lam/lam-20k/step_045500/', 'image_input': E, 'motion_seqs_dir': mouvement, 'motion_img_dir': 'null',
             'export_video': 'true', 'export_mesh': 'false', 'save_img': 'true', 'save_ply': b(v['save_ply']), 'vis_motion': 'false', 'motion_img_need_mask': 'true', 'render_fps': v['render_fps'],
             'video_dump': f'{S}/video', 'image_dump': f'{S}/images', 'mesh_dump': f'{S}/maillages', 'save_tmp_dump': f'{S}/travail'}
        return splats + [('lam', [P, '-m', 'lam.launch', 'infer.lam', '--config', 'configs/inference/lam-20k-8gpu.yaml', *(f'{k}={x}' for k, x in o.items())], d, {'PYTHONPATH': d.as_posix()})]
    if m == 'iga':
        o = ['--source_image', photo, '--output_folder', S] + (['--driving_images_folder', Path(v['pilotage']).as_posix()] if v['pilotage'] else []) + (['--checkpoint_folder', Path(v['poids']).as_posix()] if v['poids'] else [])
        o += (['--legacy'] if v['legacy'] else []) + (['--assume_fixed_crop_box_for_driving_images'] if v['cadrage_fixe'] else [])
        return [('iga', [P, 'inference.py', *o], d, {})]
    if m == 'gagavatar':
        if not v['pilote']: return splats
        o = ['-i', photo, '-d', Path(v['pilote']).as_posix()] + (['-r', Path(v['poids']).as_posix()] if v['poids'] else []) + (['-f'] if v['resuivre'] else [])
        return splats + [('gagavatar', [P, 'inference.py', *o], d, {})]
    if m == 'safehair':
        o = ['--ckpt', Path(v['poids']).as_posix() if v['poids'] else 'checkpoints/safehair_hair20k.pt', '--image', photo, '--out', S, '--fill', str(v['fill']), '--iters', str(v['iters']), '--formats', v['formats']]
        o += (['--seed', str(v['seed'])] if v['seed'] >= 0 else []) + [f'--{k}' for k in ('no_refine', 'save_raw') if v[k]]
        for k, f in (('parsing_model', 'parsing'), ('landmarker', 'face_landmarker.task')):      # poids poses a cote : sinon leur code les telecharge
            if (d / 'checkpoints' / f).exists(): o += [f'--{k}', (d / 'checkpoints' / f).as_posix()]
        return [('meches', [P, '-m', 'safe_hair.infer_wild', *o], d, {})]
    if m == 'lhmpp':
        o = ['--model_name', v['modele'], '--images_dir', E, '--ref_view', str(v['ref_view']), '--output', f'{S}/corps.ply', '--work_dir', f'{S}/travail'] + (['--pose_dir', Path(v['pose']).as_posix()] if v['pose'] else [])
        return [('lhmpp', [P, 'scripts/inference/to_gs_ply.py', *o], d, {'PYTHONPATH': d.as_posix()})]
    if m == 'pshuman':
        detoure = f'{E}_detoure'
        garde = 'import shutil,sys,pathlib; a,b=map(pathlib.Path,sys.argv[1:]); shutil.rmtree(b,ignore_errors=True); b.mkdir(); [shutil.copy(p,b/p.name) for p in a.glob("*_rmbg.png")]'
        o = {'pretrained_model_name_or_path': 'pengHTYX/PSHuman_Unclip_768_6views', 'validation_dataset.crop_size': v['crop_size'], 'validation_dataset.root_dir': detoure, 'with_smpl': 'false', 'seed': v['seed'],
             'num_views': 7, 'save_mode': 'rgb', 'validation_guidance_scales': v['guidage'], 'pipe_validation_kwargs.num_inference_steps': v['etapes'], 'save_dir': f'{S}/vues', 'recon_opt.res_path': f'{S}/maillage',
             'recon_opt.iters': v['iters'], 'recon_opt.clr_iters': v['clr_iters'], 'recon_opt.save_glb': b(v['save_glb']), 'recon_opt.replace_hand': b(v['replace_hand'])}
        return [('detourage', [P, 'utils/remove_bg.py', '--path', E], d, {}), ('tri', [P, '-c', garde, E, detoure], d, {}),
                ('maillage', [P, 'inference.py', '--config', 'configs/inference-768-6view.yaml', *(f'{k}={x}' for k, x in o.items())], d, {})]
    if m == 'uvfacefusion':
        p3 = Path(CH['PIXEL3DMM']).as_posix(); T = Path(CH['P3D_TRAVAIL']).as_posix()
        env = {'PIXEL3DMM_CODE_BASE': p3, 'PIXEL3DMM_PREPROCESSED_DATA': T + '/preprocessed', 'PIXEL3DMM_TRACKING_OUTPUT': T + '/tracking', 'TORCH_HOME': CH['FACE3D'] + '/torch_home', 'TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD': '1'}      # comme lance_p3d.py : leur uv.ckpt contient sa configuration
        return [('pretraitement', [P, 'preprocess.py', '--image_folder', E, '--output_folder', f'{S}/pretraite'], d, env), ('maillage', [P, 'infer.py', '--BASE_PATHS', f'{S}/pretraite'], d, {})]
    if m != 'cap4d': raise ValueError(f'moteur externe inconnu : {m}')
    env = {'PIXEL3DMM_PATH': Path(CH['PIXEL3DMM']).as_posix(), 'CAP4D_PATH': d.as_posix(), 'PYTHONPATH': d.as_posix(), 'PATH': str(py.parent) + os.pathsep + os.environ.get('PATH', '')}
    exemple = d / 'examples/input/animation/sequence_00'
    anim = Path(v['animation'] or exemple / 'fit.npz').as_posix(); traj = Path(v['trajectoire'] or exemple / 'orbit.npz').as_posix()
    return [('suivi', [CH['BASH'], 'scripts/track_video_pixel3dmm.sh', E, f'{S}/suivi'], d, env),
            ('vues', [P, 'cap4d/inference/generate_images.py', '--config_path', f'configs/generation/{v["generation"]}.yaml', '--reference_data_path', f'{S}/suivi', '--output_path', f'{S}/mmdm', '--batch_size', str(v['batch_size'])], d, env),
            ('avatar', [P, 'gaussianavatars/train.py', '--config_path', f'configs/avatar/{v["avatar"]}.yaml', '--source_paths', f'{S}/mmdm/reference_images', f'{S}/mmdm/generated_images', '--model_path', f'{S}/avatar', '--interval', '5000'], d, env),
            ('animation', [P, 'gaussianavatars/animate.py', '--model_path', f'{S}/avatar', '--target_animation_path', anim, '--target_cam_trajectory_path', traj, '--output_path', f'{S}/animation',
                           '--export_ply', str(int(v['export_ply'])), '--compress_ply', str(int(v['compress_ply']))], d, env)]


def sans_maillage(R):
    """tete creee en splats seulement (splats_seuls.py)"""
    try: return json.loads((Path(R) / 'reglages.json').read_text(encoding='utf-8')).get('forme') == 'aucune'
    except (OSError, ValueError): return False


def photos_de(R, lesquelles):
    """photos de tete d'une tete faite, la principale d'abord"""
    rg = json.loads((R / 'reglages.json').read_text(encoding='utf-8'))
    if rg.get('forme') == 'aucune': fo = {'principale': rg['principale'], 'vues': list(rg['vues'])}
    else: fo = json.loads((next(R.glob('travail/9F-bake-uv-*')) / 'forme.json').read_text(encoding='utf-8'))
    sys.path.insert(0, str(Path(__file__).parent)); from studio_serveur import chemin_photo
    vues = [fo['principale'], *(v for v in fo['vues'] if v != fo['principale'])]
    if lesquelles == 'corps':
        L = [p for p in map(Path, rg.get('photos_corps') or []) if p.is_file()]
        if not L: sys.exit('aucune photo « Corps » pour cette personne : en deposer une, ou choisir « principale »')
        return L
    L = [chemin_photo(rg, v, R.name) for v in (vues if lesquelles == 'toutes' else vues[:1])]
    if not L or not L[0]: sys.exit('photo principale introuvable')
    return [p for p in L if p]


def prepare_photos(photos, dossier):
    """copies png redressees (exif), pour les moteurs qui lisent un dossier"""
    from PIL import Image, ImageOps
    shutil.rmtree(dossier, ignore_errors=True); dossier.mkdir(parents=True)
    for i, p in enumerate(photos):
        with Image.open(p) as im: ImageOps.exif_transpose(im).convert('RGB').save(dossier / f'photo_{i:03d}.png')


# moteurs externes poses sur la tete : fichier de splats/ et couche du studio
POSES = {'facelift': ('tete_facelift', 'splats FaceLift'), 'orbite360': ('tete_orbite360', 'splats Orbite 360')}
POSEURS = {'facelift': 'facelift_tete.py', 'orbite360': 'orbite360.py'}      # script qui pose : pose <tete> <sortie> <depot> [nom]


def retire_pose(R, m):
    f = POSES[m][0]; (R / 'splats' / f'{f}.ply').unlink(missing_ok=True); (R / 'studio' / f'{f}.splat').unlink(missing_ok=True)


def dernier(R, m):
    j = R / 'splats/externe' / m / 'run.json'
    return json.loads(j.read_text(encoding='utf-8')) if j.exists() else None


def capacites(m):
    """Contrat v2 : sorties déclarées, sans présumer leur import ni leur qualification."""
    M = MOTEURS[m]
    types = {
        'sharp': ['gs_statique'],
        'sharp_natif': ['gs_statique'],
        'sapiens': ['gs_statique', 'segmentation'],
        'sapiens1': ['gs_statique', 'segmentation', 'gs_complement'],
        'hybride': ['gs_statique', 'provenance_points'],
        'avatar': ['gs_statique'],
        'match': ['gs_statique'], 'fusion': ['gs_statique'], 'net': ['gs_statique'], 'tete_corps': ['gs_statique'],
        'worldmirror3': ['nuage_points', 'cameras'],
        'worldmirror': ['gs_statique', 'nuage_points', 'cameras', 'cartes'],
        'uika': ['gs_canonique', 'video', 'images_rgba', 'metadata'],
        'facelift': ['gs_statique', 'images_multivues', 'video'],
        'orbite360': ['gs_statique', 'images_multivues'],
        'cap4d': ['modele_avatar', 'gs_anime', 'images_generees'],
        'faceanything': ['nuage_points', 'coordonnees_canoniques', 'suivi', 'cameras', 'cartes', 'video'],
        'uvfacefusion': ['maillage', 'cartes_uv', 'masques'],
        'vggtface': ['maillage', 'pretraitement'],
        'lam': ['gs_canonique', 'video', 'images'],
        'iga': ['images_animees'],
        'gagavatar': ['gs_canonique', 'images_animees'],
        'safehair': ['meches', 'images'],
        'lhmpp': ['gs_corps'],
        'pshuman': ['maillage_texture', 'images_generees'],
        'realdense': ['parametres_flame', 'images'],
        'up2you': ['maillage', 'normales', 'images'],
        'sipp': ['modele_opensim', 'tissus'],
        'etchx': ['modele_smplx'],
        'gsavatar': ['modele_avatar', 'gs_corps', 'images_animees'],
        'gtavatar': ['modele_avatar', 'images_animees', 'cartes'],
        'persona': ['modele_avatar', 'images_animees', 'nuage_points'],
        'disco4d': ['gs_corps', 'maillage'],
        'spark': ['modele_avatar', 'maillage', 'cartes_uv'],
        'webavatar': ['modele_avatar', 'gs_corps', 'images_animees'],
        'orbite': ['images_generees', 'video', 'scene_colmap'],
        'artifixer': ['images_corrigees'],
        'multivues': ['gs_statique', 'scene_colmap'],
    }
    representations = types.get(m, [])
    sorties = [{'type': t, 'repere': None, 'unite': None, 'topologie': None,
                'uv': None, 'provenance': None, 'import_v3': 'non_evalue',
                'qualification': 'non_evaluee'} for t in representations]
    return {'schema': 2, 'representations': representations,
            'sorties_declarees': sorties,
            'sorties_multiples': len(sorties) > 1,
            'execution': 'externe' if M['externe'] else 'worker',
            'qualification': 'non_evaluee',
            'edition_interactive': False,
            'historique_generations': m in ('sharp', 'sapiens', 'sapiens1', 'hybride')}


def fiche(m, val):
    import nuage_libre
    M = MOTEURS[m]; g = nuage_libre.SORTIES.get(m); return {'cle': m, 'nuage': g and g[0], 'aussi_mesh': bool(g and g[1]), 'capacites': capacites(m), **{k: M[k] for k in ('nom', 'texte', 'entrees', 'sorties', 'duree', 'parametres', 'externe', 'categorie')},
                            'presets': [{'nom': n, 'valeurs': valeurs(m, preset=n), 'perso': n not in M['presets']} for n in presets(m)], 'valeurs': val}


def relu(m, o):
    """valeurs gardees d'un calcul precedent, sans ce qui n'existe plus"""
    cases = {p['cle']: p['type'] == 'case' for p in MOTEURS[m]['parametres']}
    try: return valeurs(m, {k: x for k, x in (o or {}).items() if k in cases and (cases[k] or not isinstance(x, bool))})      # une case devenue curseur reprend sa valeur de depart
    except (ValueError, TypeError): return valeurs(m)


def generations(R, m):
    """générations finies d'un moteur posé sur la tête, la plus récente d'abord"""
    L = []; actif = (dernier(R, m) or {}).get('generation')
    for p in (R / 'splats/generations' / m).glob('*/generation.json'):
        try: j = json.loads(p.read_text(encoding='utf-8'))
        except (OSError, ValueError): continue
        f = f'sortie/{POSES[m][0]}.ply'
        if j.get('moteur') != m or f not in j.get('sorties', []): continue
        L.append({'id': p.parent.name, 'date': j.get('date', 0), 'valeurs': j.get('valeurs', {}), 'sorties': [{'nom': Path(f).name, 'octets': j['integrite'][f]['octets']}], 'affichee': p.parent.name == actif})
    return sorted(L, key=lambda x: x['date'], reverse=True)


def reprendre(R, m, identifiant):
    """remet une génération conservée comme résultat publié, sans calcul"""
    S = R / 'splats/generations' / m / identifiant; f = f'{POSES[m][0]}.ply'
    if not (S / 'generation.json').is_file(): raise ValueError('génération inconnue')
    if (dernier(R, m) or {}).get('generation') == identifiant: return dernier(R, m)['valeurs']
    cam = [p.stat().st_mtime for p in R.glob('travail/9F-bake-uv-*/*/cam_tete.npz')]
    j = registre_generations.reprenable(S, m, identifiant, max(cam, default=None))
    if not (S / 'sortie' / f).is_file(): raise ValueError('génération sans nuage posé sur la tête')
    run = json.loads((S / 'run.json').read_text(encoding='utf-8')) | {'cale_sur_la_tete': True}; publie(R / 'splats/externe' / m, S, run)
    tmp = (R / 'splats' / f).with_suffix('.tmp'); shutil.copyfile(R / 'splats/externe' / m / 'sortie' / f, tmp); os.replace(tmp, R / 'splats' / f)
    return j['valeurs']


def externes(R):
    import nuage_libre
    L = []
    for m, M in MOTEURS.items():
        if not M['externe']: continue
        d = dernier(R, m) or {}; S = R / 'splats/externe' / m
        r = config()['installations'].get(m, {}); depot, py = installation(m)
        L.append(fiche(m, relu(m, gardes(R).get(m, d.get('valeurs')))) | {'generations': generations(R, m) if m in POSES else [], 'fait': d.get('etat') == 'fini', 'echec': (d.get('dernier_echec') or {}).get('etat'), 'manque': manque(m), 'dossier': S.as_posix() if S.exists() else None, 'posable': m in POSES, 'couche': (POSES[m][1] if (R / 'splats' / f'{POSES[m][0]}.ply').exists() else None) if m in POSES else nuage_libre.couche(m) if nuage_libre.trouve(R, m) else None,
                 'installation': {'dossier': r.get('dossier', ''), 'python': r.get('python', ''), 'defaut': [depot.as_posix(), py.as_posix()]}})
    return L


def recolte(depot, motif, sortie, depuis):
    """copie ce que le moteur vient d'ecrire dans son depot"""
    for p in Path(depot).glob(motif):
        if p.is_file() and p.stat().st_mtime >= depuis - 2: shutil.copy2(p, Path(sortie) / p.name)


def ecrit_json(p, j):
    p.parent.mkdir(parents=True, exist_ok=True); tmp = p.with_name(p.name + '.tmp')
    tmp.write_text(json.dumps(j, indent=1, ensure_ascii=False), encoding='utf-8'); os.replace(tmp, p)


def publie(actif, S, run):
    """Déplace la sortie de la génération S à l'emplacement publié, sans la copier. La sortie publiée avant retourne dans sa
    propre génération (celles d'avant les générations sont remplacées, comme auparavant). Tout ou rien."""
    try: avant = json.loads((actif / 'run.json').read_text(encoding='utf-8')).get('generation')
    except (OSError, ValueError): avant = None
    range_ = S.parent / str(avant)
    connu = bool(avant) and re.fullmatch('[0-9a-f]{32}', str(avant)) and range_.is_dir() and not (range_ / 'sortie').exists()
    ancien = (range_ if connu else S) / ('sortie' if connu else 'sortie_remplacee')
    actif.mkdir(parents=True, exist_ok=True)
    deplace = publiee = False
    try:
        if (actif / 'sortie').exists(): os.replace(actif / 'sortie', ancien); deplace = True
        os.replace(S / 'sortie', actif / 'sortie'); publiee = True
        ecrit_json(actif / 'run.json', run | {'generation': S.name})
    except OSError:
        if publiee: os.replace(actif / 'sortie', S / 'sortie')
        if deplace: os.replace(ancien, actif / 'sortie')
        raise
    if deplace and not connu: shutil.rmtree(ancien, ignore_errors=True)


def lance(R, m, v, simuler=False):
    R = Path(R).resolve(); actif = R / 'splats/externe' / m; t0 = time.time()
    S = (R / 'splats/simulations' / m if simuler else R / 'splats/generations' / m) / uuid.uuid4().hex
    E = S / 'entrees'
    if not simuler and manque(m): sys.exit(f'{MOTEURS[m]["nom"]} n’est pas installe : ' + ' ; '.join(manque(m)))
    C = commandes(m, v, E, S / 'sortie', R)                                 # verifie les parametres avant d'effacer quoi que ce soit
    photos = photos_de(R, v['photos']) if 'photos' in v else None; shutil.rmtree(S / 'sortie', ignore_errors=True); S.mkdir(parents=True, exist_ok=True)
    if photos: prepare_photos(photos, E)
    (S / 'sortie').mkdir()
    run = {'moteur': m, 'valeurs': v, 'commandes': [{'etape': n, 'argv': c, 'dossier': d.as_posix()} for n, c, d, _ in C], 'etat': 'simule' if simuler else 'en cours', 'cale_sur_la_tete': False}
    ecrit = lambda: (S / 'run.json').write_text(json.dumps(run, indent=1, ensure_ascii=False), encoding='utf-8'); ecrit()
    def echec(etat):
        """garde le résultat publié, mais note l'échec à côté pour que la page le dise"""
        run.update(etat=etat); ecrit()
        precedent = dernier(R, m) or {'moteur': m, 'valeurs': v, 'etat': etat}
        ecrit_json(actif / 'run.json', precedent | {'dernier_echec': {'etat': etat, 'date': time.time(), 'generation': S.name}})
        registre_generations.purge(S.parent, proteger=(S.name,))
        sys.exit(etat)
    for n, c, d, env in C:
        print(f'{MOTEURS[m]["nom"]} : {n}', flush=True)
        if simuler: print('  ' + subprocess.list2cmdline(c)); continue
        r = subprocess.run(c, cwd=d, env={**os.environ, 'PYTHONIOENCODING': 'utf-8', **env})
        if r.returncode: echec(f'echec a l’etape {n} (code {r.returncode})')
    if not simuler:
        if m in RECOLTE: recolte(installation(m)[0], RECOLTE[m], S / 'sortie', t0)
        if not any(p.is_file() for p in (S / 'sortie').rglob('*')): echec('echec : aucune sortie')
        run.update(etat='fini', secondes=int(time.time() - t0)); ecrit()
        registre_generations.manifeste(S, m, v, {}, {'commandes': run['commandes']},
                                        niveau='sortie_moteur', recursif=True)
        pose = m in POSES and (S / 'sortie' / f'{POSES[m][0]}.ply').is_file(); run['cale_sur_la_tete'] = pose
        publie(actif, S, run)
        if pose: tmp = R / 'splats' / f'{POSES[m][0]}.tmp'; shutil.copy2(actif / 'sortie' / f'{POSES[m][0]}.ply', tmp); os.replace(tmp, tmp.with_suffix('.ply'))
        elif m in POSES: retire_pose(R, m)
        registre_generations.purge(S.parent)
    print(f'MOTEUR_FINI={((S if simuler else actif) / "sortie").as_posix()}')
    return run | {'dossier_execution': S.as_posix()}


if __name__ == '__main__':
    a = [x for x in sys.argv[1:] if x != '--simuler']
    if len(a) < 2 or a[1] not in MOTEURS or not MOTEURS[a[1]]['externe']: sys.exit(__doc__)
    try: lance(a[0], a[1], valeurs(a[1], json.loads(a[2]) if len(a) > 2 else {}), '--simuler' in sys.argv)
    except ValueError as e: sys.exit(str(e))
