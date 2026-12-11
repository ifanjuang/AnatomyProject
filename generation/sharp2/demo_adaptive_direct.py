"""CPU-only render of selective shrink-and-replace on a known planar surface."""
import argparse
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from camera_contract import intrinsics
from direct_anatomy import build,export
from direct_anatomy_render import render_views
from adaptive_direct import refine,compare_renders,opacity_retry_needed,attenuate_children
from reference_raster import ReferenceRaster
from metric_artifacts import atomic_manifest


def demo(out):
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    h,w=32,40;y,x=np.indices((h,w));K=intrinsics(55,(h,w));z=np.full((h,w),2,np.float32);alpha=np.ones_like(z)
    # Texture only: a smooth area and a high-frequency area on exactly the same plane.
    rgb=np.zeros((h,w,3),np.uint8);rgb[:]=[123,148,171];rgb[:,20:,0]=np.where(x[:,20:]%4<2,35,230);rgb[:,20:,1]=np.where(y[:,20:]%4<2,195,70);rgb[:,20:,2]=130
    base,stats=build(z,alpha,rgb,K,stride=4);refined,provenance,rr=refine(base,z,alpha,rgb,K,stride=4)
    Image.fromarray(rgb).save(out/'source.png')
    for key,data in [('base',base),('adaptive',refined)]:
        folder=out/key;folder.mkdir();export(folder/'surface.ply',data)
        view=render_views(data,K,(h,w),folder,backend=ReferenceRaster(),angles=(0,30,60),pivot_z=2)
        if key=='base':bv=view
        else:rv=view
    gate=compare_renders(out/'base',out/'adaptive',bv,rv,rgb,alpha)
    raw_gate=gate
    trial=None;selected='adaptive'
    if opacity_retry_needed(gate):
        trial=attenuate_children(refined,provenance);folder=out/'opacity_trial';folder.mkdir();export(folder/'surface.ply',trial)
        tv=render_views(trial,K,(h,w),folder,backend=ReferenceRaster(),angles=(0,30,60),pivot_z=2)
        gate=compare_renders(out/'base',folder,bv,tv,rgb,alpha);selected='opacity_trial'
    atomic_manifest(out/'report.json',dict(synthetic=True,baseline=stats,adaptive=rr,raw_gate=raw_gate,paired_gate=gate,opacity_trial_factor=.9 if trial is not None else None))
    try:font=ImageFont.truetype('DejaVuSans.ttf',22);small=ImageFont.truetype('DejaVuSans.ttf',16)
    except OSError:font=small=ImageFont.load_default()
    canvas=Image.new('RGB',(1010,735),'#f4f4f4');draw=ImageDraw.Draw(canvas)
    draw.text((20,13),'Sharp2 — réduction locale de la taille des Gaussians',font=font,fill='black')
    draw.text((20,44),'Surface plane synthétique. Calcul CPU réel, mêmes caméra, profondeur et RGB.',font=small,fill='black')
    # Upper row: source + baseline and adaptive sampling. Draw projected tangent ellipses
    # (one standard deviation), using actual computed covariance and centers.
    from scipy.spatial.transform import Rotation
    from camera_contract import projection_jacobian
    def sampling(data):
        S=6;im=Image.new('RGB',(w*S,h*S),'white');dr=ImageDraw.Draw(im)
        R=Rotation.from_quat(data['quats'][:,[1,2,3,0]]).as_matrix();A=projection_jacobian(data['means'],K)@(R[:,:,:2]*data['scales'][:,None,:2]); C=A@A.transpose(0,2,1)
        for (u,v),cov,color in zip(data['uv'],C,data['rgb']):
            sx,sy=np.sqrt(np.diag(cov));cx=(u+.5)*S;cy=(v+.5)*S
            dr.ellipse((cx-sx*S,cy-sy*S,cx+sx*S,cy+sy*S),outline=tuple(int(c) for c in color),width=2)
        return im
    for j,(label,im) in enumerate([('Source RGB',Image.fromarray(rgb)),(f"Uniforme : {len(base['uv'])} GS",sampling(base)),(f"Adaptatif : {len(refined['uv'])} GS",sampling(refined))]):
        xx=20+j*330;draw.text((xx,81),label,font=small,fill='black');canvas.paste(im.resize((300,240),Image.Resampling.NEAREST),(xx,106))
    # Lower rows: aligned actual raster pairs, not illustrative renders.
    for j,angle in enumerate((0,30,60)):
        xx=20+j*330;draw.text((xx,365),f'Rendus {angle}° — avant / après',font=small,fill='black')
        for k,key in enumerate(('base',selected)):
            im=Image.open(out/key/f'yaw_{angle:+03d}_rgb.png').resize((148,118),Image.Resampling.NEAREST);canvas.paste(im,(xx+k*151,394))
        for k,key in enumerate(('base',selected)):
            im=Image.open(out/key/f'yaw_{angle:+03d}_alpha.png').convert('RGB').resize((148,118),Image.Resampling.NEAREST);canvas.paste(im,(xx+k*151,533))
    draw.text((20,658),'En bas : couverture alpha. Noir = fond / couverture manquante.',font=small,fill='black')
    draw.text((20,684),f"Parents remplacés : {rr['replaced_parents']} ; sigma tangent médian × {rr['median_world_tangent_scale_ratio']:.2f} ; baisse MSE source : {100*gate['source']['relative_improvement']:.1f} %.",font=small,fill='black')
    draw.text((20,709),f"Alpha : brut {100*raw_gate['views'][-1]['alpha_mass_relative_change']:+.2f} % ; après essai {100*gate['views'][-1]['alpha_mass_relative_change']:+.2f} % à 60°.",font=small,fill='black')
    canvas.save(out/'comparatif.png')
    return gate
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('output');a=p.parse_args();print(demo(a.output))
