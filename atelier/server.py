"""Atelier local. Lancer un seul processus uvicorn."""
from pathlib import Path
import math
import json
import os
import re
import unicodedata
import shutil
from typing import Literal
from threading import RLock
from uuid import uuid4

from fastapi import FastAPI, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageFilter, ImageOps, PngImagePlugin
from pydantic import BaseModel, Field

ROOT = Path(os.getenv("ANATOMY_WORKSPACES", Path.home() / "AnatomyWorkspaces"))
app = FastAPI(title="Anatomy Atelier", version="0.1.0")
lock = RLock()
uid = lambda: uuid4().hex
TOOLS = {
    "crop": ("Modify", "Centred crop", "photo", "atelier"),
    "scale": ("Modify", "Upscale ×2 · Lanczos", "photo", "pillow"),
    "edges": ("Inspect", "Edges", "analysis", "pillow"),
    "focus": ("Inspect", "Focal length test", "test", "atelier"),
    "cloud": ("Generate", "Points from a depth map", "cloud", "projection"),
}


def valid(name):
    if (not re.fullmatch(r"[\w -][\w .()-]{0,99}", name) or name.endswith((".", " "))
            or re.fullmatch(r"(?i)con|prn|aux|nul|com\d|lpt\d", name.split(".")[0])):
        raise HTTPException(422, "Invalid or reserved name")
    return name


def cleaned(name):
    """Nom de dossier et de fichier sûr, tiré du nom d'origine : l'import ne refuse jamais une photo pour son nom."""
    name = Path(unicodedata.normalize("NFC", name).replace("\\", "/")).name
    stem, ext = Path(name).stem, Path(name).suffix.lower()
    stem = re.sub(r"[^\w .()-]+", "_", stem)[:80].strip(" ._") or "photo"
    try:
        return valid(stem), ext
    except HTTPException:  # nom réservé par Windows ou premier caractère refusé
        return valid("photo_" + stem), ext


def project(name):
    d = ROOT / valid(name)
    if not (d / "workspace.json").is_file():
        raise HTTPException(404, "Workspace not found")
    items = json.loads((d / "workspace.json").read_text("utf8"))
    heads = {x["id"]: x for x in items if x.get("generation")}
    for x in heads.values():  # fix seul face à sa base : modificateur activable
        base = heads.get(x["generation"].get("base"))
        if base and x.get("parent") == base["id"] and "transform" not in x:
            x["modifier"] = native.single(base, x)
    return d, english.items(items, native.label, native.known)


def commit(d, items):
    tmp = d / "workspace.tmp"
    tmp.write_text(json.dumps(items, ensure_ascii=False, indent=2), "utf8")
    tmp.replace(d / "workspace.json")
    return items


def asset(items, key):
    for x in items:
        if x["id"] == key:
            return x
    raise HTTPException(404, "Item not found")


def path(d, item):
    p = (d / item["file"]).resolve()
    if not p.is_relative_to(d.resolve()):
        raise HTTPException(400)
    return p


@app.get("/api")
def catalog():
    return dict(editors=list(editors),ue=bool(ue),spaces=sorted(p.parent.name for p in ROOT.glob("*/workspace.json")), tools=TOOLS)


@app.post("/api/{space}")
def create(space: str):
    with lock:
        d = ROOT / valid(space)
        if d.exists():
            raise HTTPException(409, "Name already used")
        for folder in ("Input", "Output", "Exports"):
            (d / folder).mkdir(parents=True)
        return commit(d, [])


@app.get("/api/{space}")
def load(space: str):
    return project(space)[1]


@app.get("/api/{space}/file/{key}")
def media(space: str, key: str, frame: int | None = None):
    d, items = project(space)
    if frame is not None:  # image d'une orbite, pour la vignette
        shots = sorted((d / (asset(items, key).get("frames") or "-")).glob("*.jpg"))
        if not 0 <= frame < len(shots):
            raise HTTPException(404, "Unknown thumbnail")
        return FileResponse(shots[frame], headers={"X-Content-Type-Options": "nosniff"})
    return FileResponse(path(d, asset(items, key)), headers={"X-Content-Type-Options": "nosniff", "Cache-Control":"no-store"})


@app.post("/api/{space}/import")
def add(space: str, file: UploadFile, rename: bool = False):
    base, ext = cleaned(file.filename or "")
    video = ext in (".mp4", ".webm", ".mov")
    if not video:
        if ext not in (".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"):
            raise HTTPException(415, "Unsupported format")
        try:
            with Image.open(file.file) as im:
                im.verify()
            file.file.seek(0)
        except (OSError, ValueError, Image.DecompressionBombError):
            raise HTTPException(422, "Unreadable image")
    with lock:
        d, items = project(space)
        folder = d / "Input" / base
        n = 1
        while folder.exists():
            if not rename:
                raise HTTPException(409, "Folder already exists")
            n += 1
            folder = d / "Input" / f"{base}_{n}"
        folder.mkdir()
        target = folder / (folder.name + ext)
        try:
            with target.open("xb") as dest:
                shutil.copyfileobj(file.file, dest)
            items.append(dict(id=uid(), name=target.name, file=target.relative_to(d).as_posix(),
                              kind="video" if video else "photo", focal=50))
            return commit(d, items)
        except Exception:
            shutil.rmtree(folder)
            raise


class Request(BaseModel):
    tool: str
    focal: float = Field(ge=1, le=2000)
    crop: int = Field(default=75, ge=10, le=99)


def project_depth(im, out, focal):
    # Convention locale : blanc = profondeur 1, noir = mesure manquante.
    gray = im.convert("L")
    gray.thumbnail((320, 320))
    w, h = gray.size
    f = focal * (w*w + h*h)**.5 / 43.27
    points = []
    for y in range(h):
        for x in range(w):
            z = gray.getpixel((x, y)) / 255
            if z:
                points.append(((x-(w-1)/2)*z/f, ((h-1)/2-y)*z/f, z))
    if not points:
        raise HTTPException(422, "Empty map")
    with out.open("w") as stream:
        print("ply", "format ascii 1.0", "comment relative depth", f"element vertex {len(points)}",
              "property float x", "property float y", "property float z", "end_header", sep=chr(10), file=stream)
        for point in points:
            print(*point, file=stream)


