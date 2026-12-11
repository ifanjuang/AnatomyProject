"""CPU visual demonstration of subject-only refinement (synthetic, no ML)."""
from pathlib import Path
import argparse
import numpy as np
import torch
from PIL import Image,ImageDraw,ImageFont
from direct_anatomy import build
from structure_direct import refine_structure,regional_gate
from subject_density_guard import SubjectGuard,protect_raster
from direct_anatomy_render import render_views
from reference_raster import ReferenceRaster
from camera_contract import intrinsics
from metric_artifacts import atomic_manifest


def demo(out):
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    torch.set_num_threads(1)
    h,w=48,56;y,x=np.indices((h,w));z=np.full((h,w),2,np.float32);alpha=np.ones_like(z)
    rgb=np.stack([np.where(x%4<2,45,210),np.where(y%4<2,70,200),np.full_like(x,145)],-1).astype(np.uint8)
    # Deliberately detailed background and foreground; preserve the unknown band.
    dist=((x-28)/22)**2+((y-24)/19)**2
    mask=np.where(dist<.9,1.,np.where(dist<=1,.5,0.)).astype(np.float32)
    g=SubjectGuard(mask);K=intrinsics(80,(h,w));base,_=build(z,alpha,rgb,K,stride=4)
    d,p,stats=refine_structure(base,z,alpha,rgb,K,stride=4,subject_guard=g)
    a=out/'base';b=out/'candidate';a.mkdir();b.mkdir();v=render_views(base,K,z.shape,a,backend=ReferenceRaster(),angles=(0,30,60));u=render_views(d,K,z.shape,b,backend=ReferenceRaster(),angles=(0,30,60),pivot_z=v['pivot_z'])
    gate=protect_raster(regional_gate(a,b,v,u,rgb,np.where(g.core,1.,0.)),a,b,v,u,g)
    frozen=~g.safe(base,K);kids=p['level']!=0;stats.update(protected_parents=int(frozen.sum()),new_children_outside_core=int((~g.core[d['uv'][kids,1],d['uv'][kids,0]]).sum()),background_source_gate=gate['subject_background'],paired_gate=gate,synthetic=True,preferred_diagnostic='candidate' if gate['status']=='diagnostic_gate_passed' else 'baseline')
    atomic_manifest(out/'report.json',stats)
    font=ImageFont.truetype('DejaVuSans.ttf',17); title=ImageFont.truetype('DejaVuSans.ttf',22);canvas=Image.new('RGB',(960,700),'#f5f5f5');draw=ImageDraw.Draw(canvas)
    draw.text((14,10),'Sharp2 — densification limitée au sujet',font=title,fill='black');draw.text((14,40),'Test synthétique : fond texturé, sujet et bande de contour protégée.',font=font,fill='black')
    mat=np.zeros((h,w,3),np.uint8);mat[mask<=.01]=[104,104,104];mat[(mask>.01)&(mask<.99)]=[220,168,77];mat[g.core]=[75,150,117]
    centers=np.array(mat);im=Image.fromarray(centers).resize((280,240),Image.Resampling.NEAREST);dd=ImageDraw.Draw(im)
    for i,(xx,yy) in enumerate(base['uv']):
        if frozen[i]:dd.ellipse((xx*5-2,yy*5-2,xx*5+2,yy*5+2),fill='#e8e8e8')
    for xx,yy in d['uv'][kids]:dd.ellipse((xx*5-2,yy*5-2,xx*5+2,yy*5+2),fill='#153923')
    panels=[('Image source',Image.fromarray(rgb)),('Masque : vert = sujet',Image.fromarray(mat)),('Centres : noir = enfants',im), (f'Reférence : {len(base["uv"])} GS',Image.open(a/'yaw_+00_rgb.png')),(f'Candidat : {len(d["uv"])} GS',Image.open(b/'yaw_+00_rgb.png')),('Différence RGB × 5',Image.fromarray(np.minimum(255,5*np.abs(np.array(Image.open(a/'yaw_+00_rgb.png'),dtype=int)-np.array(Image.open(b/'yaw_+00_rgb.png'),dtype=int))).astype(np.uint8)))]
    for i,(label,panel) in enumerate(panels):
        px=14+(i%3)*316;py=75+(i//3)*290;draw.text((px,py),label,font=font,fill='black');canvas.paste(panel.resize((280,240),Image.Resampling.NEAREST),(px,py+27))
    draw.text((14,660),f"Parents protégés : {stats['protected_parents']} | Enfants hors sujet : {stats['new_children_outside_core']} | Pixels protégés altérés > 1 : {gate['subject_background']['changed_pixels_above_one_code']}",font=font,fill='black')
    canvas.save(out/'comparatif.png');return stats

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('output');a=p.parse_args();demo(a.output)
