"""English texts for names that come from the compute server or from older workspaces. Values sent back stay untouched."""
import re

NAMES = {
    "maillage": "Mesh", "splats": "Splats", "cheveux": "Hair", "cheveux en meches": "Hair strands", "interieur de la bouche": "Mouth interior",
    "avatar photo": "FlexAvatar splats", "splats MATCH": "MATCH splats", "splats FaceLift": "FaceLift splats", "splats Orbite 360": "Orbit 360 splats",
    "splats Sapiens2": "Sapiens2 splats", "splats SHARP": "SHARP splats", "nuage SHARP natif": "SHARP splats", "splats hybrides (peau, cheveux, non vu)": "Hybrid splats",
    "splats fusion": "Merged splats", "splats nets": "Sharper splats", "tete et corps en splats": "Head and body splats", "complement FLAME": "FLAME filler",
    "GNM (Google), texture des photos": "GNM (Google), photo texture", "GNM brut (alignement indisponible)": "GNM (Google), not aligned",
    "Sapiens2 brut (photo principale, sans calage)": "Sapiens2 points of the photo", "bord interne des paupieres": "Inner eyelid rim", "cils": "Eyelashes", "sourcils": "Eyebrows",
    "coins de l oeil (caroncule)": "Eye corners", "film de larme": "Tear film", "cornee": "Cornea", "corps (sous-couche unie)": "Body", "habit : bas": "Clothes, bottom",
    "habit : haut": "Clothes, top", "chaussures": "Shoes", "Agrandir ×2 · Lanczos": "Upscale ×2 · Lanczos", "Contours": "Edges", "Nuage depuis une carte de profondeur": "Points from a depth map",
    "Recadrage centré": "Centred crop", "Fix · Transformation": "Fix · Transform", "Déformation du visage": "Face deformation",
    "Orbite 360": "Orbit 360", "SHARP natif": "SHARP", "Sapiens2 5B, toutes les photos": "Sapiens2 · several photos", "Sapiens2 5B, une photo": "Sapiens2 · one photo",
    # presets
    "Défaut": "Default", "Rapide, sans détail": "Fast, no detail", "Sans détail deviné": "No guessed detail", "Aperçu": "Preview", "Poussé": "High quality", "Plus de définition": "More definition",
    "Sans miroir": "No mirror", "Dense, 1 point par pixel": "Dense, 1 point per pixel", "Calé et comblé (ancien réglage)": "Aligned and filled (old setting)", "Essai d’installation": "Installation test",
    "Rapide": "Fast", "Moyen": "Medium", "Géométrie seule": "Geometry only", "Détail, une par une": "Detail, one by one",
    # parameters
    "Détail des photos sur le visage": "Photo detail on the face", "Agrandir les petites photos (détail deviné)": "Upscale small photos (guessed detail)", "Définition du détail": "Detail resolution",
    "Pas de réglage fin": "Fine-tuning steps", "Photos données au moteur": "Photos given to the engine", "Graine": "Seed", "Guidage des vues générées": "Generated view guidance",
    "Étapes de diffusion": "Diffusion steps", "Détourer avec Sapiens2": "Cut out with Sapiens2", "Poser sur la tête": "Place on the head", "Vues gardées pour les splats": "Views kept for the splats",
    "Force du LoRA d’orbite": "Orbit LoRA strength", "Style d’orbite": "Orbit style", "Inventer le dos depuis le contour": "Invent the back from the outline",
    "contour de face retourné puis FLUX 3 Klein ; utile avec une photo de profil": "front outline turned over, then FLUX 3 Klein; useful with a profile photo",
    "toutes : les autres photos guident le tour, chacune placée à son angle mesuré": "all: the other photos guide the turn, each at its measured angle", "Turbo, 4 étapes": "Turbo, 4 steps", "Tours d’en haut et d’en bas (±30°)": "Raised and lowered turns (±30°)", "Réparer les vues avec Difix": "Repair views with Difix",
    "environ 20 min de plus ; bien meilleur vu de haut et de bas, rien de visible à hauteur des yeux ; inventé": "about 20 more minutes; much better seen from above and below, no visible change at eye level; invented",
    "quelques minutes de plus ; nettoie surtout les yeux et le bas du visage ; peut un peu changer la forme ; recherche, non commercial": "a few more minutes; mostly cleans eyes and lower face; may change the shape slightly; research use, non-commercial",
    "Entraîner les splats sur tout le tour": "Train the splats on the whole turn",
    "environ 2 min de plus ; gardé seulement s’il fait mieux sur des images jamais apprises": "about 2 more minutes; kept only if better on frames never trained on",
    "orb360 : tour horaire minuté ; fige : instant figé, la photo au début et à la fin": "orb360: timed clockwise turn; fige: frozen moment, the photo first and last", "bien plus rapide, moins régulier": "much faster, less regular", "Caler chaque photo sur la principale": "Align each photo to the main one", "Finir le calage sur les traits du visage (essai)": "Refine alignment on facial features (trial)",
    "Retirer ce qui contredit la photo principale": "Remove what contradicts the main photo", "Accorder les couleurs entre photos": "Match colours between photos",
    "Côté jamais photographié : l’autre en miroir": "Unseen side: mirror the other one", "Orienter les points avec les normales 5B": "Orient points with the 5B normals", "Boucher les fentes de peau": "Close skin gaps",
    "Plus de définition : 4 fois plus de points, détail deviné": "More definition: 4 times more points, guessed detail", "Relief forcé sur notre forme (peut déchirer de côté)": "Force depth onto our shape (may tear on the sides)",
    "Combler le non-vu avec la texture": "Fill unseen areas with the texture", "Force du calage": "Alignment strength", "Un point tous les n pixels": "One point every n pixels",
    "Ruptures de profondeur (fenêtre px)": "Depth breaks (window, px)", "Seuil de rupture (m)": "Break threshold (m)", "Limiter le calage à la peau": "Align skin only",
    "Lissage par classe (pixels de grille)": "Smoothing per class (grid pixels)", "Seuil de pente parasite (0 : désactivé)": "Stray slope threshold (0: off)", "Lissage du détecteur de pente": "Slope detector smoothing",
    "Lissage des normales (mm)": "Normal smoothing (mm)", "Limiter l’étirement des splats": "Limit splat stretching", "Étirement maximal (empreintes pixel)": "Maximum stretch (pixel footprints)",
    "Seuil des points volants (m ; 0 : désactivé)": "Floating point threshold (m; 0: off)", "Seuil des rideaux (cosinus ; 0 : désactivé)": "Curtain threshold (cosine; 0: off)", "Points de comblement": "Filler points",
    "Focale de remplacement": "Focal length override", "Photos aussi en miroir": "Also use mirrored photos", "Sorties": "Outputs", "Traitement": "Processing", "Définition du modèle": "Model resolution",
    "Taille des vidéos": "Video size", "Mouvement de caméra": "Camera motion", "Amplitude (degrés)": "Amplitude (degrees)", "Images d’orbite (une seule photo)": "Orbit frames (single photo)",
    "Écarter les points peu sûrs (centile)": "Drop uncertain points (percentile)", "Repère commun aux vues (poses prédites)": "Shared space for all views (predicted poses)", "Garder le fond": "Keep the background",
    "Vues générées": "Generated views", "Entraînement de l’avatar": "Avatar training", "Taille de lot": "Batch size", "Exporter le PLY animé": "Export the animated PLY", "PLY compressé": "Compressed PLY",
    "Taille de calcul": "Computation size", "Points incertains retirés (%)": "Uncertain points removed (%)", "Splats au plus": "Most splats kept",
    # hints
    "côté long, en pixels ; baisser si la mémoire manque": "longest side, in pixels; lower it when memory runs out",
    "avec détail seulement": "only with detail on", "0 : sortie directe du réseau": "0: raw network output", "au-delà de 16, une carte de 24 Go déborde et ralentit beaucoup": "above 16, a 24 GB card overflows and slows down a lot",
    "le détourage de FaceLift garde aussi les personnes derrière": "FaceLift's own cut-out also keeps people behind", "sans effet si le calage est décoché": "no effect when alignment is off", "0 : désactivé ; 1 : automatique": "0: off; 1: automatic",
    "en bloc : une rotation, une échelle, une position ; décoché, pas d’affichage ni de note": "as a block: one rotation, one scale, one position", "sourcils, yeux, nez ; accord mesuré en hausse, mais raccords parfois plus visibles": "brows, eyes, nose; better measured match, but seams may show more",
    "environ 5 minutes ; détail inventé par l’agrandissement, jamais mesuré": "about 5 minutes; detail invented by the upscaler, never measured", "vide : réglage caméra de la photo principale": "empty: camera of the main photo",
    "ensemble : plus cohérent ; une par une : plus détaillé": "all at once: more consistent; one by one: more detail", "28, 210, 420 ou 840 images de 512 px": "28, 210, 420 or 840 images of 512 px",
    "1 000 à 100 000 itérations": "1,000 to 100,000 iterations", "peut provoquer un tremblement": "may cause jitter",
}
ERRORS = (
    (r"un calcul est (déjà )?en cours.*", "A computation is already running."),
    (r"un moteur externe tourne.*", "An engine is already running."),
    (r"personne inconnue", "Unknown head."),
    (r"Fix sans objet : (.+)", r"Not applicable: \1"),
    (r"Fix refusé : (.+)", r"Fix refused: \1"),
    (r"Fix arrêté.*", "Fix stopped: it took too long."),
    (r"(.+) n’est pas installé", r"\1 is not installed."),
    (r"Rien à retirer : aucun point sur le fond.*", "Nothing to remove: no point on the background."),
    (r"Rien à corriger sur cette tête.*", "Nothing to correct on this head."),
    (r"Rien à corriger : la couleur.*", "Nothing to correct: the colour is already right for this fix."),
    (r"Rien à corriger : le crâne.*", "Nothing to correct: the skull already leaves room for the hair in the photo."),
    (r"Le haut des cheveux ne se voit pas.*", "The top of the hair is not visible in the photo, so the skull cannot be checked."),
    (r"Le relief Sapiens2 de la photo.*", "The Sapiens2 depth of this photo cannot correct this head."),
    (r"Les deux têtes ne se superposent pas.*", "The two heads do not line up on this photo, probably too much in profile. Try a front-facing photo."),
    (r"Ce moteur ne garde déjà que la personne.*", "This engine already keeps the person only."),
    (r"B n’a pas de corps.*", "B has no body."),
    (r"(?:Pile : )?les deux têtes ne se superposent pas.*", "The two heads do not line up on this photo."),
    (r"(?:Pile : )?visage introuvable.*", "No face found on the main photo."),
    (r"Forme et couleur à zéro.*", "Shape and colour are both at zero: nothing to mix."),
    (r"Aucun modèle d’agrandissement local.*", "No local upscaling model is ready."),
    (r"Il faut une tête en maillage.*", "A mesh head is required."),
    (r".*visage non repéré.*", "No face found in the photo."),
    (r".*(personne non trouvée|personne introuvable).*", "No person found in the photo."),
    (r".*visage introuvable.*", "No face found in the main photo."),
    (r".*mémoire vive presque pleine.*", "Memory is almost full: close some programs and try again."),
    (r".*presque tous les splats sont hors.*", "The generated orbit is not consistent: change the seed."),
    (r"angles ou taille hors limites", "Angles or size out of range."),
    (r"Fond : (.*)", r"Background: \1"),
    (r".*Rien trouvé pour : (.*)", r"Not found on this result: \1"),
    (r".*Il ne resterait rien.*", "Nothing would be left: remove a word."),
    (r".*Aucun point ne correspond.*", "Nothing matches: nothing to hide."),
    (r".*résultat (trop petit|3D illisible|introuvable).*", "This result cannot be cut."),
    (r".*maillage illisible.*", "This mesh cannot be cut."),
    (r".*Carte de longueur vide.*", "The length map is empty: paint grey or white where hair is wanted."),
    (r".*Aucune expression.*", "No expression available on this head."),
    (r".*Points perdus tout de suite.*", "The points were lost at once: place them on a sharp, contrasted detail."),
    (r".*Corps trop peu visible.*", "The body is not visible enough for the pose: turn the pose off."),
    (r".*(Pose introuvable|Modèle de pose absent).*", "No body pose found: turn the pose off."),
    (r".*Extrait trop court.*", "The part of the video is too short."),
    (r".*Extrait trop long.*", "The part of the video is too long: 3000 images at most."),
    (r".*aucune image lue.*", "No image could be read in this part of the video."),
    (r".*(focale EXIF|EXIF).*", "This photo has no camera data: try Auto."),
    (r"focale : calcul en échec", "The focal test failed."),
    (r"Erreur Atelier", "Compute server error"),
)
WORDS = {"principale": "main photo", "toutes": "all photos", "all-at-once": "all at once", "one-by-one": "one by one", "low_quality": "low", "medium_quality": "medium", "high_quality": "high", "default": "full", "debug": "test only"}


