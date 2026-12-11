"""Content-addressed cache for exact VGGT-Omega inference sets."""
from __future__ import annotations
from pathlib import Path
from artifact_cache import publish_entry, restore_entry, stage_key
from pipeline import Cache, file_digest
from telemetry import stage_metrics


def _source_version() -> str:
    return file_digest(Path(__file__))


def infer_cached(provider, images, output_dir, *, cache_root, image_resolution=512, mode='balanced', runtime_graph=None):
    images=[Path(x).resolve() for x in images]
    if not images or any(not p.is_file() for p in images): raise ValueError('VGGT inputs must exist')
    health=provider.health()
    ck=health.get('checkpoint_sha256')
    if not isinstance(ck,str) or len(ck)<16: raise ValueError('VGGT worker must expose checkpoint_sha256')
    cache=Cache(cache_root)
    parents=[(p.name,file_digest(p)) for p in images]
    config={'images':[p.name for p in images],'image_resolution':int(image_resolution),'mode':str(mode),'backend':health.get('backend','vggt-omega')}
    version=f"{ck}:{health.get('backend_revision','unknown')}:{_source_version()}"
    key=stage_key(cache,'vggt-omega',config=config,parents=parents,version=version)
    restored=restore_entry(cache,key,Path(output_dir))
    if restored is not None:
        files={Path(x['local_path']).name:Path(x['local_path']) for x in restored['artifacts']}
        result={'ok':True,'cache_hit':True,'cache_key':key,'checkpoint_sha256':ck,
                'geometry_npz':str(files['vggt_geometry.npz']),'cameras_json':str(files['vggt_cameras.json']),
                'metrics':(restored.get('metadata') or {}).get('metrics',{})}
        if runtime_graph is not None: runtime_graph.add(stage='vggt-omega',key=key,parents=[x[1] for x in parents],status='cache_hit',metrics=result['metrics'],outputs=[result['geometry_npz'],result['cameras_json']])
        return result
    with stage_metrics() as tm:
        result=provider.infer(images,Path(output_dir),image_resolution=image_resolution,mode=mode)
    geo=Path(result['geometry_npz']); cams=Path(result['cameras_json'])
    metrics=dict(result.get('metrics') or {}); metrics['stage_telemetry']=tm
    publish_entry(cache,key,artifacts=[{'local_path':str(geo),'kind':'geometry'},{'local_path':str(cams),'kind':'cameras'}],metadata={'metrics':metrics,'checkpoint_sha256':ck,'config':config})
    result=dict(result,cache_hit=False,cache_key=key,metrics=metrics)
    if runtime_graph is not None: runtime_graph.add(stage='vggt-omega',key=key,parents=[x[1] for x in parents],status='completed',metrics=metrics,outputs=[str(geo),str(cams)])
    return result