@app.post("/api/{space}/run/{key}")
def run(space: str, key: str, req: Request):
    with lock:
        d, items = project(space)
        src = asset(items, key)
        if src["kind"] != "photo" or req.tool not in TOOLS:
            raise HTTPException(422, "Incompatible source")
        _, title, kind, engine = TOOLS[req.tool]
        ident = uid()
        folder = d / ("Output" if kind == "cloud" else Path(*Path(src["file"]).parts[:2]) / "Analyse") / ident
        out = folder / (req.tool + (".ply" if kind == "cloud" else ".png"))
        item = dict(id=ident, parent=key, name=title, file=out.relative_to(d).as_posix(),
                    kind=kind, engine=engine, settings=req.model_dump(), focal=req.focal)
        with Image.open(path(d, src)) as raw:
            im = ImageOps.exif_transpose(raw).convert("RGBA")
        w, h = im.size
        if req.tool == "crop":
            x, y = round(w*(100-req.crop)/200), round(h*(100-req.crop)/200)
            im = im.crop((x, y, w-x, h-y))
            item["focal"] = round(req.focal * (w*w+h*h)**.5 / (im.width**2+im.height**2)**.5, 2)
        elif req.tool == "scale":
            if w*h > 16000000:
                raise HTTPException(422, "Upscaling is limited to 16 MP input")
            im = im.resize((2*w, 2*h), Image.Resampling.LANCZOS)
        elif req.tool == "edges":
            im = ImageOps.grayscale(im).filter(ImageFilter.FIND_EDGES)
        elif req.tool == "focus":
            item["name"] += f" · {req.focal:g} mm"
            item["fov"] = round(2*math.degrees(math.atan(43.27/(2*req.focal))), 2)
        folder.mkdir(parents=True)
        try:
            if kind == "cloud":
                project_depth(im, out, req.focal)
            else:
                meta = PngImagePlugin.PngInfo()
                meta.add_text("Anatomy", json.dumps(item))
                im.save(out, pnginfo=meta)
            return commit(d, items+[item])
        except Exception:
            shutil.rmtree(folder)
            raise


import debug
import english
import guide
import native
import jobs
import lab
import subprocess

debug.install(app, lambda: ROOT)
lab.where = lambda: ROOT
editors = json.loads(os.getenv("ANATOMY_EDITORS", "{}"))
ue = os.getenv("ANATOMY_UE_VIEWER")


@app.get("/native", tags=["Atelier"])
def capabilities():
    """Capacités réellement annoncées par le serveur de calcul."""
    engines = native.engines()
    cards, todo = native.catalogue(engines)
    return dict(heads=native.call("/api/personnes"), engines=engines, cards=cards, todo=todo, scene=native.SCENE, favourites=_favourites(), analyses=native.analyses(), **native.enlargers(), help={k: dict(use=u, rec=r) for k, (u, r) in guide.COMMON.items()},
                headOptions=dict(textures=native.TEXTURES, fixes=native.offered(), empty=native.EMPTY))


@app.get("/native/state", tags=["Atelier"])
def state():
    result = native.call("/api/etat")
    result["lignes"] = result["lignes"][-30:]
    return result


def _favourites():
    file = ROOT / ".favourites.json"
    return json.loads(file.read_text("utf8")) if file.exists() else []


class Favourite(BaseModel):
    key: str = Field(pattern=r"^[\w:-]{1,60}$")
    on: bool


@app.post("/native/favourites", tags=["Atelier"])
def favourite(req: Favourite):
    """Moteurs et mélanges favoris, communs à tous les workspaces."""
    with lock:
        kept = [k for k in _favourites() if k != req.key] + [req.key] * req.on
        tmp = ROOT / ".favourites.tmp"
        tmp.write_text(json.dumps(kept), "utf8")
        tmp.replace(ROOT / ".favourites.json")
        return kept


def _photos(d, items, x, media, frames, name, main=True):
    """Fichiers et focales des photos demandées ; une séquence donne `frames` images réparties."""
    found = [(path(d, x), x.get("focal", 50))] if main else []
    for key in dict.fromkeys(media):
        extra = asset(items, key)
        if key == x["id"]:
            continue
        if extra["kind"] == "photo":
            found.append((path(d, extra), extra.get("focal", 50)))
        elif extra["kind"] == "video" and extra.get("frames"):
            shots = sorted((d / extra["frames"]).glob("*.jpg"))
            step = len(shots) / min(frames, len(shots))
            found += [(shots[int(n*step)], extra.get("focal", 50)) for n in range(min(frames, len(shots)))]
        elif extra["kind"] == "video":
            found += [(Path(p), extra.get("focal", 50)) for p in native.video_frames(name, path(d, extra), frames)]
        else:
            raise HTTPException(422, "Only photos and videos can be added")
    if len(found) > 100:
        raise HTTPException(422, "100 photos at most")
    return found


@app.post("/api/{space}/orbit/{key}", tags=["Atelier"])
def orbit(space: str, key: str, req: native.Orbit):
    """Tour généré autour d'une photo, rangé dessous comme une vidéo avec ses images."""
    d, items = project(space)
    x = asset(items, key)
    if x["kind"] != "photo":
        raise HTTPException(422, "Photo required")
    if req.before + req.after < 3:
        raise HTTPException(422, "Choose an angle of at least 3 degrees")
    images = [(path(d, x), req.focal)]
    if req.style == "face_dos" and not req.back:
        raise HTTPException(422, "Choose a photo of the back")
    if req.style != "orb360" and (req.refs or req.invent_back) or req.style == "fige" and req.back:
        raise HTTPException(422, "This style does not take these photos")
    for ident in [req.back]*bool(req.back) + req.refs:
        other = asset(items, ident)
        if other["kind"] != "photo" or ident == key:
            raise HTTPException(422, "Choose other photos of the same person")
        images.append((path(d, other), other.get("focal", 50)))
    name = "orbite_"+uid()[:12]
    sent = native.deposit(name, images)
    photo, more = sent[0]["chemin"], dict(style=req.style, texte=req.text, turbo=req.turbo, sans_fond=req.cutout)
    if req.back:
        more["dos"] = sent[1]["chemin"]
    if req.refs:
        more["refs"] = [s["chemin"] for s in sent[1+bool(req.back):]]
    more["dos_auto"] = req.invent_back and not req.back
    if req.upscale and req.size > 768:
        more["agrandi"] = "seedvr2"
    fill = dict(tete=name, route="orbite", dossier="orbite", orbit=True,
                demande=dict(photo=photo, avant=req.before, apres=req.after, taille=req.size, seed=req.seed, etapes=req.steps, **more))
    jobs.start_side(ROOT, space, key, name, fill, dict(moteur="orbit", focale=req.focal, valeurs=req.model_dump(exclude={"focal"}), base=None))
    return dict(ok=True, nom=name)


@app.post("/api/{space}/upscale/{key}", tags=["Atelier"])
def upscale(space: str, key: str, req: native.Upscale):
    """Copie agrandie d'une photo ou d'une orbite, rangée dessous ; l'original reste."""
    d, items = project(space)
    x = asset(items, key)
    video = x["kind"] == "video"
    if x["kind"] != "photo" and not (video and x.get("frames")):
        raise HTTPException(422, "Photo or generated orbit required")
    method = next((m for m in native.enlargers()["upscale"] if m["cle"] == req.method), None)
    if not method or video != method["video"]:
        raise HTTPException(422, "This method does not handle this file")
    if method["manque"]:
        raise HTTPException(422, "Missing on this computer: "+", ".join(method["manque"]))
    if (req.goals or req.text.strip()) and not method["redraw"]:
        raise HTTPException(422, "This method does not follow instructions")
    images = sorted(path(d, dict(file=x["frames"])).glob("*.jpg")) if video else [path(d, x)]
    name = "agrandi_"+uid()[:12]
    sent = native.deposit(name, [(i, x.get("focal", 50)) for i in images])
    fill = dict(tete=name, route="agrandit", dossier="agrandi", upscale=True,
                demande=dict(images=[s["chemin"] for s in sent], methode=req.method, facteur=req.factor, detail=req.detail/100, graine=req.seed, texte=req.text, video=video,
                             buts=[dict(colour="couleur", light="lumiere", detail="detail")[g] for g in req.goals]))
    jobs.start_side(ROOT, space, key, name, fill, dict(moteur="upscale", focale=x.get("focal", 50), valeurs=dict(req.model_dump(), title=method["nom"]), base=None))
    return dict(ok=True, nom=name)


