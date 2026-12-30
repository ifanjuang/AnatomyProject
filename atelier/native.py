"""Client du serveur Atelier existant. Aucune URL arbitraire ou redirection."""
from http.client import HTTPConnection, HTTPException as ProtocolError
import json
from pathlib import Path
import re
import shutil
from urllib.parse import quote, urlsplit, unquote
from uuid import uuid4

from fastapi import HTTPException
from pydantic import BaseModel, Field
from typing import Literal

import english
import guide
import lab


def call(route, data=None, output=None):
    client = HTTPConnection("127.0.0.1", 8780, timeout=3600 if data is not None or output else 60)
    try:
        binary = isinstance(data, bytes)
        body = data if binary or data is None else json.dumps(data).encode()
        client.request("GET" if data is None else "POST", route, body,
                       {"Content-Type": "application/octet-stream" if binary else "application/json"})
        response = client.getresponse()
        if response.status != 200:
            error = response.read(65536)
            raise HTTPException(502, english.error(json.loads(error).get("erreur", "Erreur Atelier")))
        if output:
            with output.open("xb") as f:
                shutil.copyfileobj(response, f)
            if response.length or not output.stat().st_size:
                raise HTTPException(502, "Incomplete file")
        else:
            return json.loads(response.read())
    except (OSError, ValueError, ProtocolError) as err:
        raise HTTPException(503, "Compute server unavailable on 127.0.0.1:8780") from err
    finally:
        client.close()


def image(route):
    client = HTTPConnection("127.0.0.1", 8780, timeout=30)
    try:
        client.request("GET", route)
        response = client.getresponse()
        if response.status != 200:
            raise HTTPException(404, "Missing thumbnail")
        return response.read()
    except (OSError, ProtocolError) as err:
        raise HTTPException(503, "Compute server unavailable on 127.0.0.1:8780") from err
    finally:
        client.close()


