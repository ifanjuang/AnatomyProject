"""Client du serveur Atelier existant. Aucune URL arbitraire ou redirection."""
from http.client import HTTPConnection, HTTPException as ProtocolError
import json
from pathlib import Path
import re
import shutil
from urllib.parse import quote, urlsplit, unquote

from fastapi import HTTPException
from pydantic import BaseModel, Field
from typing import Literal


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
            raise HTTPException(502, json.loads(error).get("erreur", "Erreur Atelier"))
        if output:
            with output.open("xb") as f:
                shutil.copyfileobj(response, f)
            if response.length or not output.stat().st_size:
                raise HTTPException(502, "Asset incomplet")
        else:
            return json.loads(response.read())
    except (OSError, ValueError, ProtocolError) as err:
        raise HTTPException(503, "Atelier indisponible sur 127.0.0.1:8780") from err
    finally:
        client.close()


def image(route):
    client = HTTPConnection("127.0.0.1", 8780, timeout=30)
    try:
        client.request("GET", route)
        response = client.getresponse()
        if response.status != 200:
            raise HTTPException(404, "Vignette absente")
        return response.read()
    except (OSError, ProtocolError) as err:
        raise HTTPException(503, "Atelier indisponible sur 127.0.0.1:8780") from err
    finally:
        client.close()


