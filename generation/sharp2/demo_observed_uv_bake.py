"""Synthetic UV0 -> UV1/UDIM diagnostic with known front and hidden planes."""
import argparse
import json
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
from observed_uv_bake import bake


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
    n=128;N=256;K=np.array([[n,0,(n-1)/2],[0,n,(n-1)/2],[0,0,1.]])
    v=np.array([[-1,-1,2],[-1,1,2],[1,1,2],[1,-1,2.]])
    f=np.array([[0,1,2],[0,2,3]]);uv=np.array([[0,1],[0,0],[1,0],[1,1.]])[f]
    yy,xx=np.indices((n,n));core=((xx-(n-1)/2)/52)**2+((yy-(n-1)/2)/58)**2<1
    y,x=np.indices((N,N));mask=np.repeat(np.repeat(core,2,0),2,1)
    photo=np.stack((160+55*np.sin(x*.31)*np.cos(y*.11),105+55*np.sin(y*.23),100+45*np.cos((x+y)*.39)),-1).clip(0,255).astype(np.uint8)
    photo[~mask]=[35,150,95];z=np.full((n,n),2.)
    s=(np.vstack((v,v*1.1)),np.vstack((f,f+4)),np.concatenate((uv,uv+[1,0])),np.ones(4,bool),photo,z,core,K)
    d,r=bake(*s,size=(N,N)); e,q=bake(*s,tile=(1,0),size=(N,N))
    colors=np.array([[35,35,35],[74,158,198],[218,166,83],[187,80,85]],np.uint8)
    panels=[photo,d['rgb'],colors[d['provenance']],colors[e['provenance']]]
    im=Image.new('RGB',(4*N, N+34),(245,245,245));draw=ImageDraw.Draw(im)
    for i,(panel,label) in enumerate(zip(panels,['UV0 : photo native','1001 : RGB observe','1001 : provenance','1002 : surface occultee'])):
        im.paste(Image.fromarray(panel),(i*N,34));draw.text((i*N+8,10),label,fill=(10,10,10))
    im.save(a.output/'comparatif.png');Image.fromarray(d['rgb']).save(a.output/'observed_rgb.1001.png')
    (a.output/'report.json').write_text(json.dumps(dict(front=r,hidden=q),indent=2),encoding='utf-8')
    print(json.dumps(dict(front=r['observed'],hidden=q['observed'],unknown=r['unknown']),indent=2))

if __name__=='__main__':main()