@app.post("/api/{space}/inspect/{key}", tags=["Inspect"])
def inspect(space: str, key: str, req: native.Inspection):
    """Outils d'inspection d'une photo ou d'une vidéo. L'original ne change pas."""
    d, items = project(space)
    x = asset(items, key)
    if x["kind"] not in ("photo", "video"):
        raise HTTPException(422, "Photo or video required")
    fill = native.likeness(items, key, req, lambda y: path(d, y)) if req.tool == "likeness" else native.inspection(x, path(d, x), req)
    name = "inspect_"+uid()[:12]
    jobs.start_side(ROOT, space, key, name, fill, dict(moteur="inspect", focale=x.get("focal", 50), valeurs={}, base=None))
    return dict(ok=True, nom=name)


@app.get("/api/{space}/frame/{key}", tags=["Inspect"])
def frame(space: str, key: str, t: float = 0):
    """Image d'une vidéo, droite, même si le navigateur ne sait pas lire le fichier."""
    d, items = project(space)
    x = asset(items, key)
    if x["kind"] != "video" or not 0 <= t < 36000:
        raise HTTPException(422, "Video required")
    name, stored = native.shelve(key, path(d, x))
    return Response(native.image(f"/api/image_video/{name}/{native.quote(stored)}?t={t:.3f}"), media_type="image/jpeg", headers={"Cache-Control": "max-age=3600"})


class Focal(BaseModel):
    focal: float = Field(ge=1, le=2000)


@app.post("/api/{space}/focal/{key}", tags=["Inspect"])
def focal(space: str, key: str, req: Focal):
    """Focale retenue pour une photo, reprise par les moteurs."""
    with lock:
        d, items = project(space)
        x = asset(items, key)
        if x["kind"] not in ("photo", "video"):
            raise HTTPException(422, "Photo or video required")
        x["focal"] = req.focal
        return commit(d, items)


def _collect_inspection(space, name, ticket):
    d, items = project(space)
    source, result, tool = asset(items, ticket["source"]), ticket["result"], ticket["fill"]["inspect"]
    folder = d / Path(*Path(source["file"]).parts[:2]) / "Analyse" / uid()
    folder.mkdir(parents=True)
    kinds = {".splat": "gs", ".mp4": "video", ".png": "analysis", ".csv": "test"}
    made = []
    try:
        for f in result["fichiers"]:
            ext = Path(f["fichier"]).suffix.lower()
            if ext not in kinds or not f["url"].startswith("/") or ".." in f["url"]:
                continue
            file = folder / (str(len(made))+ext)
            native.call(native.quote(f["url"]), output=file)
            title = {"focal": lambda: f"Focal test · {result['focale']:g} mm" + (" (estimated)" if result["estimee"] else ""),
                     "analyse": lambda: guide.ANALYSES[f["nom"]][0],
                     "likeness": lambda: "Likeness test · " + ("board" if ext == ".png" else "table"),
                     "track": lambda: {".mp4": "Tracking · video", ".png": "Tracking · curve", ".csv": "Tracking · table"}[ext]}[tool]()
            made.append(dict(id=uid(), job=name, parent=source["id"], kind=kinds[ext], name=title, file=file.relative_to(d).as_posix(),
                             engine="sharp_natif" if tool == "focal" else None, focal=result["focale"] if tool == "focal" else source.get("focal", 50),
                             **(dict(tried=result["focale"]) if tool == "focal" else {}),
                             **(dict(track={k: result[k] for k in ("images", "fps", "unit", "reference", "points", "camera_fixed")}) if tool == "track" else {})))
        if not made:
            raise HTTPException(422, "Nothing found: " + "; ".join(english.error(e) for e in result.get("erreurs", [])) if result.get("erreurs") else "Nothing found")
        with lock:
            commit(d, project(space)[1]+made)
        return made
    except Exception:
        shutil.rmtree(folder)
        raise


def _collect_upscale(space, name, ticket):
    d, items = project(space)
    source, asked = asset(items, ticket["source"]), ticket["request"]["valeurs"]
    ident = uid()
    folder = d / Path(*Path(source["file"]).parts[:2]) / "Upscale" / ident
    folder.mkdir(parents=True)
    try:
        route = f"/tetes/{name}/agrandi/"
        about = native.call(route+"agrandi.json")
        item = dict(id=ident, job=name, parent=source["id"], kind=source["kind"], engine="upscale", focal=source.get("focal", 50), request=ticket["request"],
                    name=f"{asked['title']} · {about['apres'][0]} × {about['apres'][1]}")
        if source["kind"] == "video":
            (folder / "frames").mkdir()
            native.call(route+"agrandi.mp4", output=folder / "video.mp4")
            for n in range(about["images"]):
                native.call(f"{route}images/{n:03d}.jpg", output=folder / "frames" / f"{n:03d}.jpg")
            item.update(file=(folder / "video.mp4").relative_to(d).as_posix(), frames=(folder / "frames").relative_to(d).as_posix(), count=about["images"])
        else:
            native.call(route+"images/000.jpg", output=folder / "photo.jpg")
            item["file"] = (folder / "photo.jpg").relative_to(d).as_posix()
        with lock:
            commit(d, project(space)[1]+[item])
        return [item]
    except Exception:
        shutil.rmtree(folder)
        raise


def _collect_orbit(space, name, ticket):
    d, items = project(space)
    source = asset(items, ticket["source"])
    folder = d / Path(*Path(source["file"]).parts[:2]) / "Orbit" / uid()
    (folder / "frames").mkdir(parents=True)
    try:
        route = f"/tetes/{name}/orbite/"
        about = native.call(route+"orbite.json")
        native.call(route+"orbite.mp4", output=folder / "orbit.mp4")
        for n in range(about["images"]):
            native.call(f"{route}images/{n:03d}.jpg", output=folder / "frames" / f"{n:03d}.jpg")
        asked = ticket["request"]["valeurs"]
        item = dict(id=uid(), job=name, parent=source["id"], kind="video", engine="orbit", focal=ticket["request"]["focale"],
                    name=f"Orbit −{asked['before']:g}° to +{asked['after']:g}°", file=(folder / "orbit.mp4").relative_to(d).as_posix(),
                    frames=(folder / "frames").relative_to(d).as_posix(), count=about["images"], request=ticket["request"])
        with lock:
            commit(d, project(space)[1]+[item])
        return [item]
    except Exception:
        shutil.rmtree(folder)
        raise