# Corrections de tete/atelier.py pour GNM et Pixel3DMM : (onglet, groupe, nom).
# Toutes coupées à la génération : le moteur sort tel quel, chaque fix se rajoute ensuite.
FIXES = {
    "freeuv": ("fix", "Zones vides", "Inventées par FreeUV"),
    "relief": ("fix", "Forme", "Relief du visage (Face Anything)"),
    "visage_contour": ("fix", "Forme", "Contours du visage"),
    "menton": ("fix", "Forme", "Hauteur du menton"),
    "nez_forme": ("fix", "Forme", "Forme du nez"),
    "nez_dos": ("fix", "Forme", "Dos du nez (photos de profil)"),
    "paupieres": ("fix", "Forme", "Contour des yeux"),
    "levres_forme": ("fix", "Forme", "Forme des lèvres"),
    "meches": ("fix", "Peau", "Cheveux retirés de la peau"),
    "peau_commune": ("fix", "Peau", "Peau commune à toutes les photos (4 au moins)"),
    "peau_visage": ("fix", "Peau", "Lumière colorée et mèches retirées"),
    "peau_yeux": ("fix", "Peau", "Peau autour des yeux"),
    "nez_peau": ("fix", "Peau", "Ombre du pli du nez"),
    "pli_paupiere": ("fix", "Peau", "Pli de la paupière"),
    "levres": ("fix", "Peau", "Matière des lèvres"),
    "cornee": ("details", "Cils, sourcils, paupières", "Cornée, reflet de la photo retiré"),
    "humide": ("details", "Cils, sourcils, paupières", "Bord humide des paupières"),
    "cils": ("details", "Cils, sourcils, paupières", "Cils"),
    "sourcils": ("details", "Cils, sourcils, paupières", "Sourcils"),
    "peau": ("materiaux", "Finesse de la peau", "Peau détaillée (relief fin)"),
    "grain": ("materiaux", "Finesse de la peau", "Grain de peau renforcé"),
    "pores": ("materiaux", "Finesse de la peau", "Relief des pores"),
    "sr_photos": ("materiaux", "Finesse de la peau", "Super-résolution des photos (détail deviné)"),
}
# Zones vides de la peau prises sur une autre tête, créée d'abord si elle manque : (moteur, nom).
FILLS = {
    "remplir_avatar": ("avatar", "Prises sur FlexAvatar"),
    "remplir_facelift": ("facelift", "Prises sur FaceLift"),
}
# Fix de topologie (tete/fix_tete.py) : ils agissent sur le résultat, quel que soit le moteur qui l'a fait.
# Sur une tête en maillage, mêmes points et même UV que la base : (onglet, groupe, nom, minutes).
HEADS = {
    "sapiens_forme": ("fix", "Forme", "Relief du visage (Sapiens2)", 1),
    "crane": ("fix", "Forme", "Hauteur du crâne sous les cheveux", 1),
    "balance": ("fix", "Couleur", "Balance des blancs de la photo", 1),
    "levres_teinte": ("fix", "Couleur", "Couleur des lèvres de la photo", 1),
    "peau_photo": ("fix", "Couleur", "Couleur de la photo, lumière comprise", 1),
    "peau_avatar": ("fix", "Couleur", "Détail de peau pris sur FlexAvatar (deviné)", 5),
    "kandinsky": ("materiaux", "Finesse de la peau", "Finition Kandinsky (détail deviné)", 2),
}
# Sur des splats : le résultat prend la place de la base à l'écran. (groupe, nom, bases, moteur à créer s'il manque, minutes)
_FULL, _FACE = ("facelift", "orbite360", "avatar", "match"), ("sapiens", "sapiens1", "sharp_natif")
SPLATS = {
    "completer_facelift": ("Compléter la tête", "Côtés et arrière pris sur FaceLift", _FACE, "facelift", 4),
    "completer_avatar": ("Compléter la tête", "Côtés et arrière pris sur FlexAvatar", _FACE, "avatar", 5),
    "completer_orbite360": ("Compléter la tête", "Côtés et arrière pris sur Orbite 360 (générés)", _FACE, "orbite360", 8),
    "visage_sapiens": ("Visage plus fidèle", "Visage pris sur Sapiens2", _FULL, "sapiens1", 3),
    "visage_sharp": ("Visage plus fidèle", "Visage pris sur SHARP", _FULL, "sharp_natif", 3),
    "net": ("Netteté", "Splats plus nets (détail deviné)", (*_FULL, "sapiens", "sapiens1"), None, 4),
}
# Propres à un moteur : ils s'appuient sur ses données à lui, pas sur la topologie.
ENGINE = ("cornee",)
EMPTY = ("freeuv", *FILLS)  # trois façons de remplir les mêmes zones : une seule active à la fois
# Cheveux et iris choisis à la demande : la clé porte le choix, un seul actif par famille.
HAIR = re.compile(r"cheveux_(photo|\d{1,8})")
IRIS = re.compile(r"iris_(auto|[0-7])_(photo|iris)_([2-5]\d|60)")
# Fix sans effet dans certains cas : moteurs concernés, photos nécessaires. L'interface n'envoie qu'une photo.
ONLY = {"cornee": ("gnm",)}
PHOTOS = {"peau_commune": "4 photos au moins", "nez_dos": "une photo de profil en plus"}
TEXTURES = ("1024", "2048", "4096", "8192", "16384", "auto")
# Mêmes corrections, côté moteurs de splats : réglages à cocher coupés par défaut.
SPLAT_FIXES = {
    "avatar": ("detail", "agrandir"),
    "sapiens": ("affiner", "image", "contredit", "couleur", "miroir", "fentes", "definition"),
    "sapiens1": ("caler", "combler", "conformer_peau_seule", "limiter_etirement"),
}


def known(key):
    return key in FIXES or key in FILLS or key in HEADS or key in SPLATS or bool(HAIR.fullmatch(key) or IRIS.fullmatch(key))


def fits(key, engine):
    """Le fix agit-il sur une tête faite par ce moteur avec une seule photo ?"""
    if key in SPLATS:
        return engine in SPLATS[key][2]
    return known(key) and key not in PHOTOS and engine in ONLY.get(key, ("gnm",) if IRIS.fullmatch(key) else ("gnm", "p3d"))


def family(key):
    """Fix qui se remplacent au lieu de s'additionner."""
    return "vide" if key in EMPTY else "splats" if key in SPLATS else "couleur" if key in ("peau_photo", "peau_avatar") else key.split("_")[0] if HAIR.fullmatch(key) or IRIS.fullmatch(key) else None


