"""Reproducible CPU illustration, not model inference or portrait reconstruction."""
import argparse
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from camera_contract import intrinsics
from direct_anatomy import build,export
from direct_anatomy_render import render_views
from reference_raster import ReferenceRaster
from metric_artifacts import atomic_manifest

def demo(out):
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    h,w=40,40;K=intrinsics(52,(h,w));y,x=np.indices((h,w));u=(x-K[0,2])/52;v=(y-K[1,2])/52
    # Ray intersection with analytic ellipsoid, then a small axial relief.
    A=(u/.53)**2+(v/.65)**2+1/.45**2;B=-2*2/.45**2;C=(2/.45)**2-1;disc=B*B-4*A*C
    mask=disc>0;z=np.where(mask,(-B-np.sqrt(np.maximum(disc,0)))/(2*A),np.nan).astype(np.float32)
    rgb=np.stack((.55+.28*np.sin(x*.45),.60+.25*np.cos(y*.37),.50+.35*np.sin((x+y)*.32)),axis=-1)
    rgb=np.rint(np.clip(rgb,0,1)*255).astype(np.uint8);rgb[~mask]=0
    Image.fromarray(rgb).save(out/'source.png')
    variants={'base':z,'relief':np.where(mask,z+.018*np.sin(x*.8)*np.cos(y*.6),np.nan).astype(np.float32)}
    reports={}
    for key,depth in variants.items():
        folder=out/key;folder.mkdir();d,stats=build(depth,mask.astype(np.float32),rgb,K);export(folder/'surface.ply',d)
        stats['views']=render_views(d,K,(h,w),folder,backend=ReferenceRaster(),angles=(0,30,60),pivot_z=2.)
        reports[key]=stats
    atomic_manifest(out/'report.json',dict(synthetic=True,variants=reports))
    try: font=ImageFont.truetype('DejaVuSans.ttf',20);small=ImageFont.truetype('DejaVuSans.ttf',15)
    except OSError: font=small=ImageFont.load_default()
    canvas=Image.new('RGB',(1010,690),'#f4f4f4');draw=ImageDraw.Draw(canvas)
    draw.text((20,13),'Sharp2 — test CPU : Gaussian Surfels sur une surface synthétique',font=font,fill='black')
    draw.text((20,42),'Calcul réel, sans inférence Sapiens2 / DP2 / SHARP. Vues virtuelles, même pivot.',font=small,fill='black')
    for j,(kind,angle) in enumerate([(k,a) for k in ('rgb','gray') for a in (0,30,60)]):
        xx=20+j*165;draw.text((xx,79),f'{angle}° '+('RGB' if kind=='rgb' else 'gris'),font=small,fill='black')
        for i,key in enumerate(variants):
            yy=130+i*230;im=Image.open(out/key/f'yaw_{angle:+03d}_{kind}.png').resize((160,160),Image.Resampling.NEAREST);canvas.paste(im,(xx,yy))
    draw.text((20,108),'A — ellipsoïde analytique',font=small,fill='black');draw.text((20,338),'B — même couleur, relief axial synthétique ajouté',font=small,fill='black')
    draw.text((20,545),'Source RGB',font=small,fill='black');canvas.paste(Image.open(out/'source.png').resize((110,110),Image.Resampling.NEAREST),(20,570))
    draw.text((150,575),'Les zones noires correspondent à la couverture manquante / au fond noir.',font=small,fill='black')
    draw.text((150,600),'La surface n’est pas complétée derrière la partie visible.',font=small,fill='black')
    canvas.save(out/'comparatif.png')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('output');demo(p.parse_args().output)