def name(text):
    """Known French name in English, anything else unchanged."""
    if text in NAMES:
        return NAMES[text]
    if found := re.fullmatch(r"Test de focale · (.*)", text or ""):
        return "Focal length test · " + found[1]
    if found := re.fullmatch(r"nuage (.+)", text or ""):
        return found[1] + " splats"
    return text


def error(text):
    first = str(text).strip()
    for pattern, english in ERRORS:
        if found := re.fullmatch(pattern, first, re.S):
            return found.expand(english) if "\\1" in english else english
    return first


def engine(m):
    """Engine card: texts in English, plus a label for each raw choice."""
    return {**m, "nom": name(m.get("nom", m["cle"])), "presets": [{**p, "nom": name(p["nom"])} for p in m.get("presets", [])],
            "parametres": [{**p, "nom": name(p.get("nom", p["cle"])), "aide": name(p.get("aide", "")),
                            **({"labels": {str(c): WORDS.get(str(c), str(c)) for c in p["choix"]}} if p.get("choix") else {})} for p in m["parametres"]]}


def items(found, label, known):
    """Workspace names, read in English; the file on disk keeps what it had."""
    for x in found:
        key = x.get("modifier")
        if "name" in x:
            x["name"] = "Fix · " + label(key) if key and known(key) else name(x["name"])
        for r in x.get("recipe") or ():
            r["nom"] = label(r["cle"]) if known(r["cle"]) else name(r["nom"])
    return found