# Corrections de tete/atelier.py pour GNM et Pixel3DMM : (onglet, groupe, nom).
# Toutes coupées à la génération : le moteur sort tel quel, chaque fix se rajoute ensuite.
FIXES = {
    "freeuv": ("fix", "Empty areas", "Invented by FreeUV"),
    "relief": ("fix", "Shape", "Face relief (Face Anything)"),
    "visage_contour": ("fix", "Shape", "Face contours"),
    "menton": ("fix", "Shape", "Chin height"),
    "nez_forme": ("fix", "Shape", "Nose shape"),
    "nez_dos": ("fix", "Shape", "Nose bridge (profile photos)"),
    "paupieres": ("fix", "Shape", "Eye contours"),
    "levres_forme": ("fix", "Shape", "Lip shape"),
    "meches": ("fix", "Skin", "Hair removed from the skin"),
    "peau_commune": ("fix", "Skin", "Skin shared by all photos (at least 4)"),
    "peau_visage": ("fix", "Skin", "Coloured light and strands removed"),
    "peau_yeux": ("fix", "Skin", "Skin around the eyes"),
    "nez_peau": ("fix", "Skin", "Shadow in the nose crease"),
    "pli_paupiere": ("fix", "Skin", "Eyelid crease"),
    "levres": ("fix", "Skin", "Lip material"),
    "cornee": ("details", "Lashes, brows, eyelids", "Cornea, photo reflection removed"),
    "humide": ("details", "Lashes, brows, eyelids", "Wet eyelid rim"),
    "cils": ("details", "Lashes, brows, eyelids", "Eyelashes"),
    "sourcils": ("details", "Lashes, brows, eyelids", "Eyebrows"),
    "peau": ("materiaux", "Skin detail", "Detailed skin (fine relief)"),
    "grain": ("materiaux", "Skin detail", "Stronger skin grain"),
    "pores": ("materiaux", "Skin detail", "Pore relief"),
    "sr_photos": ("materiaux", "Skin detail", "Photo super-resolution (guessed detail)"),
}
# Empty areas de la peau prises sur une autre tête, créée d'abord si elle manque : (moteur, nom).
FILLS = {
    "remplir_avatar": ("avatar", "Taken from FlexAvatar"),
    "remplir_facelift": ("facelift", "Taken from FaceLift"),
}
# Fix de topologie (tete/fix_tete.py) : ils agissent sur le résultat, quel que soit le moteur qui l'a fait.
# Sur une tête en maillage, mêmes points et même UV que la base : (onglet, groupe, nom, minutes).
HEADS = {
    "sapiens_forme": ("fix", "Shape", "Face relief (Sapiens2)", 1),
    "crane": ("fix", "Shape", "Skull height under the hair", 1),
    "balance": ("fix", "Colour", "Photo white balance", 1),
    "levres_teinte": ("fix", "Colour", "Lip colour from the photo", 1),
    "peau_photo": ("fix", "Colour", "Photo colour, lighting included", 1),
    "peau_avatar": ("fix", "Colour", "Skin detail from FlexAvatar (guessed)", 5),
    "kandinsky": ("materiaux", "Skin detail", "Kandinsky finish (guessed detail)", 2),
}
# Fix qui lisent d'autres photos de la même personne : (onglet, groupe, nom, minutes, photos en plus au moins, aide).
WITH_PHOTOS = {
    "nez_profil": ("fix", "With extra photos", "Nose bridge from a profile", 6, 1, "Add at least one sharp profile photo, hair away from the nose."),
    "contour_profil": ("fix", "With extra photos", "Forehead, cheeks and chin from other angles", 6, 1, "Add a profile or three-quarter photo."),
    "peau_photos": ("fix", "With extra photos", "Skin shared by all photos", 8, 3, "Add at least 3 other photos, from several angles."),
}
HEADS |= {k: v[:4] for k, v in WITH_PHOTOS.items()}
# Sur des splats : le résultat prend la place de la base à l'écran. (groupe, nom, bases, moteur à créer s'il manque, minutes)
_FULL, _FACE = ("facelift", "orbite360", "avatar", "match"), ("sapiens", "sapiens1", "sharp_natif")
PLACED = _FULL + _FACE  # moteurs posés dans la caméra de la photo : le labo peut comparer leur relief
SPLATS = {
    "completer_facelift": ("Complete the head", "Sides and back from FaceLift", _FACE, "facelift", 4),
    "completer_avatar": ("Complete the head", "Sides and back from FlexAvatar", _FACE, "avatar", 5),
    "completer_orbite360": ("Complete the head", "Sides and back from Orbit 360 (generated)", _FACE, "orbite360", 8),
    "visage_sapiens": ("Closer face", "Face from Sapiens2", _FULL, "sapiens1", 3),
    "visage_sharp": ("Closer face", "Face from SHARP", _FULL, "sharp_natif", 3),
    "fond": ("Background", "Background removed", ("sharp_natif",), None, 1),
    "net": ("Sharpness", "Sharper splats (guessed detail)", (*_FULL, "sapiens", "sapiens1"), None, 4),
}
WITH_PHOTOS["profondeur_photos"] = ("fix", "With extra photos", "Face depth measured on other photos", 2, 1, "Add at least one profile or three-quarter photo of the same person. Starts from the raw output, never from another fix.")
SPLATS["profondeur_photos"] = ("With extra photos", "Face depth measured on other photos", PLACED, None, 2)
# Propres à un moteur : ils s'appuient sur ses données à lui, pas sur la topologie.
ENGINE = ("cornee",)
EMPTY = ("freeuv", *FILLS)  # trois façons de remplir les mêmes zones : une seule active à la fois
# Cheveux et iris choisis à la demande : la clé porte le choix, un seul actif par famille.
HAIR = re.compile(r"cheveux_(photo|\d{1,8})")
IRIS = re.compile(r"iris_(auto|[0-7])_(photo|iris)_([2-5]\d|60)")
# Éléments cachés ou isolés par segmentation, sur le résultat de n'importe quel moteur : la clé porte les mots cherchés.
SEGMENT = re.compile(r"seg_(hide|keep)_(\d\d)_([a-z0-9]+(?:-[a-z0-9]+)*(?:_[a-z0-9]+(?:-[a-z0-9]+)*){0,7})")
# Pièces ajoutées à une tête sans la refaire : (nom, fichiers).
PIECES = {
    "poils": ("Fine hair", [["Fine hair", "poils.glb", "mesh"], ["Hair length", "longueur.png", "map"], ["Hair density", "densite.png", "map"], ["Hair direction", "sens.png", "map"]]),
    "expressions": ("Expressions and teeth", [["Teeth and tongue", "bouche.glb", "mesh"], ["shapes", "expressions.bin", "data"], ["list", "expressions.json", "data"]]),
}
# Fix sans effet dans certains cas : moteurs concernés, photos nécessaires. L'interface n'envoie qu'une photo.
ONLY = {"cornee": ("gnm",)}
PHOTOS = {"peau_commune": "at least 4 photos", "nez_dos": "an extra profile photo"}
TEXTURES = ("1024", "2048", "4096", "8192", "16384", "auto")
# Mêmes corrections, côté moteurs de splats : réglages à cocher coupés par défaut.
SPLAT_FIXES = {
    "avatar": ("detail", "agrandir"),
    "sapiens": ("affiner", "image", "contredit", "couleur", "miroir", "fentes", "definition"),
    "sapiens1": ("caler", "combler", "conformer_peau_seule", "limiter_etirement"),
}


def known(key):
    return key in FIXES or key in FILLS or key in HEADS or key in SPLATS or key in PIECES or bool(HAIR.fullmatch(key) or IRIS.fullmatch(key) or SEGMENT.fullmatch(key) or lab.KEY.fullmatch(key) and lab.read(key))


def fits(key, engine):
    """Le fix agit-il sur une tête faite par ce moteur avec une seule photo ?"""
    if key in SPLATS:
        return engine in SPLATS[key][2]
    if SEGMENT.fullmatch(key):
        return True
    if lab.KEY.fullmatch(key):
        return engine in PLACED
    return known(key) and key not in PHOTOS and engine in ONLY.get(key, ("gnm",) if IRIS.fullmatch(key) else ("gnm", "p3d"))


def family(key):
    """Fix qui se remplacent au lieu de s'additionner."""
    return "vide" if key in EMPTY else "splats" if key in SPLATS or SEGMENT.fullmatch(key) or lab.KEY.fullmatch(key) else "couleur" if key in ("peau_photo", "peau_avatar") else key.split("_")[0] if HAIR.fullmatch(key) or IRIS.fullmatch(key) else None


# Ce que chaque moteur sort et accepte. parts : ce qu'il reconstruit ; choose : tête et corps au choix ;
# many : plusieurs photos utiles ; advised : nombre conseillé ; sequence : images d'une orbite ou d'une vidéo.
def _card(output, parts, many=False, sequence=False, choose=False, advised=1, note=""):
    return dict(output=output, parts=list(parts), many=many, sequence=sequence, choose=choose, advised=advised, note=note)


