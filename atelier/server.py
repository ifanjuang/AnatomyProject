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
    "crop": ("Modifier", "Recadrage centré", "photo", "atelier"),
    "scale": ("Modifier", "Agrandir ×2 · Lanczos", "photo", "pillow"),
    "edges": ("Analyser", "Contours", "analysis", "pillow"),
    "focus": ("Analyser", "Test de focale", "test", "atelier"),
    "cloud": ("Générer", "Nuage depuis une carte de profondeur", "cloud", "projection"),
}


def valid(name):
    if (not re.fullmatch(r"[\w -][\w .()-]{0,99}", name) or name.endswith((".", " "))
            or re.fullmatch(r"(?i)con|prn|aux|nul|com\d|lpt\d", name.split(".")[0])):
        raise HTTPException(422, "Nom invalide ou réservé")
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
        raise HTTPException(404, "Espace introuvable")
    items = json.loads((d / "workspace.json").read_text("utf8"))
    heads = {x["id"]: x for x in items if x.get("generation")}
    for x in heads.values():  # fix seul face à sa base : modificateur activable
        base = heads.get(x["generation"].get("base"))
        if base and x.get("parent") == base["id"] and "transform" not in x:
            x["modifier"] = native.single(base, x)
    return d, items


def commit(d, items):
    tmp = d / "workspace.tmp"
    tmp.write_text(json.dumps(items, ensure_ascii=False, indent=2), "utf8")
    tmp.replace(d / "workspace.json")
    return items


def asset(items, key):
    for x in items:
        if x["id"] == key:
            return x
    raise HTTPException(404, "Élément introuvable")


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
            raise HTTPException(409, "Nom déjà utilisé")
        for folder in ("Input", "Output", "Exports"):
            (d / folder).mkdir(parents=True)
        return commit(d, [])


@app.get("/api/{space}")
def load(space: str):
    return project(space)[1]


@app.get("/api/{space}/file/{key}")
def media(space: str, key: str):
    d, items = project(space)
    return FileResponse(path(d, asset(items, key)), headers={"X-Content-Type-Options": "nosniff", "Cache-Control":"no-store"})


@app.post("/api/{space}/import")
def add(space: str, file: UploadFile, rename: bool = False):
    base, ext = cleaned(file.filename or "")
    video = ext in (".mp4", ".webm", ".mov")
    if not video:
        if ext not in (".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"):
            raise HTTPException(415, "Format non pris en charge")
        try:
            with Image.open(file.file) as im:
                im.verify()
            file.file.seek(0)
        except (OSError, ValueError, Image.DecompressionBombError):
            raise HTTPException(422, "Image illisible")
    with lock:
        d, items = project(space)
        folder = d / "Input" / base
        n = 1
        while folder.exists():
            if not rename:
                raise HTTPException(409, "Dossier déjà présent")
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
        raise HTTPException(422, "Carte vide")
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
            raise HTTPException(422, "Source incompatible")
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
                raise HTTPException(422, "Agrandissement limité à 16 Mpx en entrée")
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
import native
import jobs
import subprocess

debug.install(app, lambda: ROOT)
editors = json.loads(os.getenv("ANATOMY_EDITORS", "{}"))
ue = os.getenv("ANATOMY_UE_VIEWER")


@app.get("/native", tags=["Atelier"])
def capabilities():
    """Capacités réellement annoncées par le serveur de calcul."""
    return dict(heads=native.call("/api/personnes"), engines=native.engines(),
                headOptions=dict(textures=native.TEXTURES, fixes=native.offered(), empty=native.EMPTY))


@app.get("/native/state", tags=["Atelier"])
def state():
    result = native.call("/api/etat")
    result["lignes"] = result["lignes"][-30:]
    return result


def _root(items, x):
    """Génération brute dont vient un objet, un fix ou une pièce."""
    while x.get("parent"):
        x = asset(items, x["parent"])
    return x


@app.post("/api/{space}/generate/{key}", tags=["Atelier"])
def generate(space: str, key: str, req: native.Generation):
    d, items = project(space)
    x = asset(items, key)
    if x["kind"] != "photo":
        raise HTTPException(422, "Photo requise")
    base = req.base
    if base:
        found = asset(items, base)
        if found.get("source") != key or (found.get("generation") or {}).get("moteur") != req.moteur:
            raise HTTPException(422, "Génération de base incompatible")
        base = _root(items, found)["id"]
    req = req.model_copy(update=dict(valeurs=native.effective(req), base=base))
    return jobs.start(ROOT, space, key, path(d, x), "atelier_"+uid()[:12], req)


