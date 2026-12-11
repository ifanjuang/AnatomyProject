"""Content-addressed stage cache; no implicit execution or fake engine adapters."""
import hashlib,json,os,tempfile
from pathlib import Path

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,allow_nan=False,separators=(',',':')).encode()).hexdigest()

def file_digest(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''): h.update(block)
    return h.hexdigest()

class Cache:
    def __init__(self,root): self.root=Path(root); self.root.mkdir(parents=True,exist_ok=True)
    def key(self,stage,config,parents,version): return digest([stage,config,parents,version])
    def valid(self,key):
        p=self.root/key
        try:
            m=json.loads((p/'complete.json').read_text()); return isinstance(m,dict) and bool(m) and all(isinstance(n,str) and Path(n).name==n and n not in (".","..","complete.json") and isinstance(v,str) and (p/n).is_file() and file_digest(p/n)==v for n,v in m.items())
        except (OSError,ValueError): return False
    def commit(self,key,files):
        p=self.root/key; p.mkdir(exist_ok=True)
        m={}
        for name in files:
            if Path(name).name!=name or name=='complete.json': raise ValueError('Invalid artifact name')
            m[name]=file_digest(p/name)
        if not m: raise ValueError('Empty stage')
        fd,tmp=tempfile.mkstemp(dir=p); os.close(fd)
        try:
            Path(tmp).write_text(json.dumps(m)); os.replace(tmp,p/'complete.json')
        finally: Path(tmp).unlink(missing_ok=True)