@app.get("/api/{space}/mix/{key}", tags=["Mix"])
def mixes(space: str, key: str):
    """Mélanges possibles avec cette génération, comme A ou comme B."""
    _, items = project(space)
    x = asset(items, key)
    pairs = [p for y in items if y["id"] != key and y["kind"] == x["kind"] or y["kind"] in ("gs", "mesh") for p in ((x, y), (y, x))]
    return [dict(kind=kind, a=a["id"], b=b["id"]) for a, b in pairs if (kind := native.mix_kind(a, b)[0])]


@app.post("/api/{space}/mix", tags=["Mix"])
def mix(space: str, req: native.Mix):
    """Mélange de deux générations de la même photo. Aucune des deux n'est modifiée."""
    _, items = project(space)
    a, b = asset(items, req.a), asset(items, req.b)
    kind, why = native.mix_kind(a, b)
    if not kind:
        raise HTTPException(422, why)
    if kind == "mesh" and not (req.shape or req.colour):
        raise HTTPException(422, "Shape and colour are both at zero: nothing to mix")
    name = "mix_"+uid()[:12]
    fill = native.mix_side(kind, a, b, uid()[:12], req)
    made = dict(a["generation"], base=None, mix=dict(req.model_dump(), kind=kind, names=[a["generation"]["moteur"], b["generation"]["moteur"]]))
    jobs.start_side(ROOT, space, a["source"], name, fill, made)
    return dict(ok=True, nom=name)


@app.get("/api/{space}/stack/{key}", tags=["Mix"])
def stackable(space: str, key: str):
    """Résultats 3D du workspace : zones de chacun, et pourquoi il ne peut pas aller sur cette base."""
    _, items = project(space)
    base = asset(items, key)
    if why := native.layer_why(None, base):
        raise HTTPException(422, "Base · "+why)
    found = [x for x in items if x["kind"] in ("gs", "mesh") and not x.get("unloaded") and not x.get("modifier") and (x.get("generation") or x["kind"] == "gs")]
    return [dict(id=x["id"], why=why, full=not why and x["generation"]["moteur"] in native._FULL) for x in found for why in [native.layer_why(base, x) if x["id"] != key else None]]


@app.post("/api/{space}/stack", tags=["Mix"])
def stack(space: str, req: native.Stack):
    """Calques de splats sur une base. Aucun des résultats d'origine n'est modifié."""
    _, items = project(space)
    base = asset(items, req.base)
    if why := native.layer_why(None, base):
        raise HTTPException(422, "Base · "+why)
    layers = []
    for v in req.layers:
        x = asset(items, v.id)
        if why := native.layer_why(base, x):
            raise HTTPException(422, f"{x['name']} · {why}")
        if missing := sorted(set(v.zones)-native.layer_zones(x)):
            raise HTTPException(422, f"{x['name']} · no {missing[0]} in this layer")
        layers.append((v, x))
    name = "mix_"+uid()[:12]
    names = list(dict.fromkeys([base["generation"]["moteur"], *(x["generation"]["moteur"] for _, x in reversed(layers))]))
    made = dict(base["generation"], base=None, mix=dict(a=base["id"], b=layers[0][1]["id"], kind="pile", names=names, layers=[v.model_dump() for v in req.layers]))
    jobs.start_side(ROOT, space, base["source"], name, native.stack_side(base, layers, uid()[:12]), made)
    return dict(ok=True, nom=name)


def _root(items, x):
    """Génération brute dont vient un objet, un fix ou une pièce."""
    while x.get("parent") and not x.get("mix"):  # un mélange se corrige comme une génération
        x = asset(items, x["parent"])
    return x


def _head(items, x):
    """Tête du serveur de calcul derrière un résultat ; un mélange est affiché comme sa base."""
    if x.get("native") or not x.get("mix"):
        return x.get("native")
    return next((y.get("native") for y in items if y["id"] == x["mix"].get("a")), None)


@app.post("/api/{space}/generate/{key}", tags=["Atelier"])
def generate(space: str, key: str, req: native.Generation):
    d, items = project(space)
    x = asset(items, key)
    if x["kind"] != "photo":
        raise HTTPException(422, "Photo required")
    base = req.base
    if base:
        found = asset(items, base)
        if found.get("source") != key or (found.get("generation") or {}).get("moteur") != req.moteur:
            raise HTTPException(422, "Incompatible base generation")
        base = _root(items, found)["id"]
    req = req.model_copy(update=dict(valeurs=native.effective(req), base=base))
    if req.after and req.moteur not in native.SCENE:
        raise HTTPException(422, "This engine already keeps the person only")
    if req.before and req.moteur in native.WHOLE:
        raise HTTPException(422, "This engine needs the background to place the cameras. Remove it after instead")
    name = "atelier_"+uid()[:12]
    images = _photos(d, items, dict(x, focal=req.focale), req.media, req.frames, name)
    return jobs.start(ROOT, space, key, images, name, req)


class Fixes(BaseModel):
    cles: list[str] = Field(min_length=1, max_length=40)
    media: list[str] = Field(default_factory=list, max_length=30)  # photos en plus, pour les fix qui en demandent
    frames: int = Field(default=16, ge=2, le=100)


@app.post("/api/{space}/fixes/{key}", tags=["Fix"])
def fixes(space: str, key: str, req: Fixes):
    """Un calcul par fix coché, chacun seul face à la base : ils restent isolés et activables."""
    with lock:
        _, items = project(space)
        base = asset(items, key)
        if base["kind"] != "gs" or base.get("modifier"):
            base = _root(items, base)
        made = base.get("generation") or {}
        if not made.get("moteur") or not base.get("source"):
            raise HTTPException(422, "A head generated here is required")
        if not all(native.known(k) for k in req.cles):
            raise HTTPException(422, "Unknown fix")
        if base.get("mix") and not all(native.SEGMENT.fullmatch(k) or lab.KEY.fullmatch(k) and base["mix"].get("kind") in ("pile", "splats") for k in req.cles):
            raise HTTPException(422, "On a mix, only parts can be hidden or kept")
        if useless := [native.label(k) for k in req.cles if not native.fits(k, made["moteur"])]:
            raise HTTPException(422, "No effect on this head: " + ", ".join(useless))
        asset(items, base["source"])
        needs = max((native.WITH_PHOTOS[k][4] for k in req.cles if k in native.WITH_PHOTOS), default=0)
        given = sum(req.frames if asset(items, k)["kind"] == "video" else 1 for k in set(req.media) - {base["source"]})
        if given < needs:
            raise HTTPException(422, f"Add at least {needs} other photo{'s' if needs > 1 else ''} in Input media")
        queue = jobs.waiting(ROOT)
        known = [(e["base"], e["cle"]) for e in queue]
        queue += [dict(space=space, base=base["id"], cle=k, **(dict(media=req.media, frames=req.frames) if k in native.WITH_PHOTOS else {})) for k in dict.fromkeys(req.cles)
                  if (base["id"], k) not in known]
        jobs.enqueue(ROOT, queue)
    return pending()


