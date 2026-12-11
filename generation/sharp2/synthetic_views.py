"""Conservative candidate selection; no pose estimation or fusion.
Scores are supplied by upstream validation, not inferred from image appearance.
"""
import argparse,json,math
from pathlib import Path

def select(data, limit=4, min_angle=8, max_angle=30, min_overlap=.65, min_consistency=.85):
    if not 0<=limit<=4: raise ValueError('Synthetic pilot supports at most four candidates')
    if not 0<min_angle<=max_angle<=45 or not 0<=min_overlap<=1 or not 0<=min_consistency<=1: raise ValueError('Invalid thresholds')
    anchor=data['anchor']; seen={anchor}; eligible=[]; rejected=[]
    for c in data['candidates']:
        name=c['image']
        if name in seen: raise ValueError('Duplicate image identifier')
        seen.add(name)
        try:
            angle,overlap,consistency,sharpness=(float(c[k]) for k in ('angle_deg','overlap','consistency','sharpness'))
            valid=all(map(math.isfinite,(angle,overlap,consistency,sharpness))) and all(0<=x<=1 for x in (overlap,consistency,sharpness))
        except (KeyError,ValueError,TypeError): valid=False
        if not valid or c.get('pose_verified') is not True: reason='unverified_metrics_or_pose'
        elif not min_angle<=abs(angle)<=max_angle: reason='angle'
        elif overlap<min_overlap or consistency<min_consistency: reason='consistency_or_overlap'
        else:
            eligible.append((c,angle,consistency*sharpness)); continue
        rejected.append(dict(image=name,reason=reason))
    selected=[]; angles=[0.]
    while eligible and len(selected)<limit:
        eligible.sort(key=lambda x:(x[2]*min(1,min(abs(x[1]-a) for a in angles)/15),x[0]['image']),reverse=True)
        c,angle,_=eligible.pop(0)
        if min(abs(angle-a) for a in angles)<min_angle:
            rejected.append(dict(image=c['image'],reason='redundant_angle')); continue
        angles.append(angle); selected.append(dict(c,source='synthetic',authority='hypothesis',may_modify_anchor=False))
    rejected.extend(dict(image=c['image'],reason='budget') for c,_,_ in eligible)
    return dict(anchor=dict(image=anchor,source='real',locked=True),selected=selected,rejected=rejected,fusion_performed=False)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('manifest'); p.add_argument('output'); p.add_argument('--limit',type=int,default=4); a=p.parse_args()
    src=Path(a.manifest); dst=Path(a.output)
    if src.resolve()==dst.resolve(): raise ValueError('Output must differ from input')
    result=select(json.loads(src.read_text(encoding='utf-8')),a.limit)
    with dst.open('x',encoding='utf-8') as f: json.dump(result,f,indent=2,allow_nan=False)
