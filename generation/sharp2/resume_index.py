"""Discover completed depth jobs on disk, without trusting them until worker verification."""
from pathlib import Path
import json

def candidates(source):
    p=Path(source).resolve(); root=p.parent/(p.stem+'_Sharp2')
    try: jobs=sorted(root.iterdir(),key=lambda x:x.name,reverse=True)
    except OSError: return
    for job in jobs:
        try:
            cache=job/'cache'
            if not (cache/'complete.json').is_file(): continue
            m=json.loads((cache/'depth_manifest.json').read_text(encoding='utf-8'))
            yield job,m['signature']
        except (OSError,ValueError,KeyError,TypeError): continue

def find(source, settings):
    p=Path(source).resolve()
    try:
        paths=sorted(x for x in p.iterdir() if x.suffix.lower() in {'.png','.jpg','.jpeg','.tif','.tiff','.webp','.bmp','.heic'}) if p.is_dir() else [p]
        fingerprint=[[str(x),x.stat().st_size,x.stat().st_mtime_ns] for x in paths]
    except OSError: return None
    settings={**settings, "source":fingerprint}
    for job,sig in candidates(source):
        if isinstance(sig,dict) and all(sig.get(k)==v for k,v in settings.items()): return job
    return None
