import json,tempfile,threading,unittest
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from roma_provider import RoMaOmegaProvider
class H(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def do_GET(self):
        b=json.dumps({'ok':True,'weights_id':'x'}).encode();self.send_response(200);self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
    def do_POST(self):
        n=int(self.headers.get('Content-Length','0'));q=json.loads(self.rfile.read(n));b=json.dumps({'ok':True,'accepted':True,'anchor':q['anchor']}).encode();self.send_response(200);self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
class T(unittest.TestCase):
    def test_client(self):
        s=ThreadingHTTPServer(('127.0.0.1',0),H);threading.Thread(target=s.serve_forever,daemon=True).start()
        try:
            p=RoMaOmegaProvider(f'http://127.0.0.1:{s.server_port}',2);self.assertTrue(p.health()['ok'])
            with tempfile.TemporaryDirectory() as td:
                a=Path(td)/'a';b=Path(td)/'b';a.write_bytes(b'a');b.write_bytes(b'b');self.assertTrue(p.validate(a,b,Path(td)/'o')['accepted'])
        finally:s.shutdown();s.server_close()
if __name__=='__main__':unittest.main()