@app.delete("/native/queue", tags=["Fix"])
def empty(base: str = "", cle: str = ""):
    """Vide l'attente, ou n'en retire qu'un fix ; le calcul en cours continue."""
    with lock:
        jobs.enqueue(ROOT, [e for e in jobs.waiting(ROOT) if cle and (e["base"], e["cle"]) != (base, cle)])


@app.get("/native/job")
def pending():
    """Calcul suivi. S'il n'y en a pas, démarre le prochain fix en attente."""
    with lock:
        queue = jobs.waiting(ROOT)
        if queue and not jobs.read(ROOT):
            entry = queue[0]
            try:
                d, items = project(entry["space"])
                base = asset(items, entry["base"])
                made = {k: v for k, v in base["generation"].items() if k != "mix"}
                values = {**made["valeurs"], entry["cle"]: True}
                name = "ajout_"+uid()[:12]
                photos = native.deposit(name, _photos(d, items, asset(items, base["source"]), entry["media"], entry["frames"], name, main=False)) if entry.get("media") else ()
                if fill := native.side(entry["cle"], _head(items, base), photos, path(d, base), made["moteur"] in native.FRONT):
                    jobs.start_side(ROOT, entry["space"], base["source"], name, fill,
                                    dict(made, base=base["id"], valeurs=values))
                else:
                    generate(entry["space"], base["source"], native.Generation(
                        moteur=made["moteur"], focale=made["focale"], base=base["id"], valeurs=values))
            except HTTPException as error:
                if error.status_code in (409, 503):  # atelier occupé ou fermé : nouvel essai plus tard
                    return dict(waiting=len(queue), fixes=queue)
            queue = queue[1:]
            jobs.enqueue(ROOT, queue)
        ticket = jobs.read(ROOT)
        if ticket or queue:
            return dict(ticket or {}, waiting=len(queue), fixes=queue)


@app.delete("/native/job/{name}")
def detach(name: str):
    """Abandonne le suivi, jamais le calcul ni ses fichiers."""
    with jobs.exclusive():
        ticket = jobs.read(ROOT)
        if ticket and ticket["nom"] == name:
            jobs.write(ROOT, None)


@app.post("/native/job/{name}")
def synchronize(name: str):
    def attach(ticket):
        space = ticket["space"]
        _, items = project(space)
        asset(items, ticket["source"])
        existing = [x for x in items if x.get("job") == name]
        if existing:
            return existing
        if (ticket.get("fill") or {}).get("orbit"):
            return _collect_orbit(space, name, ticket)
        if (ticket.get("fill") or {}).get("upscale"):
            return _collect_upscale(space, name, ticket)
        if (ticket.get("fill") or {}).get("inspect"):
            return _collect_inspection(space, name, ticket)
        made = _collect(space, name, None, ticket)
        if key := (ticket.get("fill") or {}).get("lab"):
            report = ticket["result"].get("rapport", {})
            lab.record(key, dict({k: report.get(k) for k in ("verdict", "gains", "losses", "remaining")}, space=space, item=ticket["request"]["base"], engine=ticket["request"]["moteur"], board=ticket["fill"]["tete"], result=made[0]["id"]))
        if ticket["request"].get("after") and not ticket.get("fill"):  # fond retiré du résultat : un fix comme un autre, à couper si besoin
            jobs.enqueue(ROOT, jobs.waiting(ROOT) + [dict(space=space, base=made[0]["id"], cle=native.backdrop(ticket["request"]["moteur"]))])
        return made
    ticket = jobs.read(ROOT) or {}
    state = jobs.synchronize(ROOT, name, attach)
    if state["phase"] == "failed" and (key := (ticket.get("fill") or {}).get("lab")):  # un échec s'écrit aussi : il évite de le refaire
        lab.record(key, dict(verdict="not applicable" if str(state["code"]).startswith("Not applicable") else "failed", error=str(state["code"]), space=ticket["space"], item=ticket["request"]["base"], engine=ticket["request"]["moteur"]))
    return state


@app.post("/api/{space}/collect/{name}", tags=["Atelier"])
def collect(space: str, name: str, conversion: native.Conversion | None = None):
    """Copie une scène. Avec un corps JSON, lance d'abord la conversion native."""
    ticket = jobs.read(ROOT)
    if ticket and ticket["nom"] == name:
        raise HTTPException(409, "This scene is being synchronised")
    return _collect(space, name, conversion)


def _alone(items, item, key):
    """Un seul remplissage, une seule coiffure, un seul iris à la fois : deux s'additionneraient."""
    if family := native.family(key):
        for x in items:
            if x.get("parent") == item["parent"] and x["id"] != item["id"] and native.family(x.get("modifier") or "") == family:
                x["active"] = False


def _collect(space, name, conversion, ticket=None):
    d, _ = project(space)
    folder = d / "Output" / uid()
    folder.mkdir()
    try:
        fill = ticket and ticket.get("fill")
        files = native.filled(fill, folder) if fill else native.collect(name, conversion, folder, *([ticket["request"]["parts"]] if ticket and ticket["request"].get("parts") else []))
        group = uid()
        additions = []
        for label, file, kind, head in files:
            additions.append(dict(id=uid(), file=file.relative_to(d).as_posix(), kind=kind,
                                  name=label, native=name, group=group, head=head,
                                  engine=conversion.vers if conversion else "atelier", focal=50,
                                  conversion=conversion.model_dump() if conversion else None))
        if ticket:
            for x in additions:
                x.update(job=name, source=ticket["source"], generation=ticket["request"],
                         engine=ticket["request"]["moteur"], focal=ticket["request"]["focale"])
        for x in additions[1:]:
            x["parent"] = additions[0]["id"]
        if mixed := ticket and ticket["request"].get("mix"):
            kept = {x["id"]: x for x in project(space)[1]}
            names = [english.name(native.engine_name(m)) for m in mixed["names"]]
            additions[0].update(name="Mix · " + " + ".join(names), mix=mixed, native=None, head=False, **({"parent": mixed["a"]} if mixed["a"] in kept else {}))
            for x in additions:
                x["native"] = None
        base = ticket and ticket["request"].get("base")
        if base:
            additions[0].update(name=native.fix_name(ticket["request"]))
            found = next((x for x in project(space)[1] if x["id"] == base), None)
            if found:
                additions[0]["parent"] = base
                if native.single(found, additions[0]):  # modificateur, actif dès son arrivée
                    additions[0]["active"] = True
        with lock:
            known = project(space)[1]
            if additions[0].get("active"):
                _alone(known, additions[0], native.single(found, additions[0]))
            items = commit(d, known+additions)
            return additions if ticket else items
    except Exception:
        shutil.rmtree(folder)
        raise


