"""Diagnostic local sans corps HTTP, chemins de fichiers ou paramètres utilisateur."""
import logging
from logging.handlers import RotatingFileHandler
from collections import deque
from time import perf_counter
from uuid import uuid4

from fastapi.responses import JSONResponse


def install(app, root):
    entries = deque(maxlen=150)
    logger = logging.getLogger("atelier.requests")
    logger.setLevel(logging.INFO)
    logger.propagate = False

    @app.middleware("http")
    async def trace(request, next_handler):
        host = request.headers.get("host", "")
        origin = request.headers.get("origin")
        if host not in ("127.0.0.1:8000","localhost:8000") or (origin and origin != "http://"+host):
            return JSONResponse({"detail":"Accès local uniquement"}, 403)
        start = perf_counter()
        ref = uuid4().hex[:12]
        failure = ""
        try:
            response = await next_handler(request)
        except Exception as exc:
            failure = type(exc).__name__
            response = JSONResponse({"detail":"Erreur interne · "+ref}, 500)
        response.headers["X-Request-ID"] = ref
        route = getattr(request.scope.get("route"), "path", "")
        if route and route != "/diagnostics":
            line = f"{ref} {request.method} {route} {response.status_code} {int((perf_counter()-start)*1000)} ms {failure}"
            entries.append(line)
            if not logger.handlers:
                root().mkdir(exist_ok=True, parents=True)
                h = RotatingFileHandler(root()/"atelier.log", maxBytes=1_000_000, backupCount=3, encoding="utf8")
                h.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
                logger.addHandler(h)
            logger.info(line)
        return response

    @app.get("/diagnostics", tags=["Diagnostic"])
    def diagnostics():
        return list(entries)
