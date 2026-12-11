"""Execute a Dev11 RoMa-Omega pair plan against the persistent local worker."""
from __future__ import annotations
import argparse,json
from pathlib import Path
from roma_provider import RoMaOmegaProvider
from multiview_graph import edge_quality


def _borderline(metrics: dict) -> bool:
    return int(metrics.get('inliers',0))>=32 or float(metrics.get('inlier_ratio',0) or 0)>=.35 or float(metrics.get('candidate_coverage',0) or 0)>=.06


def validate_plan(plan_json: str | Path, output_dir: str | Path, *, url='http://127.0.0.1:8791', samples=5000, precise_retry=True) -> dict:
    plan=json.loads(Path(plan_json).read_text(encoding='utf-8'));images=plan['images'];out=Path(output_dir).resolve();out.mkdir(parents=True,exist_ok=True);provider=RoMaOmegaProvider(url)
    edges=[]
    for k,pair in enumerate(plan['pairs']):
        a=int(pair['a_index']);b=int(pair['b_index']);pair_root=out/f'pair_{k:02d}_{a}_{b}';fast_root=pair_root/'fast'
        fast=provider.validate(images[a],images[b],fast_root,setting='fast',samples=samples)
        chosen=fast;setting='fast'
        metrics=dict(fast.get('metrics') or {})
        if precise_retry and not bool(fast.get('accepted')) and _borderline(metrics):
            precise_root=pair_root/'precise';precise=provider.validate(images[a],images[b],precise_root,setting='precise',samples=samples)
            if bool(precise.get('accepted')) or edge_quality(precise.get('metrics') or {})>edge_quality(metrics):
                chosen=precise;setting='precise'
        edges.append({'a':a,'b':b,'role':pair.get('role'),'planned':pair,'setting':setting,
                      'report':chosen.get('report_json'),'dense':chosen.get('dense_npz'),'accepted':bool(chosen.get('accepted'))})
    manifest={'version':1,'images':images,'edges':edges,'pair_plan':str(Path(plan_json).resolve()),'roma_worker_url':url}
    path=out/'multiview_edges.json';path.write_text(json.dumps(manifest,indent=2,allow_nan=False),encoding='utf-8');return manifest


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('plan');p.add_argument('output');p.add_argument('--url',default='http://127.0.0.1:8791');p.add_argument('--samples',type=int,default=5000);p.add_argument('--no-precise-retry',action='store_true');a=p.parse_args(argv)
    r=validate_plan(a.plan,a.output,url=a.url,samples=a.samples,precise_retry=not a.no_precise_retry);print(json.dumps({'edges':len(r['edges']),'accepted':sum(x['accepted'] for x in r['edges'])},indent=2));return 0
if __name__=='__main__':raise SystemExit(main())