@app.post("/api/{space}/replace/{key}", tags=["Maps"])
def replace(space: str, key: str, file: UploadFile):
    with lock:
        d, items = project(space)
        x = asset(items, key)
        if x["kind"] != "map":
            raise HTTPException(422, "Map required")
        dest = d / "Output" / (uid()+".png")
        try:
            with Image.open(file.file) as im, Image.open(path(d, x)) as original:
                if im.format not in ("PNG","JPEG") or im.size != original.size or im.mode != original.mode:
                    raise HTTPException(422, "Keep the size and channels of the map")
                im.save(dest, "PNG")
        except (OSError, ValueError, Image.DecompressionBombError):
            raise HTTPException(422, "Unreadable image")
        x.setdefault("versions", []).append(x["file"])
        x["file"] = dest.relative_to(d).as_posix()
        return commit(d, items)


@app.post("/api/{space}/restore/{key}", tags=["Maps"])
def restore(space: str, key: str):
    with lock:
        d, items = project(space)
        x = asset(items, key)
        if x["kind"] != "map" or not x.get("versions"):
            raise HTTPException(409, "No previous version")
        x["file"] = x["versions"].pop()
        return commit(d, items)


@app.post("/api/{space}/open/{key}", tags=["Desktop"])
def launch(space: str, key: str, editor: str = ""):
    """Uniquement les applications autorisées au démarrage par l'utilisateur."""
    d, items = project(space)
    x = asset(items, key)
    program = editors.get(editor) if x["kind"]=="map" else ue if x["kind"]=="mesh" else None
    if not program or not Path(program).is_absolute() or not Path(program).is_file():
        raise HTTPException(422, "Application not configured")
    source = path(d, x)
    if x["kind"]=="map":
        copy = d / "Exports" / (uid()+source.suffix)
        shutil.copyfile(source, copy)
        source = copy
    subprocess.Popen([program, str(source)], shell=False)
    return {"file":source.name}



class Active(BaseModel):
    ids: list[str] = Field(max_length=100)
    forces: dict[str, int] = Field(default_factory=dict)  # en %, 100 = le fix tel que calculé
    order: list[str] = Field(default_factory=list, max_length=100)  # de haut en bas : le premier passe par-dessus


@app.post("/api/{space}/active/{key}", tags=["Fix"])
def activate(space: str, key: str, req: Active):
    """Fix actifs sur une base. Seul l'affichage change : aucun fichier n'est touché."""
    with lock:
        d, items = project(space)
        asset(items, key)
        mods = [x for x in items if x.get("parent") == key and x.get("modifier")]
        if set(req.ids) - {x["id"] for x in mods}:
            raise HTTPException(422, "Fix missing from this base")
        if any(not 0 <= v <= 150 for v in req.forces.values()):
            raise HTTPException(422, "Strength must be between 0 and 150%")
        families = [f for x in mods if x["id"] in req.ids and (f := native.family(x["modifier"]))]
        if len(families) != len(set(families)):
            raise HTTPException(422, "Only one splat fix, one fill, one hairstyle and one iris at a time")
        if set(req.order) - {x["id"] for x in mods}:
            raise HTTPException(422, "Fix missing from this base")
        for x in mods:
            if x["id"] in req.order:
                x["order"] = req.order.index(x["id"])
            x["active"] = x["id"] in req.ids
            if x["id"] in req.forces:
                x["force"] = req.forces[x["id"]]
        return commit(d, items)


class Hair(BaseModel):
    """Réglages de coiffure.py ; la forme des courbes garde sa valeur par défaut."""
    couleur: str = Field(default="#7a4a2a", pattern="^#[0-9a-fA-F]{6}$")
    force: float = Field(default=0, ge=0, le=100)
    saturation: float = Field(default=100, ge=0, le=200)
    clarte: float = Field(default=0, ge=-100, le=100)
    epaisseur: float = Field(default=100, ge=10, le=400)
    frisottis: float = Field(default=0, ge=0, le=100)
    longueur: float = Field(default=100, ge=10, le=150)
    densite: float = Field(default=100, ge=5, le=100)


def _hair(items, key, fuzz=False):
    x = asset(items, key)
    if not native.HAIR.fullmatch(x.get("modifier") or "") and not (fuzz and x.get("modifier") == "poils"):
        raise HTTPException(422, "Hair required")
    return x


@app.post("/api/{space}/hair/{key}", tags=["Details"])
def hair(space: str, key: str, req: Hair):
    """Garde les réglages. Les mèches calculées ne changent pas."""
    with lock:
        d, items = project(space)
        _hair(items, key, True)["hair"] = req.model_dump()
        return commit(d, items)


@app.get("/api/{space}/groom/{key}", tags=["Details"])
def groom(space: str, key: str):
    """Mèches réglées, au format Groom d'Unreal (Alembic)."""
    d, items = project(space)
    x = _hair(items, key)
    head = asset(items, x["parent"])["native"]
    source = x["modifier"].removeprefix("cheveux_")
    native.call("/api/details/"+native.quote(head), dict(quoi="abc", source=source, reglages={k: v for k, v in x.get("hair", {}).items() if k != "densite"}))
    dest = d / "Exports" / (uid()+".abc")
    dest.parent.mkdir(exist_ok=True)
    native.call(f"/tetes/{native.quote(head)}/details/{x['modifier']}/cheveux.abc", output=dest)
    return FileResponse(dest, filename="hair.abc")


@app.post("/api/{space}/fuzz/{key}", tags=["Details"])
def fuzz(space: str, key: str):
    """Repousse les poils d'après la carte de longueur éditée (blanc : 10 mm) ; la carte d'origine rend le calcul automatique."""
    d, items = project(space)
    x = asset(items, key)
    chart = next((m for m in items if m.get("parent") == key and m["name"] == "Hair length"), None)
    if x.get("modifier") != "poils" or not chart:
        raise HTTPException(422, "Fine hair required")
    if jobs.read(ROOT):
        raise HTTPException(409, "A computation is running")
    head = native.quote(asset(items, x["parent"])["native"])
    native.call("/api/carte_poils/"+head, path(d, chart).read_bytes() if chart.get("versions") else b"")
    native.call("/api/details/"+head, dict(quoi="poils"))
    folder = d / "Output" / uid()
    folder.mkdir()
    made = native.filled(native.side("poils", asset(items, x["parent"])["native"]), folder)
    with lock:
        d, items = project(space)
        for title, file, _, _ in made:
            for m in items:
                if (m["id"] == key and title == "Fine hair") or (m.get("parent") == key and m["name"] == title and title != "Hair length"):
                    m["file"] = file.relative_to(d).as_posix()
                    m["stamp"] = m.get("stamp", 0) + 1
        return commit(d, items)


class Morphs(BaseModel):
    weights: dict[str, float] = Field(max_length=40)


@app.post("/api/{space}/morph/{key}", tags=["Details"])
def morph(space: str, key: str, req: Morphs):
    """Dosage des expressions, gardé avec l'élément. Aucun fichier ne change."""
    with lock:
        d, items = project(space)
        x = asset(items, key)
        if x.get("modifier") != "expressions" or any(not 0 <= v <= 1 for v in req.weights.values()):
            raise HTTPException(422, "Invalid expression")
        x["morphs"] = {k: v for k, v in req.weights.items() if v}
        return commit(d, items)