CARDS = {
    "gnm": _card("mesh", ["head"], many=True, note="Full textured head, one photo is enough."),
    "p3d": _card("mesh", ["head"], many=True, note="Full textured head, one photo is enough."),
    "sam3d": _card("mesh", ["head", "body"], many=True, choose=True, note="Body shape guessed from the photo, joined to a GNM head. The photo should show the body."),
    "gnm_body": _card("mesh", ["head", "body"], choose=True, note="Body built from your measurements, not from the photo. Joined to a GNM head."),
    "anny": _card("mesh", ["head", "body"], choose=True, note="Average adult body, joined to a GNM head."),
    "uvfacefusion": _card("mesh", ["head"], many=True, sequence=True, advised=16, note="Face mask only: no skull, no colour. Needs several angles; 16 is best."),
    "vggtface": _card("mesh", ["head"], many=True, sequence=True, advised=16),
    "avatar": _card("gs", ["head"], many=True, note="Full head with hair."),
    "facelift": _card("gs", ["head"], note="Full head from one photo."),
    "orbite360": _card("gs", ["head"], many=True, advised=2, note="Full head from one generated orbit. A real profile photo guides the turn."),
    "sapiens": _card("gs", ["head", "body"], many=True, sequence=True, advised=3, note="Needs several photos of the same moment."),
    "sapiens1": _card("gs", ["head", "body"], note="Very faithful from the front, empty on the sides."),
    "sharp_natif": _card("gs", ["head", "body"], note="The whole photo, background included."),
    "match": _card("gs", ["head"], many=True, sequence=True, advised=3, note="Full head, softer."),
    "lam": _card("gs", ["head"], note="Good from the front, streaked from the side, face-coloured at the back."),
    "uika": _card("gs", ["head"], many=True, advised=3, note="Sharp from the front and sides, blurred at the back."),
    "gagavatar": _card("gs", ["head"], note="Good from the front, distorted in profile, face-coloured at the back."),
    "worldmirror": _card("gs", ["head", "body"], many=True, sequence=True, advised=8, note="The whole scene, background included. Move the camera, not the person."),
    "worldmirror3": _card("points", ["head", "body"], many=True, sequence=True, advised=16, note="The whole scene as coloured points, no surface. Very precise when the camera moves around a still person; wrong when the person turns."),
    "cap4d": _card("gs", ["head"], many=True, advised=4, note="Animatable head. Takes hours."),
    "faceanything": _card("points", ["head"], many=True, sequence=True, note="Points seen from the main photo, no surface and no back. Other photos are read with it but not shown."),
}
BODIES = {"sam3d": ("sam3d", "SAM 3D Body"), "gnm_body": ("gnm", "GNM Body"), "anny": ("anny", "Anny Body")}
FRONT = ("sharp_natif", "sapiens", "sapiens1")  # vus de face seulement
AT_REST = ("lam", "uika", "gagavatar")  # moteurs d'avatar : seule leur tête au repos est prise
SCENE = ("sharp_natif", "worldmirror")  # seuls moteurs qui gardent le décor
WHOLE = ("worldmirror", "worldmirror3")  # le décor sert à placer les caméras ; retiré avant, il devient un mur blanc
# À installer et essayer : (onglet, sortie, nom, ce qui manque). Affiché, jamais proposé comme utilisable.
TODO = [
    ("generate", "mesh", "VGGTFace", "replaced by UVFaceFusion, same authors"), ("generate", "mesh", "UP2You", "needs the SMPL-X files"), ("generate", "mesh", "SPARK", "needs prepared videos"),
    ("generate", "gs", "LHM++", "needs the SMPL-X files (free account)"), ("generate", "gs", "GaussianAvatar", "installed, needs a prepared video"), ("generate", "gs", "UIKA", "not installed"), ("generate", "gs", "LAM", "not installed"),
    ("generate", "gs", "InstantGaussianAvatar", "download link refused, and needs the Basel face model (registration)"), ("generate", "gs", "GAGAvatar", "not installed"), ("generate", "gs", "PERSONA", "needs SMPL-X"), ("generate", "gs", "Disco4D", "needs SMPL-X"),
    ("generate", "gs", "GTAvatar", "Linux only"), ("generate", "gs", "WebAvatar", "needs a calibrated capture"), ("generate", "gs", "HeadsUp", "no code published"), ("generate", "gs", "FlexAvatar++", "no code published"),
    ("generate", "gs", "WorldMirror 2", "not installed"), ("generate", "points", "WorldMirror 3", "not installed"),
    ("fix", "mesh", "ETCH-X", "body under clothes, needs SMPL-X"), ("fix", "gs", "ArtiFixer", "not installed, needs Docker"),
]


def catalogue(found):
    """Cartes des moteurs utilisables, puis ce qui reste à installer."""
    ready = {m["cle"] for m in found if m["pret"]}
    names = {m["cle"]: m["nom"] for m in found} | {"gnm": "GNM", "p3d": "Pixel3DMM"} | {k: v[1] for k, v in BODIES.items()}
    cards = [dict(card, cle=k, nom=names[k], whole=k in WHOLE, **guide.described(k)) for k, card in CARDS.items() if k in ("gnm", "p3d", *BODIES) or k in ready]
    done = {c["nom"] for c in cards}
    todo = [dict(tab=t, output=o, nom=n, needs=w) for t, o, n, w in TODO if n not in done]
    if "cap4d" not in ready:
        todo.append(dict(tab="generate", output="gs", nom="CAP4D", needs="tried: over an hour, and weaker than FlexAvatar beyond 60°"))
    return cards, todo


