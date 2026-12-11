"""Content-addressed semantic geometry stage; optional cache, never changes precision."""
import json, logging
from pathlib import Path
from pipeline import Cache, file_digest
from runtime_cache import restore, publish

log = logging.getLogger('sharp2')

def refine_frame(job, frame, mode, cache_root=None):
    import numpy as np
    from semantic_geometry import refine
    job=Path(job); folder=job/'semantic'; folder.mkdir(exist_ok=True)
    name=frame['name']; source=job/'cache'/(name+'.npz')
    output=folder/(name+'.refined.npz'); report_path=folder/(name+'.geometry.json')
    inputs={}
    for kind in ('normals','sam'):
        path=folder/(name+'.'+kind+'.npz')
        if mode in (kind,'both') and path.is_file(): inputs[kind]=path
    cache=None; key=None
    if cache_root:
        try:
            cache=Cache(cache_root)
            code=[file_digest(Path(__file__).with_name(n)) for n in ('geometry_cache.py','semantic_geometry.py','scene_maps.py','shared_geometry.py')]
            key=cache.key('geometry',{'focal':frame['focal_px'],'mode':mode,'numpy':np.__version__},[file_digest(source),[(k,file_digest(v)) for k,v in inputs.items()]],code)
            if restore(cache,key,folder) and output.is_file() and report_path.is_file():
                report=json.loads(report_path.read_text()); log.info('Geometry cache hit %s',name); return report
        except (OSError,ValueError,TypeError,KeyError) as exc:
            log.warning('Geometry cache unavailable: %s',exc); cache=None
    with np.load(source) as data: depth=data['depth']
    kw={}
    try:
        for kind,path in inputs.items():
            with np.load(path) as data:
                if kind=='normals':
                    for k in ('normals','uncertainty'):
                        if k in data.files: kw[k]=data[k]
                elif kind=='sam' and 'boundaries' in data.files:
                    kw['boundaries']=data['boundaries']
        from shared_geometry import get_maps
        refined,report=refine(depth,frame['focal_px'],maps=get_maps(depth,frame['focal_px'],cache_root=cache_root),**kw)
    except (OSError,ValueError,TypeError,KeyError) as exc:
        log.warning('Optional geometry refinement failed: %s',exc)
        refined=depth; report={'status':'fallback','reason':str(exc)}; cache=None
    tmp=folder/(name+'.refined.tmp.npz'); np.savez_compressed(tmp,depth=refined); tmp.replace(output)
    tmp=report_path.with_suffix('.tmp'); tmp.write_text(json.dumps(report)); tmp.replace(report_path)
    if cache is not None:
        try: publish(cache,key,[output,report_path])
        except (OSError,ValueError,TypeError) as exc: log.warning('Geometry cache publication failed: %s',exc)
    return report
