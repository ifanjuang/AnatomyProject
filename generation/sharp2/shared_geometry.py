"""Exact-input scene maps shared across stages; optional persistent cache."""
import hashlib, logging, tempfile
from pathlib import Path
import numpy as np
from pipeline import Cache, file_digest
from runtime_cache import restore, publish
from scene_maps import analyze
log=logging.getLogger('sharp2')

def get_maps(depth, focal, near=0., far=0., cache_root=None):
    d=np.ascontiguousarray(depth,dtype=np.float32)
    if not cache_root: return analyze(d,focal,near,far)
    try:
        cache=Cache(cache_root)
        key=cache.key('scene_maps',dict(shape=list(d.shape),focal=float(focal),near=float(near),far=float(far),numpy=np.__version__),[hashlib.sha256(memoryview(d).cast('B')).hexdigest()],file_digest(Path(__file__).with_name('scene_maps.py')))
        with tempfile.TemporaryDirectory() as t:
            folder=Path(t); p=folder/'maps.npz'
            if restore(cache,key,folder):
                with np.load(p,allow_pickle=False) as data: result={k:data[k] for k in data.files}
                log.info('Scene maps cache hit'); return result
            result=analyze(d,focal,near,far)
            try:
                np.savez_compressed(p,**result); publish(cache,key,[p])
            except (OSError,ValueError,TypeError) as exc: log.warning('Scene maps cache write failed: %s',exc)
            return result
    except (OSError,ValueError,TypeError,KeyError) as exc:
        log.warning('Scene maps cache unavailable: %s',exc)
        return analyze(d,focal,near,far)
