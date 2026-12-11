"""Dev11 few-view orchestration: pair plan -> RoMa graph -> COLMAP/LichtFeld export -> optional BA."""
from __future__ import annotations
import argparse,json,shutil
from pathlib import Path
from multiview_pairing import plan_pairs
from colmap_multiview import export_dataset


def write_plan(geometry_npz,cameras_json,output,max_pairs=None):
    r=plan_pairs(geometry_npz,cameras_json,max_pairs=max_pairs);Path(output).write_text(json.dumps(r,indent=2,allow_nan=False),encoding='utf-8');return r


def _export_staged(geometry_npz,cameras_json,edges_json,output,*,run_ba='auto',overwrite=False,max_seed_points=250000,splats_manifest=None,metric_fusion_manifest=None):
    if run_ba not in ('auto','off','force'):raise ValueError('run_ba must be auto/off/force')
    metric_audit=None
    work=None
    if splats_manifest is not None:
        from multiview_splatreg import augment_edges
        import tempfile
        Path(output).resolve().parent.mkdir(parents=True,exist_ok=True)
        work=Path(tempfile.mkdtemp(prefix='sharp2-splatreg-',dir=Path(output).resolve().parent.parent))
        augmented=augment_edges(edges_json,splats_manifest,work)
        try:
            from metric_pose_graph import audit_manifest
            from vggt_geometry import load_geometry
            metric_audit=audit_manifest(augmented,len(load_geometry(geometry_npz)["extrinsics"]))
        except Exception as exc:
            metric_audit={"accepted":False,"reason":f"audit_unavailable:{type(exc).__name__}:{exc}"}
        metric_audit["promoted"]=False
        (work/"metric_pose_graph.json").write_text(json.dumps(metric_audit,indent=2,allow_nan=False),encoding="utf-8")
        edges_json=work/'multiview_edges_splatreg.json'
    report=export_dataset(geometry_npz,cameras_json,output,graph_manifest=edges_json,max_seed_points=max_seed_points,overwrite=overwrite)
    ba_plan=(report.get('graph') or {}).get('ba_recommendation') or {'enabled':False,'reason':'no_graph'}
    ba={'requested':run_ba,'planned':ba_plan,'executed':False}
    if run_ba not in ('auto','off','force'):raise ValueError('run_ba must be auto/off/force')
    should=(run_ba=='force') or (run_ba=='auto' and bool(ba_plan.get('enabled')))
    if should:
        if not bool(ba_plan.get('enabled')) and run_ba!='force':
            should=False
        elif int((report.get('ba_tracks') or {}).get('count',0))<32:
            ba.update(reason='insufficient_tracks');should=False
    if should:
        try:
            from pycolmap_refine import refine
            root=Path(output).resolve();refined=root/'ba_refined';r=refine(root/'sparse/0',refined,min_track_length=2)
            if not r.get('accepted'):
                if run_ba=='force':
                    raise RuntimeError('Bundle adjustment rejected: '+str(r.get('reason','quality_gate')))
                ba.update(executed=True,result=r,reason='ba_rejected_keep_vggt')
            else:
                # Refined poses are not yet independently validated against the seed.
                # Preserve the complete candidate without mixing coordinate frames.
                ba.update(executed=True,result=r,reason='ba_candidate_not_promoted',promoted=False)
        except RuntimeError as e:
            if run_ba=='force':raise
            ba.update(reason='pycolmap_unavailable',message=str(e))
        except Exception as e:
            if run_ba=='force':raise
            ba.update(reason='ba_failed_closed',message=f'{type(e).__name__}: {e}')
    elif 'reason' not in ba:
        ba['reason']='disabled_by_policy' if run_ba=='off' else ba_plan.get('reason','not_planned')
    auto_candidate=False
    if metric_fusion_manifest is None and metric_audit and metric_audit.get("accepted"):
        from metric_candidate_manifest import build
        try:
            candidate_manifest=work/"metric_candidate_manifest.json"
            build(splats_manifest,metric_audit,candidate_manifest)
            metric_fusion_manifest=candidate_manifest
            auto_candidate=True
        except (ValueError, KeyError, TypeError, OSError) as exc:
            report["metric_fusion_auto"]={"generated":False,"reason":str(exc)}
    if metric_fusion_manifest is not None:
        from metric_fusion_export import export_candidate
        try:
            report['metric_fusion']=export_candidate(metric_fusion_manifest,Path(output)/'metric_candidate')
        except Exception as exc:
            if not auto_candidate: raise
            report['metric_fusion_auto']={'generated':False,'reason':f'{type(exc).__name__}: {exc}'}
    report['ba_runtime']=ba
    if metric_audit is not None: report['metric_pose_graph']=metric_audit
    Path(output,'sharp2_multiview.json').write_text(json.dumps(report,indent=2,allow_nan=False),encoding='utf-8')
    return report


def export(geometry_npz,cameras_json,edges_json,output,*,run_ba='auto',overwrite=False,max_seed_points=250000,splats_manifest=None,metric_fusion_manifest=None,metric_job=None):
    if metric_job is not None:
        if splats_manifest is not None: raise ValueError("choose metric_job or splats_manifest")
        splats_manifest=Path(metric_job).resolve()/"metric_local.json"
        local=json.loads(splats_manifest.read_text(encoding="utf-8"))
        expected=[(splats_manifest.parent/r["image"]).resolve() for r in local["views"]]
        camera_file=Path(cameras_json).resolve()
        actual=[(camera_file.parent/p).resolve() for p in json.loads(camera_file.read_text(encoding="utf-8"))["images"]]
        if actual!=expected: raise ValueError("VGGT cameras must use the exact processed metric images in manifest order")
    from dataset_transaction import staged_dataset
    with staged_dataset(output, overwrite=overwrite) as stage:
        report = _export_staged(geometry_npz,cameras_json,edges_json,stage,run_ba=run_ba,max_seed_points=max_seed_points,splats_manifest=splats_manifest,metric_fusion_manifest=metric_fusion_manifest)
    return report


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='cmd',required=True)
    q=sub.add_parser('plan');q.add_argument('geometry_npz');q.add_argument('cameras_json');q.add_argument('output');q.add_argument('--max-pairs',type=int)
    q=sub.add_parser('export');q.add_argument('geometry_npz');q.add_argument('cameras_json');q.add_argument('edges_json');q.add_argument('output');q.add_argument('--ba',choices=['auto','off','force'],default='auto');q.add_argument('--max-seed-points',type=int,default=250000);q.add_argument('--overwrite',action='store_true');q.add_argument('--splats-manifest');q.add_argument('--metric-fusion-manifest');q.add_argument('--metric-job')
    a=p.parse_args(argv)
    if a.cmd=='plan':r=write_plan(a.geometry_npz,a.cameras_json,a.output,a.max_pairs);print(json.dumps({'pairs':r['pair_count']},indent=2));return 0
    r=export(a.geometry_npz,a.cameras_json,a.edges_json,a.output,run_ba=a.ba,overwrite=a.overwrite,max_seed_points=a.max_seed_points,splats_manifest=a.splats_manifest,metric_fusion_manifest=a.metric_fusion_manifest,metric_job=a.metric_job);print(json.dumps({'views':len(r['views']),'seed':(r.get('seed') or {}).get('points',0),'ba':r['ba_runtime']},indent=2));return 0
if __name__=='__main__':raise SystemExit(main())