def side(key, head, photos=(), made=None, scene=False):
    """Calcul rangé à côté de la tête, sans la refaire : route, demande, dossier et fichiers du résultat."""
    if lab.KEY.fullmatch(key):
        return dict(tete="labo_"+uuid4().hex[:12], route="labo", dossier="labo", depot=str(made), depose="labo", lab=key,
                    demande=dict(tete=head, fix=lab.demand(key), garde=True),
                    fichiers=[["splats", "resultat.splat", "gs"], ["Before and after", "planche.jpg", "analysis"]])
    if found := SEGMENT.fullmatch(key):
        name = "segment_"+uuid4().hex[:12]
        return dict(tete=name, route="segment", dossier="segment", depot=str(made),
                    demande=dict(mode=found[1], seuil=int(found[2])/100, mots=[w.replace("-", " ") for w in found[3].split("_")], scene=scene),
                    fichiers=[["maillage", "resultat.glb", "mesh"] if made.suffix == ".glb" else ["splats", "resultat.splat", "gs"]])
    if key in PIECES:
        return dict(tete=head, route="details", demande=dict(quoi=key), dossier="details/"+key, fichiers=PIECES[key][1])
    if key in FILLS:
        engine = FILLS[key][0]
        return dict(tete=head, route="remplir", demande=dict(moteur=engine), dossier="remplissage/"+engine,
                    fichiers=[["maillage", "tete.glb", "mesh"], ["albedo.png", "albedo.png", "map"]])
    if key in HEADS or key in SPLATS:
        files = [["maillage", "tete.glb", "mesh"], ["albedo.png", "albedo.png", "map"]] if key in HEADS else [["splats", "resultat.splat", "gs"]]
        return dict(tete=head, route="fix", demande=dict(cle=key, **({"photos": list(photos)} if photos else {})), dossier="fix/"+key, fichiers=files)
    if found := HAIR.fullmatch(key):
        return dict(tete=head, route="details", demande=dict(quoi="cheveux", source=found[1]), dossier="details/"+key,
                    fichiers=[["cheveux", "meches.glb", "mesh"]])
    if found := IRIS.fullmatch(key):
        return dict(tete=head, route="details", dossier="details/"+key,
                    demande=dict(quoi="iris", iris=found[1], couleur=found[2], pupille=int(found[3])/100),
                    fichiers=[["maillage", "tete.glb", "mesh"], ["albedo.png", "albedo.png", "map"]])


def backdrop(engine):
    """Fix qui retire le décor du résultat."""
    return "fond" if engine in SPLATS["fond"][2] else "seg_keep_40_person"


def label(key):
    if lab.KEY.fullmatch(key):
        return lab.label(key)
    if found := SEGMENT.fullmatch(key):
        return ("Hide: " if found[1] == "hide" else "Keep only: ") + ", ".join(w.replace("-", " ") for w in found[3].split("_"))
    if key in PIECES:
        return PIECES[key][0]
    if key in FIXES:
        return FIXES[key][2]
    if key in HEADS:
        return HEADS[key][2]
    if key in SPLATS:
        return SPLATS[key][1]
    if key in FILLS:
        return "Empty areas t" + FILLS[key][1][1:]
    if found := HAIR.fullmatch(key):
        return "Hair from the photo" if found[1] == "photo" else "Hairstyle " + found[1]
    found = IRIS.fullmatch(key)
    return ("Automatic iris" if found[1] == "auto" else f"Iris {int(found[1])+1}") + f", pupil {found[3]}%"


def head_options(values):
    """Réglages complets et effectifs : ce qui n'est pas demandé est coupé."""
    result = {"texture": 2048, **dict.fromkeys(FIXES, False)}
    for key, value in values.items():
        if key == "texture" and value in (*TEXTURES, 1024, 2048, 4096, 8192, 16384):
            result[key] = "auto" if value == "auto" else int(value)
        elif key in FIXES and isinstance(value, bool):
            result[key] = value
        else:
            raise HTTPException(422, f"Invalid head setting : {key}")
    return result


def engines():
    found = [english.engine(m) for m in call("/api/moteurs_splats") if m["seul"]]
    for m in found:
        # a server path means nothing here; a list of one is not a choice
        m["parametres"] = [p for p in m["parametres"] if p["cle"] != "photo_source" and len(p.get("choix") or "ab") > 1]
        if m["cle"] in AT_REST:  # their settings only drive a video, which is not made here
            m["parametres"], m["presets"] = [p for p in m["parametres"] if p["cle"] == "photos"], []
            m["valeurs"] = {k: v for k, v in m["valeurs"].items() if any(p["cle"] == k for p in m["parametres"])}
        m["fixes"] = [p["cle"] for p in m["parametres"]
                      if p["cle"] in SPLAT_FIXES.get(m["cle"], ()) and p["type"] == "case"]
        m["valeurs"] = {**m["valeurs"], **dict.fromkeys(m["fixes"], False)}
    return found


class Generation(BaseModel):
    moteur: str
    focale: float = Field(gt=0, le=2000)
    valeurs: dict[str, bool | int | str | float] = Field(default_factory=dict)
    base: str | None = None  # génération corrigée : le résultat se range dessous, sans la remplacer
    media: list[str] = Field(default_factory=list, max_length=100)  # autres photos, ou séquences, du workspace
    frames: int = Field(default=16, ge=2, le=100)  # images prises dans chaque séquence
    parts: list[Literal["head", "body"]] = Field(default_factory=list)
    body: dict[str, str | float] | None = None  # moteur de corps et ses mesures
    before: bool = False  # fond retiré avant le calcul
    after: bool = False  # fond retiré du résultat


def effective(req):
    """Réglages complets enregistrés avec le résultat, pour savoir quels fix il contient."""
    if req.moteur in ("gnm", "p3d"):
        return head_options(req.valeurs)
    m = next((v for v in engines() if v["cle"] == req.moteur), None)
    return {**dict.fromkeys(m["fixes"], False), **req.valeurs} if m else req.valeurs


