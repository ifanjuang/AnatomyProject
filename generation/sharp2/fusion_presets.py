"""Versioned, strict settings for guarded screened fusion only."""
from pathlib import Path
import json, math
DEFAULT=dict(structure_strength=.65,smooth_angle=.025,normal_angle=.15,max_log_correction=.15,normal_huber=.5,iterations=512,tolerance=1e-4,irls_steps=2,preconditioner="multigrid")
PROFILES={'balanced':{},'preserve-detail':{'structure_strength':.3,'smooth_angle':.012,'normal_angle':.08,'max_log_correction':.08},'structure':{'structure_strength':.85,'smooth_angle':.05,'normal_angle':.08},'normal-detail':{'structure_strength':.35,'smooth_angle':.012,'normal_angle':.22}}
LIMITS={'structure_strength':(0,1),'smooth_angle':(0,.15),'normal_angle':(0,.35),'max_log_correction':(.001,.20),'normal_huber':(.05,3),'iterations':(8,2048),'tolerance':(1e-7,1e-3),'irls_steps':(1,5)}

def resolve(value='balanced'):
    if value in PROFILES:name=value;overrides={}
    else:
        data=json.loads(Path(value).read_text(encoding='utf-8'))
        if not isinstance(data,dict) or set(data)!={'schema_version','base','overrides'} or type(data['schema_version']) is not int or data['schema_version']!=1:raise ValueError('invalid fusion preset schema')
        name=data['base'];overrides=data['overrides']
        if not isinstance(name,str) or name not in PROFILES or not isinstance(overrides,dict):raise ValueError('invalid fusion preset base/overrides')
    if set(overrides)-set(DEFAULT):raise ValueError('unknown fusion preset field')
    p={**DEFAULT,**PROFILES[name],**overrides}
    for k,v in p.items():
        if k=="preconditioner":
            if v not in ("multigrid","jacobi"):raise ValueError("invalid preconditioner")
            continue
        lo,hi=LIMITS[k]
        if type(v) not in (int,float) or not math.isfinite(v) or not lo<=v<=hi or (k in ('iterations','irls_steps') and type(v) is not int):raise ValueError('invalid fusion preset '+k)
    return dict(schema_version=1,base=name,settings=p)
