import json, threading, unittest
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from vggt_bridge import main
class H(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def do_GET(self):
        b=b'{"ok":true}'; self.send_response(200); self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b)
class T(unittest.TestCase):
    def test_check(self):
        s=ThreadingHTTPServer(('127.0.0.1',0),H); threading.Thread(target=s.serve_forever,daemon=True).start()
        try: self.assertEqual(main(['--url',f'http://127.0.0.1:{s.server_port}','--check']),0)
        finally: s.shutdown(); s.server_close()
if __name__=='__main__': unittest.main()