def side(key, head):
    """Calcul rangé à côté de la tête, sans la refaire : route, demande, dossier et fichiers du résultat."""
    if key in FILLS:
        engine = FILLS[key][0]
        return dict(tete=head, route="remplir", demande=dict(moteur=engine), dossier="remplissage/"+engine,
                    fichiers=[["maillage", "tete.glb", "mesh"], ["albedo.png", "albedo.png", "map"]])
    if key in HEADS or key in SPLATS:
        files = [["maillage", "tete.glb", "mesh"], ["albedo.png", "albedo.png", "map"]] if key in HEADS else [["splats", "resultat.splat", "gs"]]
        return dict(tete=head, route="fix", demande=dict(cle=key), dossier="fix/"+key, fichiers=files)
    if found := HAIR.fullmatch(key):
        return dict(tete=head, route="details", demande=dict(quoi="cheveux", source=found[1]), dossier="details/"+key,
                    fichiers=[["cheveux", "meches.glb", "mesh"]])
    if found := IRIS.fullmatch(key):
        return dict(tete=head, route="details", dossier="details/"+key,
                    demande=dict(quoi="iris", iris=found[1], couleur=found[2], pupille=int(found[3])/100),
                    fichiers=[["maillage", "tete.glb", "mesh"], ["albedo.png", "albedo.png", "map"]])


def label(key):
    if key in FIXES:
        return FIXES[key][2]
    if key in HEADS:
        return HEADS[key][2]
    if key in SPLATS:
        return SPLATS[key][1]
    if key in FILLS:
        return "Zones vides p" + FILLS[key][1][1:]
    if found := HAIR.fullmatch(key):
        return "Cheveux de la photo" if found[1] == "photo" else "Coiffure " + found[1]
    found = IRIS.fullmatch(key)
    return ("Iris automatique" if found[1] == "auto" else f"Iris {int(found[1])+1}") + f", pupille {found[3]} %"


def head_options(values):
    """Réglages complets et effectifs : ce qui n'est pas demandé est coupé."""
    result = {"texture": 2048, **dict.fromkeys(FIXES, False)}
    for key, value in values.items():
        if key == "texture" and value in (*TEXTURES, 1024, 2048, 4096, 8192, 16384):
            result[key] = "auto" if value == "auto" else int(value)
        elif key in FIXES and isinstance(value, bool):
            result[key] = value
        else:
            raise HTTPException(422, f"Réglage de tête invalide : {key}")
    return result


def engines():
    found = [m for m in call("/api/moteurs_splats") if m["seul"]]
    for m in found:
        m["fixes"] = [p["cle"] for p in m["parametres"]
                      if p["cle"] in SPLAT_FIXES.get(m["cle"], ()) and p["type"] == "case"]
        m["valeurs"] = {**m["valeurs"], **dict.fromkeys(m["fixes"], False)}
    return found


class Generation(BaseModel):
    moteur: str
    focale: float = Field(gt=0, le=2000)
    valeurs: dict[str, bool | int | str | float] = Field(default_factory=dict)
    base: str | None = None  # génération corrigée : le résultat se range dessous, sans la remplacer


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


def fix_name(request):
    """« Fix · Contours du visage, Cils » : ce que contient un résultat corrigé."""
    active = [k for k, v in request["valeurs"].items() if v is True]
    if request["moteur"] in ("gnm", "p3d"):
        names = [label(k) for k in active if known(k)]
    else:
        names = [label(k) for k in active if k in SPLATS] or [k for k in active if k in SPLAT_FIXES.get(request["moteur"], ())]
    if len(names) > 3:
        names = [f"{len(names)} corrections"]
    return "Fix · " + (", ".join(names) or f"texture {request['valeurs'].get('texture', '')}".strip())