def single(base, item):
    """Clé du seul fix qui sépare un résultat de sa base, sinon rien."""
    before, after = ((x.get("generation") or {}).get("valeurs") or {} for x in (base, item))
    changed = [k for k in after if after[k] != before.get(k, False)]
    return changed[0] if len(changed) == 1 and known(changed[0]) and after[changed[0]] is True else None


def engine_name(key):
    return {"gnm": "GNM", "p3d": "Pixel3DMM", "avatar": "FlexAvatar", "facelift": "FaceLift", "orbite360": "Orbit 360", "sapiens": "Sapiens2", "sapiens1": "Sapiens2",
            "sharp_natif": "SHARP", "match": "MATCH", "lam": "LAM", "uika": "UIKA", "gagavatar": "GAGAvatar", "worldmirror": "WorldMirror 2", "worldmirror3": "WorldMirror 3"}.get(key, key)


def fix_name(request):
    """« Fix · Face contours, Cils » : ce que contient un résultat corrigé."""
    active = [k for k, v in request["valeurs"].items() if v is True]
    if request["moteur"] in ("gnm", "p3d"):
        names = [label(k) for k in active if known(k)]
    else:
        names = [label(k) for k in active if k in SPLATS or SEGMENT.fullmatch(k) or lab.KEY.fullmatch(k)] or [k for k in active if k in SPLAT_FIXES.get(request["moteur"], ())]
    if len(names) > 3:
        names = [f"{len(names)} fixes"]
    return "Fix · " + (", ".join(names) or f"texture {request['valeurs'].get('texture', '')}".strip())


def offered():
    """Fix proposés : topologie visée, propre au moteur ou non, durée en minutes pour prévenir avant de lancer."""
    fixes = [dict(cle=k, onglet=t, topologie="tete", propre=k in ENGINE, groupe=g, nom=n, minutes=6, moteurs=[m for m in ("gnm", "p3d") if fits(k, m)],
                  manque=None) for k, (t, g, n) in FIXES.items() if k not in PHOTOS]
    ready = {m["cle"] for m in engines() if m["pret"]}
    more = [dict(cle=k, onglet=t, topologie="tete", propre=False, groupe=g, nom=n, minutes=m, moteurs=["gnm", "p3d"], manque=None,
                 **(dict(photos=WITH_PHOTOS[k][4], aide=WITH_PHOTOS[k][5]) if k in WITH_PHOTOS else {}))
            for k, (t, g, n, m) in HEADS.items() if k != "peau_avatar" or "avatar" in ready]
    sharper = any(not m["manque"] for m in call("/api/agrandir") if m["cle"] != "dlss5")
    more += [dict(cle=k, onglet="fix", topologie="splats", propre=False, groupe=g, nom=n, minutes=m, moteurs=list(b), manque=None,
                  **(dict(photos=WITH_PHOTOS[k][4], aide=WITH_PHOTOS[k][5]) if k in WITH_PHOTOS else {}))
             for k, (g, n, b, need, m) in SPLATS.items() if (need in ready if need else sharper or k != "net")]
    more += [dict(cle=k, onglet="fix", topologie="splats", propre=False, groupe="Shape", nom=n, minutes=1, moteurs=[*PLACED], manque=None) for k, (n, _, _) in lab.RECIPES.items()]
    found = fixes[:1] + [dict(cle=k, onglet="fix", topologie="tete", propre=False, groupe="Empty areas", nom=n, minutes=2,
                             moteurs=["gnm", "p3d"], manque=None)
                        for k, (m, n) in FILLS.items() if m in ready] + fixes[1:] + more
    return [dict(f, texte=guide.FIXES.get(f["cle"]) or lab.RECIPES.get(f["cle"], ("", ""))[1]) for f in found]


def analyses():
    """Analyses de photo et de vidéo prêtes sur ce poste."""
    return [dict(cle=m["cle"], nom=guide.ANALYSES[m["cle"]][0], texte=guide.ANALYSES[m["cle"]][1])
            for m in call("/api/analyses") if m["cle"] in guide.ANALYSES and not m["manque"]]


def shelve(key, video):
    """Vidéo confiée une fois au serveur de calcul : (dossier, nom du fichier)."""
    name, stored = "video_"+key[:12], re.sub(r"[^\w.\- ()]", "_", video.name)
    if not any(v["nom"] == stored for v in call("/api/analyses/"+name)["videos"]):
        call(f"/api/depot_video/{name}/{quote(video.name)}", video.read_bytes())
    return name, stored


class Point(BaseModel):
    nom: str = Field(min_length=1, max_length=30)
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    reference: bool = False


class Inspection(BaseModel):
    """Essai de focale, analyses d'image, ou suivi de points dans une vidéo."""
    tool: Literal["focal", "analyse", "track", "likeness"]
    focal: str = Field(default="auto", pattern=r"^(auto|exif|\d{1,4}([.]\d{1,3})?mm)$")
    engines: list[str] = Field(default_factory=list, max_length=12)
    words: list[str] = Field(default_factory=list, max_length=12)
    threshold: float = Field(default=.5, ge=.1, le=.95)
    start: float = Field(default=0, ge=0, le=36000)
    duration: float = Field(default=3, ge=.2, le=120)
    rate: float = Field(default=6, ge=.2, le=60)
    camera: Literal["auto", "fixe", "mobile"] = "auto"
    pose: bool = False
    capture: float = Field(default=0, ge=0, le=1000)
    scale: float = Field(default=0, ge=0, le=100)
    points: list[Point] = Field(default_factory=list, max_length=12)
    photos: list[str] = Field(default_factory=list, max_length=8)
    control: str | None = None


