"""One durable ticket for the single native generation slot."""
from contextlib import contextmanager
import json
from threading import Lock, Thread
import time

from fastapi import HTTPException

import native

_gate = Lock()


@contextmanager
def exclusive():
    if not _gate.acquire(blocking=False):
        raise HTTPException(409, "Synchronisation déjà en cours")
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


def start(root, space, key, image, name, request):
    with exclusive():
        if read(root):
            raise HTTPException(409, "Une génération attend sa synchronisation")
        ticket = dict(space=space, source=key, nom=name, request=request.model_dump())
        write(root, ticket)
        try:
            result = native.generate(name, image, request)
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
            native.call("/api/remplir/" + ticket["fill"]["tete"], dict(moteur=ticket["fill"]["moteur"]))
        except Exception as error:
            entry["error"] = str(getattr(error, "detail", error))
        entry["done"] = True
    Thread(target=work, daemon=True).start()


def start_fill(root, space, key, name, head, engine, request):
    """Remplit la peau d'une tête déjà faite. Suivi comme une génération."""
    with exclusive():
        if read(root):
            raise HTTPException(409, "Une génération attend sa synchronisation")
        if not native.call("/api/etat")["fini"]:
            raise HTTPException(409, "Un calcul est en cours")
        ticket = dict(space=space, source=key, nom=name, request=request, fill=dict(tete=head, moteur=engine))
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
            raise HTTPException(404, "Suivi terminé")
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
            assets = import_result(ticket)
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
