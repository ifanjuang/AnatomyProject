"""One durable ticket for the single native generation slot."""
from contextlib import contextmanager
import json
from threading import Lock, Thread
import time
from pathlib import Path

from fastapi import HTTPException

import native

_gate = Lock()


@contextmanager
def exclusive():
    if not _gate.acquire(blocking=False):
        raise HTTPException(409, "Synchronisation already running")
    try:
        yield
    finally:
        _gate.release()


def read(root):
    path = root / ".generation.json"
    return json.loads(path.read_text("utf8")) if path.exists() else None


def write(root, ticket):
    tmp = root / ".generation.tmp"
    tmp.write_text(json.dumps(ticket), "utf8")
    tmp.replace(root / ".generation.json")


def start(root, space, key, images, name, request):
    with exclusive():
        if read(root):
            raise HTTPException(409, "A generation is waiting to be synchronised")
        ticket = dict(space=space, source=key, nom=name, request=request.model_dump())
        write(root, ticket)
        try:
            result = native.generate(name, images, request)
        except HTTPException as error:
            # A network interruption can happen after the worker accepted the job.
            if error.status_code != 503:
                write(root, None)
            raise
        return {**result, "ticket": ticket}


_fills = {}  # remplissages en cours dans ce serveur ; après un redémarrage, la demande est refaite et reprend l'acquis


def _fill(name, ticket):
    entry = _fills[name] = dict(start=time.time(), done=False, error=None)

    def work():
        try:
            fill = ticket["fill"]
            if made := fill.get("depot"):  # résultat à découper, confié au serveur de calcul
                native.call(f"/api/{fill.get('depose', 'segment')}_depot/{fill['tete']}/{Path(made).suffix[1:]}", Path(made).read_bytes())
            entry["result"] = native.call(f"/api/{fill['route']}/{fill['tete']}", fill["demande"])
        except Exception as error:
            entry["error"] = str(getattr(error, "detail", error))[-400:]
        entry["done"] = True
    Thread(target=work, daemon=True).start()


def start_side(root, space, key, name, fill, request):
    """Ajoute à une tête déjà faite (peau remplie, cheveux, iris). Suivi comme une génération."""
    with exclusive():
        if read(root):
            raise HTTPException(409, "A generation is waiting to be synchronised")
        if not native.call("/api/etat")["fini"]:
            raise HTTPException(409, "A computation is running")
        ticket = dict(space=space, source=key, nom=name, request=request, fill=fill)
        write(root, ticket)
        _fill(name, ticket)


def waiting(root):
    path = root / ".queue.json"
    return json.loads(path.read_text("utf8")) if path.exists() else []


def enqueue(root, entries):
    """Remplace la file des fix, gardée sur disque : elle survit à la fermeture de la page."""
    tmp = root / ".queue.tmp"
    tmp.write_text(json.dumps(entries), "utf8")
    tmp.replace(root / ".queue.json")


def synchronize(root, name, import_result):
    with exclusive():
        ticket = read(root)
        if not ticket or ticket["nom"] != name:
            raise HTTPException(404, "Tracking finished")
        if ticket.get("fill"):
            if name not in _fills:
                _fill(name, ticket)
            entry = _fills[name]
            if not entry["done"]:
                return {"phase": "running", "seconds": round(time.time()-entry["start"])}
            del _fills[name]
            if entry["error"]:
                write(root, None)
                return {"phase": "failed", "code": entry["error"]}
            assets = import_result(dict(ticket, result=entry["result"]))
            write(root, None)
            return {"phase": "done", "assets": assets}
        status = native.call("/api/etat")
        if status["nom"] != name:
            if name not in native.call("/api/personnes"):
                return {"phase": "unknown"}
        elif not status["fini"]:
            return {"phase": "running", "seconds": status["secondes"]}
        elif status["code"] != 0 or status.get("arret"):
            write(root, None)
            return {"phase": "failed", "code": status["code"]}
        assets = import_result(ticket)
        write(root, None)
        return {"phase": "done", "assets": assets}