def offered():
    """Fix proposés : topologie visée, propre au moteur ou non, durée en minutes pour prévenir avant de lancer."""
    fixes = [dict(cle=k, onglet=t, topologie="tete", propre=k in ENGINE, groupe=g, nom=n, minutes=6, moteurs=[m for m in ("gnm", "p3d") if fits(k, m)],
                  manque=PHOTOS.get(k)) for k, (t, g, n) in FIXES.items()]
    ready = {m["cle"] for m in engines() if m["pret"]}
    more = [dict(cle=k, onglet=t, topologie="tete", propre=False, groupe=g, nom=n, minutes=m, moteurs=["gnm", "p3d"], manque=None)
            for k, (t, g, n, m) in HEADS.items() if k != "peau_avatar" or "avatar" in ready]
    sharper = any(not m["manque"] for m in call("/api/agrandir") if m["cle"] != "dlss5")
    more += [dict(cle=k, onglet="fix", topologie="splats", propre=False, groupe=g, nom=n, minutes=m, moteurs=list(b), manque=None)
             for k, (g, n, b, need, m) in SPLATS.items() if (need in ready if need else sharper)]
    return fixes[:1] + [dict(cle=k, onglet="fix", topologie="tete", propre=False, groupe="Zones vides", nom=n, minutes=2,
                             moteurs=["gnm", "p3d"], manque=None)
                        for k, (m, n) in FILLS.items() if m in ready] + fixes[1:] + more


def filled(fill, folder):
    """Fichiers d'un calcul rangé à côté de la tête."""
    result = []
    for title, file, kind in fill["fichiers"]:
        dest = folder / file
        call(f"/tetes/{quote(fill['tete'])}/{fill['dossier']}/{file}", output=dest)
        result.append((title, dest, kind, False))
    return result


def generate(name, image, req):
    options = {"forme": req.moteur}
    if req.moteur in ("gnm", "p3d"):
        options.update(head_options(req.valeurs))
        options["relief"] = float(options["relief"])
    else:
        m = next((v for v in engines() if v["cle"] == req.moteur and v["pret"]), None)
        if not m:
            raise HTTPException(422, "Moteur indisponible")
        keys = {p["cle"] for p in m["parametres"] if p["type"] != "chemin"}
        if req.valeurs.keys() - keys:
            raise HTTPException(422, "Réglage non autorisé")
        options = dict(forme="aucune", splats_moteur=req.moteur,
                       splats_reglages={req.moteur: req.valeurs})
    if image.stat().st_size > 200_000_000:
        raise HTTPException(413, "Photo trop volumineuse")
    photo = call(f"/api/depot/{name}/source{image.suffix.lower()}", image.read_bytes())
    result = call("/api/generer", dict(nom=name, options=options, photos=[
        dict(chemin=photo["chemin"], role="Tête", focale=f"{req.focale}mm", principale=True)]))
    if not result.get("ok"):
        raise HTTPException(409, "Génération refusée, vérifier le serveur Atelier")
    return result


class Conversion(BaseModel):
    vers: Literal["mhr", "metahuman"]
    photos: bool = True
    sss: bool = True
    visage: bool = True
    grain: float = Field(default=.6, ge=0, le=1)
    relief: float = Field(default=.5, ge=0, le=1)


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


def collect(name, conversion, folder):
    if not re.fullmatch(r"[\w-]{1,60}", name):
        raise HTTPException(422, "Identifiant Atelier invalide")
    kinds = {".glb":"mesh", ".ply":"cloud", ".splat":"gs", ".png":"map", ".jpg":"map", ".jpeg":"map"}
    result = []
    for label, url in files(name, conversion):
        parts = urlsplit(url)
        if parts.scheme or parts.netloc:
            continue
        path = unquote(parts.path)
        external = re.fullmatch(rf"/nuages/{re.escape(name)}/[a-zA-Z0-9_-]+[.]splat", path)
        ext = Path(path).suffix.lower()
        if ext not in kinds or not (external or path.startswith(f"/tetes/{name}/")) or ".." in path or "\\" in path:
            continue
        file = folder / (str(len(result))+ext)
        call(quote(path), output=file)
        result.append((label, file, kinds[ext], path.endswith("/studio/"+name+".glb")))
    if not any(k in ("mesh","gs","cloud") for _,_,k,_ in result):
        raise HTTPException(422, "Pas de sortie 3D compatible")
    return sorted(result, key=lambda a: (not a[3], a[2]=="map"))
