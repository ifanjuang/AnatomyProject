"""Optional verified cache for deterministic Direct GS initial PLY."""
import logging
from pathlib import Path
import numpy as np
import PIL
from pipeline import Cache, file_digest
from runtime_cache import restore, publish
log = logging.getLogger('sharp2')

def build(path, depth_path, rgb_path, native_path, config, cache_root, generate):
    path = Path(path)
    cache = key = None
    if cache_root:
        try:
            cache = Cache(cache_root)
            sources = ('direct_cache.py','direct_gs.py','adaptive.py','surface_footprint.py','native_detail.py','engine.py')
            version = [np.__version__, PIL.__version__, [file_digest(Path(__file__).with_name(s)) for s in sources]]
            parents = [file_digest(p) if p is not None else None for p in (depth_path,rgb_path,native_path)]
            key = cache.key('direct-ply',config,parents,version)
            if restore(cache,key,path.parent) and path.is_file():
                log.info('Direct GS cache hit: %s',path.name)
                return True
        except (OSError,ValueError,TypeError,KeyError) as exc:
            log.warning('Direct cache read failed: %s',exc); cache = None
    generate()
    if cache is not None:
        try: publish(cache,key,[path])
        except (OSError,ValueError,TypeError,KeyError) as exc: log.warning('Direct cache write failed: %s',exc)
    return False
