"""Reproducible synthetic texture/normal reference on a tilted planar surface."""
import argparse
import json
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from camera_contract import intrinsics
from direct_anatomy import build
from subject_density_guard import SubjectGuard
from photo_uv import mappings,native_support
from photo_uv_reference import render
from metric_artifacts import atomic_manifest


def run(output):
    out=Path(output);out.mkdir(parents=True,exist_ok=False)
    h,w=48,64;H,W=h*3,w*3; K=intrinsics(100,(h,w));y,x=np.indices((h,w));tilt=.35
    z=(2/(1-tilt*(x-K[0,2])/K[0,0])).astype(np.float32)
    core=(x>=4)&(x<w-4)&(y>=4)&(y<h-4);alpha=core.astype(np.float32)
    Y,X=np.indices((H,W)); # deliberately high-frequency, oblique photo detail
    stripes=np.sin((X+Y*.7)*np.pi/3);spots=np.cos(X*np.pi/4)*np.cos(Y*np.pi/4)
    rgb=np.clip(np.stack((155+65*stripes,125+50*spots,115+45*np.sin((Y-X*.3)*np.pi/3)),axis=-1),0,255).astype(np.uint8)
    grid=np.asarray(Image.fromarray(rgb).resize((w,h),Image.Resampling.LANCZOS))
    data,_=build(z,alpha,grid,K,stride=4,support=core);keep=SubjectGuard(alpha).safe(data,K);data={k:v[keep] for k,v in data.items()}
    m=mappings(data,K,z.shape,rgb.shape[:2]);ns=native_support(z,core,m['grid_from_photo'],rgb.shape[:2]);
    # Synthetic normal residual independent of RGB, not an estimated skin texture.
    n=np.array([-tilt,0,1.]);n/=np.linalg.norm(n);nn=np.broadcast_to(n,(*z.shape,3)).copy();nn[...,1]+=.22*np.sin(x*np.pi/3)*np.cos(y*np.pi/4);nn/=np.linalg.norm(nn,axis=-1,keepdims=True)
    Image.fromarray(rgb).save(out/'photo.png');Image.fromarray(ns.astype(np.uint8)*255).save(out/'support.png')
    pivot=np.array([0.,0.,2.]);records=[]; tiles=[]
    for angle in (0,30,60):
        a=np.deg2rad(angle);R=np.array([[np.cos(a),0,np.sin(a)],[0,1,0],[-np.sin(a),0,np.cos(a)]]);V=np.eye(4);V[:3,:3]=R;V[:3,3]=pivot-R@pivot
        result,stats=render(data,m,rgb,ns,z,core,m['photo_K'],(H,W),view=V,normals=nn)
        for k,img in result.items():
            Image.fromarray(np.rint(img*255).astype(np.uint8) if k=='alpha' else img).save(out/f'yaw_{angle:02d}_{k}.png')
        safe=(result['alpha']>.9)&ns
        if angle==0:
            if not safe.any():raise RuntimeError('no source comparison coverage')
            err=lambda k:float(np.mean((result[k][safe].astype(float)-rgb[safe])**2))
            stats.update(source_mse_flat=err('flat'),source_mse_exact=err('exact'),source_mse_affine=err('affine'),source_mse_pixels=int(safe.sum()),protected_alpha_gt_one_code=int((result['alpha'][~ns]>1/255).sum()))
        stats['yaw']=angle;records.append(stats);tiles.append([result[k] for k in ('flat','exact','affine','normal_base','normal_detail')])
    # PNG montage from the computed results. No generated illustrations.
    scale=2;tw,th=W*scale,H*scale; margin=20; head=56; label=28; row_h=th+label+8
    canvas=Image.new('RGB',(5*(tw+8)+2*margin,head+3*row_h+30),'#f3f5f7');draw=ImageDraw.Draw(canvas)
    try: font=ImageFont.truetype('DejaVuSans.ttf',20);small=ImageFont.truetype('DejaVuSans.ttf',16)
    except OSError:font=small=ImageFont.load_default()
    draw.text((margin,12),'Sharp2 — projection photo native / normales de détail (surface synthétique CPU)',font=font,fill='#182331')
    for i,images in enumerate(tiles):
        for j,(name,img) in enumerate(zip(('RGB constant','UV perspective exacte','UV Jacobien affine','Normale géométrique','Normale + détail'),images)):
            X0=margin+j*(tw+8);Y0=head+i*row_h
            draw.text((X0,Y0),f'{records[i]["yaw"]}° — {name}',font=small,fill='#182331');canvas.paste(Image.fromarray(img).resize((tw,th),Image.Resampling.NEAREST),(X0,Y0+label))
    canvas.save(out/'comparatif.png')
    report=dict(schema='sharp2.photo_uv.synthetic/1',gaussians=len(data['means']),geometry_hw=[h,w],photo_hw=[H,W],geometry_changed=False,same_alpha_for_all_modes=True,background_added=0,affine_probe_p95_px=float(np.quantile(m['affine_probe_error_px'],.95)),views=records,independent_view_validated=False)
    atomic_manifest(out/'report.json',report);return report

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('output');a=p.parse_args();print(json.dumps(run(a.output),indent=2))