@app.get("/native/coiffures", tags=["Details"])
def styles():
    return native.call("/api/coiffures")["liste"]


@app.get("/native/{kind}/{number}.jpg", tags=["Details"])
def thumbnail(kind: Literal["coiffures", "iris"], number: str):
    """Vignettes du serveur de calcul."""
    if not re.fullmatch(r"\d{1,8}", number):
        raise HTTPException(404, "Unknown thumbnail")
    return Response(native.image(f"/{kind}/{number}.jpg"), media_type="image/jpeg",
                    headers={"Cache-Control": "max-age=86400"})


@app.post("/api/{space}/version/{key}", tags=["Fix"])
def version(space: str, key: str, file: UploadFile):
    """Range le maillage affiché, fix actifs compris, comme version finale. La base ne change pas."""
    with lock:
        d, items = project(space)
        base = asset(items, key)
        if base["kind"] != "mesh" or not base.get("generation"):
            raise HTTPException(422, "A head generated here is required")
        head = file.file.read(12)
        file.file.seek(0)
        if head[:4] != b"glTF" or int.from_bytes(head[8:12], "little") != file.size:
            raise HTTPException(422, "Incomplete 3D file")
        mods = [x for x in items if x.get("parent") == key and x.get("modifier") and x.get("active")]
        folder = d / "Output" / uid()
        folder.mkdir()
        try:
            with (folder / "0.glb").open("xb") as dest:
                shutil.copyfileobj(file.file, dest)
            n = 1 + max([x["version"] for x in items if x.get("parent") == key and x.get("version")], default=0)
            items.append(dict(id=uid(), name=f"Version {n}", kind="mesh", parent=key, group=uid(), native=base.get("native"),
                              source=base.get("source"), engine=base.get("engine"), focal=base.get("focal", 50),
                              file=(folder / "0.glb").relative_to(d).as_posix(), version=n,
                              recipe=[dict(cle=x["modifier"], nom=x["name"].removeprefix("Fix · "), force=x.get("force", 100)) for x in mods]
                              + ([dict(cle="deformation", nom="Face deformation", force=100)] if base.get("warp") else [])))
            return commit(d, items)
        except Exception:
            shutil.rmtree(folder)
            raise


@app.post("/api/{space}/unload/{key}", tags=["Workspace"])
def unload(space: str, key: str, back: bool = False):
    """Retire une génération du workspace, ou la remet. Les fichiers restent sur le disque."""
    with lock:
        d, items = project(space)
        x = asset(items, key)
        if not x["file"].startswith("Output/"):
            raise HTTPException(422, "Only a generation can be unloaded")
        if back:
            x.pop("unloaded", None)
        else:
            x["unloaded"] = True
        return commit(d, items)


class Pose(BaseModel):
    values: list[float] = Field(min_length=9, max_length=9)
    warp: list[float] | None = Field(None, min_length=7, max_length=8)


def warped(values):
    """Trapèze (largeur, profondeur) puis angles : cisaillements, courbures, torsion (absente des anciens réglages). Mêmes bornes que l'interface."""
    values = values and [*values, 0][:8]
    if values and not all(math.isfinite(v) and abs(v) <= m for v, m in zip(values, (0.5, 0.5, 45, 45, 45, 90, 90, 90))):
        raise HTTPException(422, "Invalid deformation")
    return values if values and any(values) else None


@app.post("/api/{space}/axis/{key}", tags=["Fix"])
def axis(space: str, key: str):
    """Axe du visage : menton-front, ligne des pupilles, centre entre les pupilles. Gardé avec l'élément."""
    with lock:
        d, items = project(space)
        x = asset(items, key)
        if x["kind"] not in ("mesh", "gs"):
            raise HTTPException(422, "Mesh or splats required")
        if x.get("axis"):
            return x["axis"]
        if x["kind"] == "mesh" and not (x.get("head") and x.get("native")):
            raise HTTPException(422, "The face axis is only known for a head generated here or for splats")
        data = path(d, x).read_bytes() if x["kind"] == "gs" else {}
        route = "/api/axe" if x["kind"] == "gs" else "/api/axe/" + x["native"]
    found = native.call(route, data)
    with lock:
        d, items = project(space)
        asset(items, key)["axis"] = found
        commit(d, items)
    return found


@app.post("/api/{space}/pose/{key}", tags=["Fix"])
def pose(space: str, key: str, request: Pose):
    """Transformation locale XYZ, angles en degrés et facteurs positifs."""
    with lock:
        d, items = project(space)
        x = asset(items, key)
        values = request.values
        if x["kind"] not in ("mesh", "cloud", "gs") or min(values[6:]) <= 0 or not all(math.isfinite(v) for v in values):
            raise HTTPException(422, "Invalid transform")
        warp = warped(request.warp)
        if warp and (x["kind"] == "cloud" or not x.get("axis")):
            raise HTTPException(422, "Face axis missing")
        x["pose"] = values
        x.pop("warp", None)
        if warp:
            x["warp"] = warp
        return commit(d, items)


@app.post("/api/{space}/transform/{key}", tags=["Fix"])
def transform(space: str, key: str, file: UploadFile, values: str = Form(max_length=1000)):
    """Range un splat transformé par l'interface sous l'original, qui n'est jamais modifié."""
    try:
        sent = json.loads(values)
        pose = Pose(values=sent[:9]).values
        warp = warped(Pose(values=pose, warp=sent[9:] or None).warp)
    except (ValueError, TypeError):
        raise HTTPException(422, "Invalid transform")
    if min(pose[6:]) <= 0 or not all(math.isfinite(v) for v in pose):
        raise HTTPException(422, "Invalid transform")
    with lock:
        d, items = project(space)
        x = asset(items, key)
        if x["kind"] != "gs":
            raise HTTPException(422, "Splats required")
        if not file.size or file.size != path(d, x).stat().st_size:
            raise HTTPException(422, "The splats received do not match the size of the original")
        folder = d / "Output" / uid()
        folder.mkdir()
        target = folder / "0.splat"
        try:
            with target.open("xb") as dest:
                shutil.copyfileobj(file.file, dest)
            keep = {k: x[k] for k in ("source", "generation", "engine", "native", "focal") if k in x}
            # un fix affiché à la place de sa base : le résultat se range sous la base
            items.append(keep | dict(id=uid(), name="Fix · Transform", kind="gs", group=uid(), parent=x["parent"] if x.get("modifier") else key,
                                     file=target.relative_to(d).as_posix(), transform=pose,
                                     **({"warp_of": warp} if warp else {})))
            return commit(d, items)
        except Exception:
            shutil.rmtree(folder)
            raise


