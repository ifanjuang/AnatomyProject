"""Content-addressed cache for exact RoMa-Omega pair validation."""
from __future__ import annotations
from pathlib import Path
from artifact_cache import publish_entry,restore_entry,stage_key
from pipeline import Cache,file_digest
from telemetry import stage_metrics


def _source_version(): return file_digest(Path(__file__))


def validate_cached(provider,anchor,candidate,output_dir,*,cache_root,setting='fast',samples=5000,map_resolution=256,runtime_graph=None):
    anchor=Path(anchor).resolve();candidate=Path(candidate).resolve()
    if not anchor.is_file() or not candidate.is_file():raise ValueError('RoMa inputs must exist')
    health=provider.health();weights=health.get('weights_id')
    if not isinstance(weights,str) or not weights:raise ValueError('RoMa worker must expose weights_id')
    cache=Cache(cache_root);parents=[('anchor',file_digest(anchor)),('candidate',file_digest(candidate))]
    config={'setting':str(setting),'samples':int(samples),'map_resolution':int(map_resolution)}
    version=f"{weights}:{health.get('backend_revision','unknown')}:{_source_version()}"
    key=stage_key(cache,'roma-omega',config=config,parents=parents,version=version)
    restored=restore_entry(cache,key,Path(output_dir))
    if restored is not None:
        files={Path(x['local_path']).name:Path(x['local_path']) for x in restored['artifacts']}
        meta=restored.get('metadata') or {};metrics=meta.get('metrics') or {}
        result={'ok':True,'accepted':bool(meta.get('accepted')),'cache_hit':True,'cache_key':key,'weights_id':weights,
                'report_json':str(files['roma_report.json']),'dense_npz':str(files['roma_dense.npz']),'metrics':metrics}
        if runtime_graph is not None:runtime_graph.add(stage='roma-omega',key=key,parents=[x[1] for x in parents],status='cache_hit',metrics=metrics,outputs=[result['report_json'],result['dense_npz']])
        return result
    with stage_metrics() as tm:result=provider.validate(anchor,candidate,Path(output_dir),setting=setting,samples=samples,map_resolution=map_resolution)
    report=Path(result['report_json']);dense=Path(result['dense_npz']);metrics=dict(result.get('metrics') or {});metrics['stage_telemetry']=tm
    publish_entry(cache,key,artifacts=[{'local_path':str(report),'kind':'report'},{'local_path':str(dense),'kind':'dense'}],metadata={'metrics':metrics,'weights_id':weights,'config':config,'accepted':bool(result.get('accepted'))})
    result=dict(result,cache_hit=False,cache_key=key,metrics=metrics)
    if runtime_graph is not None:runtime_graph.add(stage='roma-omega',key=key,parents=[x[1] for x in parents],status='completed',metrics=metrics,outputs=[str(report),str(dense)])
    return result
