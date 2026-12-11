"""Client for an isolated persistent RoMa-Omega worker."""
from __future__ import annotations
import json,urllib.error,urllib.request
from pathlib import Path
class RoMaOmegaError(RuntimeError):pass
class RoMaOmegaProvider:
    def __init__(self,base_url='http://127.0.0.1:8791',timeout=900.):self.base_url=base_url.rstrip('/');self.timeout=float(timeout)
    def _json(self,method,path,payload=None):
        body=None if payload is None else json.dumps(payload).encode();req=urllib.request.Request(self.base_url+path,data=body,headers={'Content-Type':'application/json'} if body else {},method=method)
        try:
            with urllib.request.urlopen(req,timeout=self.timeout) as r:raw=r.read()
        except (OSError,urllib.error.HTTPError) as e:raise RoMaOmegaError(f'RoMa-Omega worker request failed: {e}') from e
        try:return json.loads(raw.decode()) if raw else {}
        except Exception as e:raise RoMaOmegaError('RoMa-Omega worker returned invalid JSON') from e
    def health(self):return self._json('GET','/health')
    def offload(self):return self._json('POST','/offload',{})
    def load(self):return self._json('POST','/load',{})
    def validate(self,anchor,candidate,output_dir,*,setting='fast',samples=5000,map_resolution=256):
        return self._json('POST','/validate',{'anchor':str(Path(anchor).resolve()),'candidate':str(Path(candidate).resolve()),'output_dir':str(Path(output_dir).resolve()),'setting':setting,'samples':int(samples),'map_resolution':int(map_resolution)})
