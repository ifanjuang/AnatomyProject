"""Labo : fix écrits à la demande, leurs essais et l'avis de l'utilisateur, gardés à côté des workspaces. Aucun média, nom ni chemin de photo."""
import hashlib
import json
import re
import time
from pathlib import Path

KEY = re.compile(r"ia_[0-9a-f]{12}|recette_[a-z]{2,20}")
# Fix livrés avec l'outil, au même format que ceux d'une IA : (nom, ce qu'il corrige, zones)
RECIPES = {
    "recette_profondeur": ("Whole face depth", "Face stretched in depth, as Sapiens2 often does: nose, lips, chin and brows all too far forward. One scale for the whole head, so no crease. The front view does not change.", ["nose", "lips", "chin", "brow"]),
    "recette_equerre": ("Straighten face depth", "Whole face leaning or twisted in depth, one side too deep. Read on the axis of the face and the eye, nose and mouth lines. Natural asymmetry is kept, and the front view does not change.", ["nose", "lips", "cheek", "eye"]),
    "recette_relief": ("Nose and lips depth", "Nose too long or lips too far forward in profile. Compared with the head fitted on the photo; the front view does not change.", ["nose", "lips"]),
}
ZONES = ("hair", "forehead", "brow", "eye", "nose", "cheekbone", "cheek", "lips", "chin", "jaw", "ear", "neck")
where = lambda: Path(".")  # remplacé par server.py


def file(key):
    if not KEY.fullmatch(key):
        raise ValueError("Unknown lab fix")
    return where() / ".lab" / (key + ".json")


def read(key):
    f = file(key)
    if f.exists():
        return json.loads(f.read_text("utf8"))
    if key in RECIPES:
        name, why, zones = RECIPES[key]
        return dict(key=key, title=name, why=why, zones=zones, settings={}, code=None, trials=[], verdict=None)
    return None


def write(entry):
    f = file(entry["key"])
    f.parent.mkdir(exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(entry, indent=1, ensure_ascii=False), "utf8")
    tmp.replace(f)


def add(title, why, zones, code, settings):
    """Même code et mêmes réglages : même fix, même historique."""
    key = "ia_" + hashlib.sha256(json.dumps([code, settings], sort_keys=True).encode()).hexdigest()[:12]
    entry = read(key)
    if not entry:
        entry = dict(key=key, title=title, why=why, zones=zones, settings=settings, code=code, made=round(time.time()), trials=[], verdict=None)
        write(entry)
    return entry


def label(key):
    entry = read(key)
    return entry["title"] if key in RECIPES else "Experimental · " + (entry["title"] if entry else key)


def demand(key):
    """Ce que le serveur de calcul doit exécuter."""
    entry = read(key)
    if not entry:
        raise ValueError("Unknown lab fix")
    return dict(titre=entry["title"], zones=entry["zones"], reglages=entry["settings"], **({"recette": key[8:]} if key in RECIPES else {"code": entry["code"]}))


def record(key, trial):
    entry = read(key)
    if entry:
        entry["trials"] = [*entry["trials"], dict(trial, date=round(time.time()))][-100:]
        write(entry)


def summary(entry):
    keep = ("verdict", "gains", "losses", "remaining", "error", "engine", "person", "date", "space", "item", "board")
    return dict({k: entry[k] for k in ("key", "title", "why", "zones", "settings", "verdict")}, note=entry.get("note", ""), trials=[{k: t[k] for k in keep if k in t} for t in entry["trials"]])


def history(zone=None):
    """Tous les fix du labo, réussis ou ratés ; ceux de la zone demandée d'abord."""
    keys = {*RECIPES, *(f.stem for f in (where() / ".lab").glob("*.json") if KEY.fullmatch(f.stem))}
    found = [read(k) for k in keys]
    return [summary(e) for e in sorted(found, key=lambda e: (zone not in e["zones"], -max((t["date"] for t in e["trials"]), default=0)))]
