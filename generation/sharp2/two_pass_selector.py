"""Two-pass synthetic view selection.

Pass 1 is CPU-only appearance/temporal screening. Pass 2 ranks only the prescreened
images using VGGT-Omega camera/depth-confidence outputs. VGGT units are treated as
relative; no metric-scale claim is made. Dense RoMa validation is deliberately a
later gate, so every final candidate remains `requires_dense_validation=True`.
"""
from __future__ import annotations
import argparse,json,math
from pathlib import Path
import numpy as np
from vggt_geometry import load_geometry,scale_invariant_pose_metrics,confidence_summary


def _finite(x,default=0.):
    try:
        v=float(x); return v if math.isfinite(v) else default
    except (TypeError,ValueError): return default


def _rank01(values):
    a=np.asarray(values,dtype=float); out=np.zeros(len(a),float)
    good=np.isfinite(a)
    ids=np.flatnonzero(good)
    if len(ids)==1: out[ids]=1
    elif len(ids)>1:
        order=ids[np.argsort(a[ids],kind='stable')]
        out[order]=np.linspace(0,1,len(order))
    return out


def prescreen(manifest: dict, limit=12) -> dict:
    if limit<1: raise ValueError('limit must be positive')
    candidates=list(manifest.get('candidates') or [])
    if not candidates: return {'anchor':manifest['anchor'],'selected':[],'rejected':[],'pass':'appearance'}
    sharp=np.log1p([max(0.,_finite(c.get('sharpness_raw'))) for c in candidates])
    sharp_n=_rank01(sharp); matches=np.clip([_finite(c.get('match_fraction')) for c in candidates],0,1)
    base=.65*sharp_n+.35*np.asarray(matches)
    frames=np.array([_finite(c.get('frame_index'),i) for i,c in enumerate(candidates)],float)
    span=max(float(np.ptp(frames)),1.)
    remaining=list(range(len(candidates))); chosen=[]
    while remaining and len(chosen)<min(limit,len(candidates)):
        best=None; best_score=-1.
        for i in remaining:
            if chosen:
                temporal=min(abs(frames[i]-frames[j]) for j in chosen)/span
                diversity=min(1.,temporal*4)
            else: diversity=1.
            score=.8*base[i]+.2*diversity
            key=(score,-frames[i],str(candidates[i].get('image','')))
            if best is None or key>(best_score,-frames[best],str(candidates[best].get('image',''))):
                best=i;best_score=score
        chosen.append(best);remaining.remove(best)
    selected=[]
    for i in chosen:
        row=dict(candidates[i]); row['appearance_score']=float(base[i]); row['pass1_selected']=True; selected.append(row)
    rejected=[{'image':candidates[i].get('image'),'reason':'pass1_budget'} for i in remaining]
    return {'anchor':manifest['anchor'],'selected':selected,'rejected':rejected,'pass':'appearance','geometry_verified':False}


def _novelty(rotation,baseline_ratio):
    # Saturating, scale-invariant novelty; not a pose-accuracy score.
    r=np.clip((rotation-1.)/24.,0,1)
    b=np.clip(((baseline_ratio or 0.)-.002)/.08,0,1)
    return float(max(r,b,.5*(r+b)))


def _dir_angle(a,b):
    a=np.asarray(a,float);b=np.asarray(b,float);na=np.linalg.norm(a);nb=np.linalg.norm(b)
    if na<1e-12 or nb<1e-12:return 0.
    return math.degrees(math.acos(float(np.clip(np.dot(a,b)/(na*nb),-1,1))))