def inspection(item, file, req):
    """Demande au serveur de calcul, la photo ou la vidéo déjà déposée."""
    video = item["kind"] == "video"
    if req.tool == "focal" and video or req.tool == "track" and not video:
        raise HTTPException(422, "Focal tests need a photo, tracking needs a video")
    if req.tool == "analyse" and (not req.engines or set(req.engines) - guide.ANALYSES.keys()):
        raise HTTPException(422, "Choose at least one analysis")
    if req.tool == "analyse" and "sam3" in req.engines and not req.words:
        raise HTTPException(422, "Write at least one word to look for")
    if req.tool == "track" and not any(not p.reference for p in req.points):
        raise HTTPException(422, "Place at least one point to follow")
    if len({p.nom for p in req.points}) != len(req.points):
        raise HTTPException(422, "Each point needs its own name")
    if video:
        name, stored = shelve(item["id"], file)
        source = dict(video=stored)
    else:
        name = "photo_"+item["id"][:12]
        source = dict(photo=deposit(name, [(file, item.get("focal", 50))])[0]["chemin"])
    asked = {"focal": lambda: dict(quoi="focale", focale=req.focal),
             "analyse": lambda: dict(quoi="analyse", moteurs=req.engines, mots=req.words, seuil=req.threshold, debut=req.start, duree=req.duration, ips=req.rate, camera="auto"),
             "track": lambda: dict(quoi="suivi", debut=req.start, duree=req.duration, camera=req.camera, pose=req.pose, ips=req.capture, mm_par_px=req.scale,
                                   points=[p.model_dump() for p in req.points])}[req.tool]()
    return dict(tete=name, route="inspecte", inspect=req.tool, demande={**source, **asked})


def likeness(items, key, req, file):
    """Test de ressemblance : les têtes en splats faites depuis cette photo, notées sur d'autres photos de la même personne."""
    known = {x["id"]: x for x in items}

    def heads(photo):
        made = {}
        for y in items:                                   # la génération brute seulement : ni fix, ni version, ni mix
            if y.get("source") == photo and y.get("kind") == "gs" and y.get("native") and y.get("generation") and not any(y.get(k) for k in ("parent", "modifier", "mix", "version")) and not y["generation"].get("base"):
                made.setdefault(y["native"], y)
        return list(made.values())
    if known[key]["kind"] != "photo":
        raise HTTPException(422, "The likeness test starts from a photo")
    hidden = list(dict.fromkeys(req.photos))
    if not hidden or any(known.get(k, {}).get("kind") != "photo" or k == key for k in hidden):
        raise HTTPException(422, "Choose at least one other photo of the same person")
    tested = heads(key)[:12]
    if not tested:
        raise HTTPException(422, "Generate at least one splat head from this photo first")
    for y in tested:
        used = {*(y["generation"].get("media") or []), *(y["generation"].get("parts") or [])}
        if seen := [known[k]["name"] for k in hidden if k in used]:
            raise HTTPException(422, f"{seen[0]} was used to build {english.name(y['name'])}: it cannot test it")
    other = []
    if req.control:
        if known.get(req.control, {}).get("kind") != "photo" or req.control in (key, *hidden):
            raise HTTPException(422, "The control must be a photo of another person")
        same = {y["engine"] for y in tested}
        other = sorted(heads(req.control), key=lambda y: y["engine"] not in same)[:2]
        if not other:
            raise HTTPException(422, "The control photo has no splat head yet")
    names = {}
    for y in (*tested, *other):
        title = english.name(y["name"]).removesuffix(" splats") + (" (other person)" if y in other else "")
        while title in names.values():
            title += " +"
        names[y["native"]] = title
    name = "photo_"+key[:12]
    photos = [known[k] for k in (key, *hidden, *([req.control] if req.control else []))]
    sent = [p["chemin"] for p in deposit(name, [(file(x), x.get("focal", 50)) for x in photos])]
    listed = lambda group: [dict(tete=y["native"], nom=names[y["native"]]) for y in group]
    return dict(tete=name, route="inspecte", inspect="likeness",
                demande=dict(quoi="ressemblance", photo=sent[0], temoins=sent[1:1+len(hidden)], controle=sent[-1] if req.control else None, tetes=listed(tested), autres=listed(other)))


def filled(fill, folder):
    """Fichiers d'un calcul rangé à côté de la tête."""
    result = []
    for title, file, kind in fill["fichiers"]:
        dest = folder / file
        call(f"/tetes/{quote(fill['tete'])}/{fill['dossier']}/{file}", output=dest)
        result.append((title, dest, kind, False))
    return result


def deposit(name, images):
    """Copies chez le serveur de calcul : [(fichier, focale)] -> [{chemin, focale}], noms uniques."""
    sent = []
    for n, (image, focal) in enumerate(images):
        if image.stat().st_size > 200_000_000:
            raise HTTPException(413, "Photo too large")
        photo = call(f"/api/depot/{name}/{'source' if not n else f'photo_{n:03d}'}{image.suffix.lower()}", image.read_bytes())
        sent.append(dict(chemin=photo["chemin"], focale=f"{focal}mm"))
    return sent


def video_frames(name, video, count):
    """Images réparties dans une vidéo filmée, extraites par le serveur de calcul."""
    call(f"/api/depot_video/{name}/{quote(video.name)}", video.read_bytes())
    stored = re.sub(r"[^\w.\- ()]", "_", video.name)
    length = call(f"/api/duree_video/{name}/{quote(stored)}")["duree"]
    return [call("/api/image_video/"+name, dict(fichier=stored, t=length*(n+.5)/count))["chemin"] for n in range(count)]


