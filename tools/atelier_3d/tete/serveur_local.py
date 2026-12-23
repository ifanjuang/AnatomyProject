"""Serveur local (127.0.0.1 seulement) pour la visionneuse : envoie chaque fichier en entier, sans cache.
usage : serveur_local.py <dossier> [port=8765]"""
import sys, mimetypes
from pathlib import Path
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
sys.path.append(str(Path(__file__).parent)); import acces
RACINE = Path(sys.argv[1]).resolve(); PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 8765
class H(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'; timeout = 30
    def log_message(self, *a): pass

    def finish(self):                                # fermeture douce : sinon Windows coupe (RST) la fin des gros fichiers
        super().finish()
        try:
            import socket as _s
            self.connection.shutdown(_s.SHUT_WR); self.connection.settimeout(10)
            while self.connection.recv(65536): pass
        except OSError: pass
    def do_GET(s):
        if not acces.local(s.server.server_address[1], s.headers): s.send_error(403); return
        p = (RACINE / (s.path.split('?')[0].lstrip('/') or 'index.html')).resolve()
        if RACINE not in p.parents and p != RACINE or not p.is_file(): s.send_error(404); return
        d = p.read_bytes(); s.send_response(200)
        s.send_header('Content-Type', mimetypes.guess_type(p.name)[0] or 'application/octet-stream'); s.send_header('Content-Length', str(len(d)))
        s.send_header('Cache-Control', 'no-store'); s.end_headers()
        v = memoryview(d)
        while v: n = s.wfile.write(v[:1 << 20]); v = v[n:] if n else v[1 << 20:]
        s.wfile.flush()
    def log_message(s, *a): pass
print(f'http://127.0.0.1:{PORT}/', flush=True); ThreadingHTTPServer(('127.0.0.1', PORT), H).serve_forever()
