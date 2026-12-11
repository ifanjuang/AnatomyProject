"""Verified enhanced SHARP artifacts; cache only with a local checkpoint."""
import logging
from pathlib import Path
from pipeline import Cache, file_digest
from runtime_cache import restore, publish
log=logging.getLogger('sharp2')

def build(ply, report, root, config, parents, version, generate):
    cache=key=None
    if root:
        try:
            cache=Cache(root)
            key=cache.key('sharp-enhanced',config,[file_digest(p) for p in parents],version)
            if restore(cache,key,ply.parent):
                candidate=ply.parent/report.name
                if ply.is_file() and candidate.is_file():
                    import json
                    if json.loads(candidate.read_text()).get('status')=='passed':
                        candidate.replace(report)
                        log.info('SHARP cache hit: %s',ply.name)
                        return True
        except (OSError,ValueError,TypeError,KeyError) as exc:
            log.warning('SHARP cache read failed: %s',exc); cache=None
    generate()
    if cache is not None:
        try: publish(cache,key,[ply,report])
        except (OSError,ValueError,TypeError,KeyError) as exc: log.warning('SHARP cache write failed: %s',exc)
    return False