class Fixes(BaseModel):
    cles: list[str] = Field(min_length=1, max_length=40)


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
            raise HTTPException(422, "Il faut une tête calculée ici")
        if not all(native.known(k) for k in req.cles):
            raise HTTPException(422, "Fix inconnu")
        if useless := [native.label(k) for k in req.cles if not native.fits(k, made["moteur"])]:
            raise HTTPException(422, "Sans effet sur cette tête : " + ", ".join(useless))
        asset(items, base["source"])
        queue = jobs.waiting(ROOT)
        known = [(e["base"], e["cle"]) for e in queue]
        queue += [dict(space=space, base=base["id"], cle=k) for k in dict.fromkeys(req.cles)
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
                _, items = project(entry["space"])
                base = asset(items, entry["base"])
                made = base["generation"]
                values = {**made["valeurs"], entry["cle"]: True}
                if fill := native.side(entry["cle"], base.get("native")):
                    jobs.start_side(ROOT, entry["space"], base["source"], "ajout_"+uid()[:12], fill,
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
        return _collect(space, name, None, ticket)
    return jobs.synchronize(ROOT, name, attach)


@app.post("/api/{space}/collect/{name}", tags=["Atelier"])
def collect(space: str, name: str, conversion: native.Conversion | None = None):
    """Copie une scène. Avec un corps JSON, lance d'abord la conversion native."""
    ticket = jobs.read(ROOT)
    if ticket and ticket["nom"] == name:
        raise HTTPException(409, "Cette scène est en cours de synchronisation")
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
        files = native.filled(fill, folder) if fill else native.collect(name, conversion, folder)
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
            raise HTTPException(422, "Carte requise")
        dest = d / "Output" / (uid()+".png")
        try:
            with Image.open(file.file) as im, Image.open(path(d, x)) as original:
                if im.format not in ("PNG","JPEG") or im.size != original.size or im.mode != original.mode:
                    raise HTTPException(422, "Conserver dimensions et canaux de la carte")
                im.save(dest, "PNG")
        except (OSError, ValueError, Image.DecompressionBombError):
            raise HTTPException(422, "Image illisible")
        x.setdefault("versions", []).append(x["file"])
        x["file"] = dest.relative_to(d).as_posix()
        return commit(d, items)


@app.post("/api/{space}/restore/{key}", tags=["Maps"])
def restore(space: str, key: str):
    with lock:
        d, items = project(space)
        x = asset(items, key)
        if x["kind"] != "map" or not x.get("versions"):
            raise HTTPException(409, "Aucune version précédente")
        x["file"] = x["versions"].pop()
        return commit(d, items)


@app.post("/api/{space}/open/{key}", tags=["Desktop"])
def launch(space: str, key: str, editor: str = ""):
    """Uniquement les applications autorisées au démarrage par l'utilisateur."""
    d, items = project(space)
    x = asset(items, key)
    program = editors.get(editor) if x["kind"]=="map" else ue if x["kind"]=="mesh" else None
    if not program or not Path(program).is_absolute() or not Path(program).is_file():
        raise HTTPException(422, "Application non configurée")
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


@app.post("/api/{space}/active/{key}", tags=["Fix"])
def activate(space: str, key: str, req: Active):
    """Fix actifs sur une base. Seul l'affichage change : aucun fichier n'est touché."""
    with lock:
        d, items = project(space)
        asset(items, key)
        mods = [x for x in items if x.get("parent") == key and x.get("modifier")]
        if set(req.ids) - {x["id"] for x in mods}:
            raise HTTPException(422, "Fix absent de cette base")
        if any(not 0 <= v <= 150 for v in req.forces.values()):
            raise HTTPException(422, "Force entre 0 et 150 %")
        families = [f for x in mods if x["id"] in req.ids and (f := native.family(x["modifier"]))]
        if len(families) != len(set(families)):
            raise HTTPException(422, "Un seul fix de splats, un seul remplissage, une seule coiffure et un seul iris à la fois")
        for x in mods:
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


def _hair(items, key):
    x = asset(items, key)
    if not native.HAIR.fullmatch(x.get("modifier") or ""):
        raise HTTPException(422, "Cheveux requis")
    return x


@app.post("/api/{space}/hair/{key}", tags=["Détails"])
def hair(space: str, key: str, req: Hair):
    """Garde les réglages. Les mèches calculées ne changent pas."""
    with lock:
        d, items = project(space)
        _hair(items, key)["hair"] = req.model_dump()
        return commit(d, items)


@app.get("/api/{space}/groom/{key}", tags=["Détails"])
def groom(space: str, key: str):
    """Mèches réglées, au format Groom d'Unreal (Alembic)."""
    d, items = project(space)
    x = _hair(items, key)
    head = asset(items, x["parent"])["native"]
    source = x["modifier"].removeprefix("cheveux_")
    native.call("/api/details/"+native.quote(head), dict(quoi="abc", source=source, reglages=x.get("hair", {})))
    dest = d / "Exports" / (uid()+".abc")
    dest.parent.mkdir(exist_ok=True)
    native.call(f"/tetes/{native.quote(head)}/details/{x['modifier']}/cheveux.abc", output=dest)
    return FileResponse(dest, filename="cheveux.abc")


@app.get("/native/coiffures", tags=["Détails"])
def styles():
    return native.call("/api/coiffures")["liste"]


@app.get("/native/{kind}/{number}.jpg", tags=["Détails"])
def thumbnail(kind: Literal["coiffures", "iris"], number: str):
    """Vignettes du serveur de calcul."""
    if not re.fullmatch(r"\d{1,8}", number):
        raise HTTPException(404, "Vignette inconnue")
    return Response(native.image(f"/{kind}/{number}.jpg"), media_type="image/jpeg",
                    headers={"Cache-Control": "max-age=86400"})


@app.post("/api/{space}/version/{key}", tags=["Fix"])
def version(space: str, key: str, file: UploadFile):
    """Range le maillage affiché, fix actifs compris, comme version finale. La base ne change pas."""
    with lock:
        d, items = project(space)
        base = asset(items, key)
        if base["kind"] != "mesh" or not base.get("generation"):
            raise HTTPException(422, "Il faut une tête calculée ici")
        head = file.file.read(12)
        file.file.seek(0)
        if head[:4] != b"glTF" or int.from_bytes(head[8:12], "little") != file.size:
            raise HTTPException(422, "Fichier 3D incomplet")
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
                              + ([dict(cle="deformation", nom="Déformation du visage", force=100)] if base.get("warp") else [])))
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
            raise HTTPException(422, "Seule une génération se retire")
        if back:
            x.pop("unloaded", None)
        else:
            x["unloaded"] = True
        return commit(d, items)