def geometry_select(prescreened: dict, geometry_npz, cameras_json, limit=4, max_rotation_deg=70., min_conf_valid=.25,
                    dual_anchor=False, calibration_max_rotation=70., rear_min_rotation=105.) -> dict:
    if not 0<=limit<=4: raise ValueError('final synthetic view limit must be 0..4')
    cams=json.loads(Path(cameras_json).read_text(encoding='utf-8')); images=[str(Path(x).resolve()) for x in cams.get('images',[])]
    g=load_geometry(geometry_npz)
    if len(images)!=len(g['extrinsics']): raise ValueError('VGGT image/camera count mismatch')
    anchor=str(Path(prescreened['anchor']).resolve())
    if not images or images[0]!=anchor: raise ValueError('VGGT inference must place the real anchor first')
    metrics=scale_invariant_pose_metrics(g['extrinsics'],g['depth'],0)
    conf=[confidence_summary(g['depth_conf'][i],g['depth'][i]) for i in range(len(images))]
    conf_median=[x['median'] if x['median'] is not None else float('-inf') for x in conf]
    conf_rank=_rank01(conf_median)
    by_path={str(Path(c['image']).resolve()):c for c in prescreened.get('selected',[])}
    eligible=[]; rejected=list(prescreened.get('rejected',[]))
    for idx,path in enumerate(images[1:],1):
        c=by_path.get(path)
        if c is None: continue
        m=metrics[idx]; cs=conf[idx]
        rot=float(m['rotation_deg']); br=m['baseline_depth_ratio']; valid_frac=float(cs['valid_fraction'])
        reason=None
        if not math.isfinite(rot) or br is None or not math.isfinite(br): reason='invalid_vggt_pose'
        elif valid_frac<min_conf_valid: reason='insufficient_vggt_depth'
        elif rot>max_rotation_deg: reason='extreme_rotation'
        elif rot<1.0 and br<.004: reason='redundant_pose'
        if reason:
            rejected.append({'image':c['image'],'reason':reason});continue
        appearance=float(c.get('appearance_score',0.)); novelty=_novelty(rot,br); confidence=float(conf_rank[idx])
        score=.35*appearance+.35*novelty+.30*confidence
        row=dict(c,geometry_index=idx,rotation_deg=rot,forward_angle_deg=float(m['forward_angle_deg']),
                 baseline_depth_ratio=float(br),baseline_vector_anchor=m['baseline_vector_anchor'],
                 vggt_confidence_summary=cs,vggt_confidence_rank=confidence,geometry_score=score,
                 pose_source='vggt-omega',pose_candidate=True,pose_verified=False,requires_dense_validation=True)
        eligible.append(row)
    selected=[]
    # In dual-anchor/360 mode reserve one metrically useful front-overlap view and,
    # when available, one genuinely rear view.  The remaining budget still uses the
    # diversity-aware greedy selector below.
    if dual_anchor and eligible and limit>0:
        front=[(i,c) for i,c in enumerate(eligible) if 1.0<=float(c['rotation_deg'])<=float(calibration_max_rotation)]
        if front:
            i,c=max(front,key=lambda z:(z[1]['geometry_score'],str(z[1]['image'])))
            c=eligible.pop(i);c['selection_score']=float(c['geometry_score']);c['selection_role']='metric_scale_calibrator';selected.append(c)
        if len(selected)<limit:
            rear=[(i,c) for i,c in enumerate(eligible) if float(c['rotation_deg'])>=float(rear_min_rotation)]
            if rear:
                i,c=max(rear,key=lambda z:(z[1]['geometry_score'],float(z[1]['rotation_deg']),str(z[1]['image'])))
                c=eligible.pop(i);c['selection_score']=float(c['geometry_score']);c['selection_role']='rear_anchor_candidate';selected.append(c)
    while eligible and len(selected)<limit:
        best=None;best_key=None
        for i,c in enumerate(eligible):
            if selected:
                sep=min(_dir_angle(c['baseline_vector_anchor'],s['baseline_vector_anchor']) for s in selected)
                rotsep=min(abs(c['rotation_deg']-s['rotation_deg']) for s in selected)
                diversity=max(min(1.,sep/20.),min(1.,rotsep/12.))
            else: diversity=1.
            total=.8*c['geometry_score']+.2*diversity
            key=(total,c['geometry_score'],str(c['image']))
            if best_key is None or key>best_key: best=i;best_key=key
        c=eligible.pop(best); c['selection_score']=float(best_key[0]); selected.append(c)
    rejected.extend({'image':c['image'],'reason':'final_budget'} for c in eligible)
    return {'anchor':prescreened['anchor'],'selected':selected,'rejected':rejected,'pass':'geometry',
            'geometry_verified':False,'dual_anchor_selection':bool(dual_anchor),'vggt_checkpoint_sha256':cams.get('checkpoint_sha256'),
            'note':'VGGT poses rank candidates but remain non-metric and require dense validation + DP2 metric scale recovery before fusion.'}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='cmd',required=True)
    a=sub.add_parser('prescreen');a.add_argument('manifest');a.add_argument('output');a.add_argument('--limit',type=int,default=12)
    b=sub.add_parser('geometry');b.add_argument('prescreened');b.add_argument('geometry_npz');b.add_argument('cameras_json');b.add_argument('output');b.add_argument('--limit',type=int,default=4)
    x=p.parse_args(argv)
    if x.cmd=='prescreen': r=prescreen(json.loads(Path(x.manifest).read_text(encoding='utf-8')),x.limit)
    else:r=geometry_select(json.loads(Path(x.prescreened).read_text(encoding='utf-8')),x.geometry_npz,x.cameras_json,x.limit)
    Path(x.output).write_text(json.dumps(r,indent=2,allow_nan=False),encoding='utf-8')
    return r
if __name__=='__main__':main()