def _examine(space, key, fix=None):
    """Mesures d'un résultat en splats, avec ou sans fix, sans rien ajouter au workspace."""
    d, items = project(space)
    x = asset(items, key)
    root = _root(items, x)
    made = root.get("generation") or {}
    if x["kind"] != "gs" or made.get("moteur") not in native.PLACED or root.get("mix") and root["mix"].get("kind") not in ("pile", "splats"):
        raise HTTPException(422, "The lab reads splats placed on a photo: "+", ".join(dict.fromkeys(map(native.engine_name, native.PLACED)))+", or a mix of them")
    if not (head := _head(items, root)):
        raise HTTPException(422, "The base of this mix is no longer in the workspace")
    if jobs.read(ROOT) or not native.call("/api/etat")["fini"]:
        raise HTTPException(409, "A computation is running")
    name = "labo_"+uid()[:12]
    native.call(f"/api/labo_depot/{name}/splat", path(d, x).read_bytes())
    report = native.call("/api/labo/"+name, dict(tete=head, fix=fix, nom=native.engine_name(made["moteur"])))["rapport"]
    return name, x, report


@app.post("/lab/{space}/{key}/diagnose", tags=["Lab"])
def diagnose(space: str, key: str):
    """Mesures par zone, défauts repérés et fix déjà essayés sur ces zones. Aucune image dans la réponse."""
    name, x, report = _examine(space, key)
    _, items = project(space)
    base = _root(items, x)
    zones = {p["zone"] for p in report["problems"]}
    return dict(board=name, name=x["name"], engine=native.engine_name(base["generation"]["moteur"]), base=base["id"], problems=report["problems"], measures=report["before"], measured_against="head fitted on the photo: an estimate, not a measurement of the person",
                known_fixes=[dict(key=f["cle"], name=f["nom"]) for f in native.offered() if not base.get("mix") and native.fits(f["cle"], base["generation"]["moteur"])] if not base.get("mix") else [dict(key=k, name=lab.label(k)) for k in lab.RECIPES],
                already_tried=[e for e in lab.history() if e["trials"] and (not zones or zones & set(e["zones"]))][:10])


class Trial(BaseModel):
    title: str = Field(min_length=3, max_length=60, pattern=r"^[\w ,.+-]+$")
    why: str = Field(min_length=10, max_length=1000)
    zones: list[Literal[lab.ZONES]] = Field(min_length=1, max_length=12)
    code: str = Field(min_length=20, max_length=20000)
    settings: dict[str, float] = Field(default_factory=dict, max_length=20)


@app.post("/lab/{space}/{key}/try", tags=["Lab"])
def attempt(space: str, key: str, req: Trial):
    """Un fix écrit pour ce résultat. Il tourne à part, sur une copie, et arrive sous la base comme les autres."""
    entry = lab.add(req.title, req.why, sorted(set(req.zones)), req.code, req.settings)
    if done := next((t for t in entry["trials"] if t.get("space") == space and t.get("item") == key), None):
        return dict(key=entry["key"], already=lab.summary(dict(entry, trials=[done])))
    return dict(key=entry["key"], queue=fixes(space, key, Fixes(cles=[entry["key"]])))


class Check(BaseModel):
    results: list[tuple[str, str]] = Field(min_length=1, max_length=6)  # (workspace, résultat)


@app.post("/lab/fix/{key}/check", tags=["Lab"])
def check(key: str, req: Check):
    """Le même fix sur d'autres résultats, mesuré puis jeté. Dit s'il s'agit bien d'autres personnes."""
    if not lab.KEY.fullmatch(key) or not lab.read(key):
        raise HTTPException(404, "Unknown lab fix")
    first = next((t["board"] for t in lab.read(key)["trials"] if t.get("board")), None)
    seen, names = [], []
    for space, item in req.results:
        try:
            name, x, report = _examine(space, item, lab.demand(key))
        except HTTPException as error:
            if error.status_code in (409, 503):
                raise
            seen.append(dict(space=space, item=item, verdict="not applicable" if str(error.detail).startswith("Not applicable") else "failed", error=str(error.detail)))
            continue
        names.append(name)
        seen.append(dict({k: report.get(k) for k in ("verdict", "gains", "losses", "remaining")}, space=space, item=item, board=name))
    alike = native.call("/api/labo_visages", dict(noms=[*([first] if first else []), *names]))["pareil"] if names else {}
    for t in seen:
        others = [first, *(o["board"] for o in seen[:seen.index(t)] if o.get("board"))] if t.get("board") else []
        near = [alike.get("|".join(sorted((t["board"], o)))) for o in others if o] if t.get("board") else []
        t["person"] = "not checked" if not t.get("board") else "unknown" if not first or None in near else "same person" if max(near) > .4 else "unsure" if max(near) > .25 else "other person"
        lab.record(key, t)
    good = [t for t in seen if t["person"] == "other person"]
    return dict(checked=seen, other_people=len(good), better_on=sum(t["verdict"] == "better" for t in good), worse_on=sum(t["verdict"] in ("worse", "mixed", "failed") for t in seen),
                advice="General enough to propose" if len(good) >= 2 and all(t["verdict"] in ("better", "no clear change", "not applicable") for t in seen) and any(t["verdict"] == "better" for t in good) else "Keep it for this head only: not proven on at least two other people")


@app.get("/lab/history", tags=["Lab"])
def tried(zone: str = ""):
    return lab.history(zone or None)


@app.get("/lab/fix/{key}", tags=["Lab"])
def written(key: str):
    """Le fix complet, code compris."""
    entry = lab.KEY.fullmatch(key) and lab.read(key)
    if not entry:
        raise HTTPException(404, "Unknown lab fix")
    return entry


class Verdict(BaseModel):
    verdict: Literal["keep", "drop"]
    note: str = Field(default="", max_length=500)


@app.post("/lab/fix/{key}/verdict", tags=["Lab"])
def judge(key: str, req: Verdict):
    """L'avis de l'utilisateur, qui passe avant les chiffres."""
    entry = written(key)
    entry.update(verdict=req.verdict, note=req.note)
    lab.write(entry)
    return lab.summary(entry)


@app.get("/lab/board/{name}", tags=["Lab"])
def board(name: str):
    """Planche face, 3/4, profil, arrière. Montre un visage : ne sort pas du poste sans accord."""
    if not re.fullmatch(r"labo_[0-9a-f]{12}", name):
        raise HTTPException(404, "Unknown board")
    return Response(native.image(f"/tetes/{name}/labo/planche.jpg"), media_type="image/jpeg")


@app.get("/assistant/{space}/{key}", tags=["Assistant"])
def context(space: str, key: str):
    """Décrit les opérations compatibles, sans média, chemin local ni commande."""
    _, items = project(space)
    x = asset(items, key)
    actions = []
    if x["kind"] in ("mesh","cloud","gs"):
        actions.append("pose")
    if x.get("head"):
        actions.append("topologie")
    if x["kind"]=="map":
        actions.append("replace")
        if x.get("versions"):
            actions.append("restore")
    if x["kind"]=="photo":
        actions.extend(TOOLS)
    return dict(kind=x["kind"], engine=x.get("engine"), actions=actions,
                pose=x.get("pose"), topology= native.Conversion.model_json_schema() if x.get("head") else None)


app.mount("/", StaticFiles(directory=Path(__file__).parent / "dist", html=True, check_dir=False))