class Pose(BaseModel):
    values: list[float] = Field(min_length=9, max_length=9)
    warp: list[float] | None = Field(None, min_length=7, max_length=7)


def warped(values):
    """Trapèze (largeur, profondeur) puis angles : cisaillements et courbures. Mêmes bornes que l'interface."""
    if values and not all(math.isfinite(v) and abs(v) <= m for v, m in zip(values, (0.5, 0.5, 45, 45, 45, 90, 90))):
        raise HTTPException(422, "Déformation invalide")
    return values if values and any(values) else None


@app.post("/api/{space}/axis/{key}", tags=["Fix"])
def axis(space: str, key: str):
    """Axe du visage : menton-front, ligne des pupilles, centre entre les pupilles. Gardé avec l'élément."""
    with lock:
        d, items = project(space)
        x = asset(items, key)
        if x["kind"] not in ("mesh", "gs"):
            raise HTTPException(422, "Maillage ou splats requis")
        if x.get("axis"):
            return x["axis"]
        if x["kind"] == "mesh" and not (x.get("head") and x.get("native")):
            raise HTTPException(422, "Axe du visage connu seulement pour une tête générée ici ou des splats")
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
            raise HTTPException(422, "Transformation invalide")
        warp = warped(request.warp)
        if warp and (x["kind"] == "cloud" or not x.get("axis")):
            raise HTTPException(422, "Axe du visage manquant")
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
        raise HTTPException(422, "Transformation invalide")
    if min(pose[6:]) <= 0 or not all(math.isfinite(v) for v in pose):
        raise HTTPException(422, "Transformation invalide")
    with lock:
        d, items = project(space)
        x = asset(items, key)
        if x["kind"] != "gs":
            raise HTTPException(422, "Splat requis")
        if not file.size or file.size != path(d, x).stat().st_size:
            raise HTTPException(422, "Le splat reçu n’a pas la taille de l’original")
        folder = d / "Output" / uid()
        folder.mkdir()
        target = folder / "0.splat"
        try:
            with target.open("xb") as dest:
                shutil.copyfileobj(file.file, dest)
            keep = {k: x[k] for k in ("source", "generation", "engine", "native", "focal") if k in x}
            # un fix affiché à la place de sa base : le résultat se range sous la base
            items.append(keep | dict(id=uid(), name="Fix · Transformation", kind="gs", group=uid(), parent=x["parent"] if x.get("modifier") else key,
                                     file=target.relative_to(d).as_posix(), transform=pose,
                                     **({"warp_of": warp} if warp else {})))
            return commit(d, items)
        except Exception:
            shutil.rmtree(folder)
            raise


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