def body_options(req):
    """Corps raccordé à la tête, et ses mesures pour GNM Body."""
    body = dict(req.body or {})
    engine = body.pop("moteur", None)
    if engine not in BODIES or req.moteur != "gnm":
        raise HTTPException(422, "Unknown body engine")
    allowed = {"stature_cm": (50, 250), "masse_kg": (10, 300), "tour_poitrine_cm": (30, 200), "tour_taille_cm": (30, 200), "tour_hanches_cm": (30, 200)}
    if body.keys() - allowed or any(not isinstance(v, (int, float)) or not allowed[k][0] <= v <= allowed[k][1] for k, v in body.items()):
        raise HTTPException(422, "Invalid body measurement")
    if engine == "gnm_body":
        body.setdefault("stature_cm", 170)
    return dict(corps=True, corps_moteur=BODIES[engine][0], groom=False), body


def generate(name, images, req):
    extra = {}
    options = {"forme": req.moteur}
    if req.moteur in ("gnm", "p3d"):
        options.update(head_options(req.valeurs))
        options["relief"] = float(options["relief"])
        if req.body:
            more, measures = body_options(req)
            options.update(more)
            extra = dict(multiple=True, mesures=measures)
    else:
        m = next((v for v in engines() if v["cle"] == req.moteur and v["pret"]), None)
        if not m:
            raise HTTPException(422, "Engine unavailable")
        keys = {p["cle"] for p in m["parametres"] if p["type"] != "chemin"}
        if req.valeurs.keys() - keys:
            raise HTTPException(422, "Setting not allowed")
        values = dict(req.valeurs)
        if any(p["cle"] == "photos" and "toutes" in (p.get("choix") or ()) for p in m["parametres"]):
            values["photos"] = "toutes" if len(images) > 1 else "principale"
        options = dict(forme="aucune", splats_moteur=req.moteur,
                       splats_reglages={req.moteur: values})
    if len(images) > 1 and not CARDS.get(req.moteur, {}).get("many"):
        raise HTTPException(422, "This engine takes a single photo")
    role = "Tête + corps" if req.body else "Tête"
    photos = [dict(p, role=role, principale=not n) for n, p in enumerate(deposit(name, images))]
    result = call("/api/generer", dict(nom=name, options=options, photos=photos, **extra, **({"sans_fond": True} if req.before else {})))
    if not result.get("ok"):
        raise HTTPException(409, "Generation refused, check the compute server")
    return result


class Conversion(BaseModel):
    vers: Literal["mhr", "metahuman"]
    photos: bool = True
    sss: bool = True
    visage: bool = True
    grain: float = Field(default=.6, ge=0, le=1)
    relief: float = Field(default=.5, ge=0, le=1)


class Orbit(BaseModel):
    """Tour généré autour d'une photo : degrés avant et après la vue de départ."""
    before: float = Field(default=180, ge=0, le=360)
    after: float = Field(default=180, ge=0, le=360)
    size: Literal[512, 768, 1024, 1536] = 768
    seed: int = Field(default=4, ge=0, le=2**31)
    steps: int = Field(default=20, ge=4, le=50)
    focal: float = Field(default=50, gt=0, le=2000)
    style: Literal["orb360", "fige", "face_dos"] = "orb360"
    text: str = Field(default="", max_length=500)
    turbo: bool = False
    cutout: bool = True
    upscale: bool = False
    back: str | None = None
    refs: list[str] = Field(default=[], max_length=6)
    invent_back: bool = False


class Upscale(BaseModel):
    """Photo ou images d'une orbite agrandies par un modèle ; le détail ajouté est deviné."""
    method: str = Field(max_length=30)
    factor: Literal[1, 2, 4] = 2
    detail: float = Field(default=100, ge=0, le=100)
    text: str = Field(default="", max_length=500)
    goals: list[Literal["colour", "light", "detail"]] = []
    seed: int = Field(default=4, ge=0, le=2**31)


def enlargers():
    """Méthodes d'agrandissement et styles d'orbite, avec ce qui manque sur ce poste."""
    got = call("/api/methodes_agrandir")
    found = {m["cle"]: m for m in got.get("methodes", [])}
    return dict(
        upscale=[dict(cle=k, nom=n, texte=t, video=k in guide.UPSCALE_VIDEO, redraw=found[k]["redessine"], manque=found[k]["manque"]) for k, (n, t) in {**guide.UPSCALE, **guide.UPSCALE_VIDEO}.items() if k in found],
        orbits=[dict(cle=k, nom=n, texte=t, manque=got["orbites"][k], turbo=got["turbo"][k]) for k, (n, t) in guide.ORBITS.items() if k in got.get("orbites", {})])


class Mix(BaseModel):
    a: str
    b: str
    mode: Literal["replace", "adapt"] = "replace"
    zone: Literal["face", "hair", "head"] = "face"
    shape: int = Field(default=100, ge=0, le=100)
    colour: int = Field(default=100, ge=0, le=100)
    blend: int = Field(default=20, ge=1, le=40)


