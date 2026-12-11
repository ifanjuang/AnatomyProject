import json, tempfile, threading, unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from vggt_provider import VGGTOmegaProvider

class H(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def do_GET(self):
        b=json.dumps({'ok':True}).encode(); self.send_response(200); self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_POST(self):
        n=int(self.headers.get('Content-Length','0')); d=json.loads(self.rfile.read(n)); b=json.dumps({'ok':True,'n':len(d['images']),'output_dir':d['output_dir']}).encode(); self.send_response(200); self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b)

class ProviderTests(unittest.TestCase):
    def test_client(self):
        s=ThreadingHTTPServer(('127.0.0.1',0),H); t=threading.Thread(target=s.serve_forever,daemon=True); t.start()
        try:
            p=VGGTOmegaProvider(f'http://127.0.0.1:{s.server_port}',timeout=2); self.assertTrue(p.health()['ok'])
            with tempfile.TemporaryDirectory() as td:
                x=Path(td)/'a.png'; x.write_bytes(b'x'); r=p.infer([x],Path(td)/'out'); self.assertEqual(r['n'],1)
        finally: s.shutdown(); s.server_close()
if __name__=='__main__': unittest.main()
