"""Pure helpers for retained UI; no host or GPU dependency."""
import json
import math
from dataclasses import dataclass

LENS_KEYS=('k1','k2','p1','p2','k3')
LENS_LIMITS={'k1':(-0.5,0.5),'k2':(-0.3,0.3),'p1':(-0.05,0.05),'p2':(-0.05,0.05),'k3':(-0.2,0.2)}

def lens_get(profile,key):
    return float(profile.split(',')[LENS_KEYS.index(key)])

def lens_set(profile,key,value):
    val=float(value)
    if not math.isfinite(val): raise ValueError('Non-finite coefficient')
    lo,hi=LENS_LIMITS[key]
    values=[float(x) for x in profile.split(',')]
    values[LENS_KEYS.index(key)]=max(lo,min(hi,val))
    return ','.join(format(v,'.9g') for v in values)

def marker(text,w,h):
    try:
        x,y=map(float,text.split(','))
        if min(w,h)<2 or not (0<=x<=w-1 and 0<=y<=h-1): return None
        return (100*x/(w-1),100*y/(h-1))
    except (ValueError,TypeError): return None

def loupe_geometry(u,v,w,h,lw,lh,zoom):
    if min(w,h,lw,lh,zoom)<=0 or not all(math.isfinite(x) for x in (u,v,w,h,lw,lh,zoom)) or not (0<=u<=1 and 0<=v<=1):raise ValueError('Invalid loupe geometry')
    return w*zoom,h*zoom,lw/2-u*w*zoom,lh/2-v*h*zoom

PREFIX='SHARP2_PROGRESS='
@dataclass
class Progress:
    phase:str=''
    done:int=0
    total:int|None=None
    complete:bool=False
    def update(self,line):
        if not line.startswith(PREFIX):return False
        try:
            d=json.loads(line[len(PREFIX):]); phase=d['phase']; done=d['done']; total=d.get('total'); complete=d.get('complete',False)
            if phase not in ('depth','sharp','original','prepare','export','refine') or type(done) is not int or done<0 or (total is not None and (type(total) is not int or total<1 or done>total)) or type(complete) is not bool:return False
        except (ValueError,KeyError,TypeError):return False
        self.phase,self.done,self.total,self.complete=phase,done,total,complete
        return True
    @property
    def percent(self):return 100 if self.complete else int(100*self.done/self.total) if self.total else 0
    @property
    def label(self):
        name={'depth':'Depth Pro 2','sharp':'GS reconstruction / export','original':'SHARP Native','prepare':'Preparing','export':'Export','refine':'HD refinement'}.get(self.phase,'Preparing')
        unit='iterations' if self.phase=='refine' else 'frames'
        return name+ (f' · {self.done}/{self.total} {unit}' if self.total else f' · {self.done} {unit}' if self.done else '')+(' · complete' if self.complete else '')