def mix_kind(a, b):
    """Genre de mélange possible entre deux générations de la même photo, sinon la raison."""
    if not all(x.get("native") and x.get("generation") and not x.get("modifier") and not x.get("mix") for x in (a, b)):
        return None, "Pick two raw generations made here"
    if a["native"] == b["native"]:
        return None, "Pick two different generations"
    if a.get("source") != b.get("source") or a["generation"].get("focale") != b["generation"].get("focale"):
        return None, "Both must come from the same photo with the same focal length"
    first, second = a["generation"]["moteur"], b["generation"]["moteur"]
    if first in SPLATS["net"][2] + ("sharp_natif",) and second in ("gnm",) and b["generation"].get("body"):
        return "corps", None
    if a["kind"] == b["kind"] == "gs" and first in _FULL and second in _FACE:
        return "splats", None
    if a.get("head") and b.get("head") and {first, second} <= {"gnm", "p3d"}:
        return "mesh", None
    return None, "A must be a full head (FaceLift, Orbit 360, FlexAvatar, MATCH) and B a face (Sapiens2, SHARP), or both GNM / Pixel3DMM heads"


class Layer(BaseModel):
    id: str
    zones: list[str] = Field(min_length=1, max_length=80)
    mode: Literal["replace", "adapt"] = "replace"
    shape: int = Field(default=100, ge=0, le=100)
    colour: int = Field(default=100, ge=0, le=100)
    blend: int = Field(default=8, ge=1, le=40)


class Stack(BaseModel):
    """Calques posés sur une base, le premier au-dessus : il gagne quand deux calques partagent une zone."""
    base: str
    layers: list[Layer] = Field(min_length=1, max_length=8)


_FRONT = ("hair", "forehead", "brow", "eye", "nose", "cheekbone", "cheek", "lips", "chin", "jaw", "ear")
ZONES = {f"{view}:{n}:{side}" for view, names in dict(hf=_FRONT, hb=("crown", "back of head", "nape", "ear"), bf=("neck",), bb=("neck",)).items() for n in names for side in "LR"}


def layer_zones(x):
    """Zones que ce résultat contient : une vue de face n'a pas l'arrière."""
    return ZONES if x["generation"]["moteur"] in _FULL else {z for z in ZONES if z[1] == "f"}


def layer_why(base, x):
    """Pourquoi ce résultat ne peut pas être un calque de cette base ; None s'il peut. Sans base : peut-il en être une ?"""
    if x["kind"] == "mesh":
        return "mesh: a stack of splats takes splats only"
    if x.get("mix"):
        return "already a mix"
    if x.get("modifier"):
        return "fixed version: use its raw generation"
    if not x.get("native") or not x.get("generation") or x.get("parent"):
        return "not a raw generation made here"
    if x["generation"]["moteur"] not in _FULL + _FACE:
        return "this engine is not placed in the camera of the photo"
    if base is None:
        return None
    if base["id"] == x["id"]:
        return "already the base"
    if base.get("source") != x.get("source"):
        return "other photo: not aligned yet"
    if base["generation"].get("focale") != x["generation"].get("focale"):
        return "other focal length"
    return None


def stack_side(base, layers, ident):
    """Demande au serveur de calcul ; il empile du bas vers le haut."""
    sent = [dict(tete=x["native"], zones=v.zones, mode=v.mode, shape=v.shape, colour=v.colour, blend=v.blend) for v, x in reversed(layers)]
    return dict(tete=base["native"], route="mix", dossier="mix/"+ident, fichiers=[["splats", "resultat.splat", "gs"]], demande=dict(genre="pile", id=ident, calques=sent))


def mix_side(kind, a, b, ident, req):
    file = [["maillage", "tete.glb", "mesh"], ["albedo.png", "albedo.png", "map"]] if kind == "mesh" else [["splats", "resultat.splat", "gs"]]
    return dict(tete=a["native"], route="mix", dossier="mix/"+ident, fichiers=file,
                demande=dict(avec=b["native"], genre=kind, id=ident, mode=req.mode, zone=req.zone, shape=req.shape, colour=req.colour, blend=req.blend))


def files(name, conversion):
    n = quote(name, safe="")
    if conversion:
        target = conversion.vers
        result = call("/api/topologie/"+n, dict(source="mesh", vers=target,
                      valeurs=conversion.model_dump(exclude={"vers"})))
        return [(f["nom"], f["url"]) for f in result["fichiers"]]
    scene = call("/api/tete/"+n)
    layers = [(c["nom"], c["url"]) for c in scene["couches"] if c.get("url")]
    for group in scene.get("liste_maps", []):
        if group["groupe"] == "textures":
            layers.extend((f["nom"], f["url"]) for f in group["fichiers"] if f["image"])
    return layers


def collect(name, conversion, folder, parts=None):
    if not re.fullmatch(r"[\w-]{1,60}", name):
        raise HTTPException(422, "Invalid head name")
    kinds = {".glb":"mesh", ".ply":"cloud", ".splat":"gs", ".png":"map", ".jpg":"map", ".jpeg":"map"}
    result = []
    for label, url in files(name, conversion):
        parts = urlsplit(url)
        if parts.scheme or parts.netloc:
            continue
        path = unquote(parts.path)
        external = re.fullmatch(rf"/nuages/{re.escape(name)}/[a-zA-Z0-9_-]+[.]splat", path)
        ext = Path(path).suffix.lower()
        if parts == ["body"] and "/corps/" not in path:  # la tête a servi au raccord, elle n'est pas demandée
            continue
        if ext not in kinds or not (external or path.startswith(f"/tetes/{name}/")) or ".." in path or "\\" in path:
            continue
        file = folder / (str(len(result))+ext)
        call(quote(path), output=file)
        result.append((label, file, kinds[ext], path.endswith("/studio/"+name+".glb")))
    if not any(k in ("mesh","gs","cloud") for _,_,k,_ in result):
        raise HTTPException(422, "No compatible 3D output")
    return sorted(result, key=lambda a: (not a[3], a[2]=="map"))
