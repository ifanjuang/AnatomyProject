"""Read-only two-layer SHARP diagnostic; layer IDs are provenance, not roles.
Conditional moments use both layers in the same alpha compositing pass, unlike
isolated RGB renders. No geometry change or semantic classification is made.
"""
import argparse
import json
from pathlib import Path
import numpy as np
import torch
from camera_contract import intrinsics
from metric_integrity import digest
from metric_artifacts import atomic_manifest
from native_spatial import _stats


@torch.no_grad()
def layer_moments(p,q,s,o,layer,V,K,hw,backend):
    if layer.shape!=(len(p),) or layer.dtype!=torch.bool or not bool(layer.any() and (~layer).any()):
        raise ValueError('explicit two-layer row identities required')
    if p.shape!=(len(p),3) or s.shape!=p.shape or q.shape!=(len(p),4) or o.shape!=(len(p),) or V.shape!=(4,4) or K.shape!=(3,3):raise ValueError('invalid Gaussian or camera shapes')
    if not all(bool(torch.isfinite(t).all()) for t in (p,q,s,o,V,K)) or not bool((s>0).all() and (o>=0).all() and (o<=1).all() and ((q.norm(dim=1)-1).abs()<1e-4).all()):
        raise ValueError('invalid Gaussian parameters')
    z=p@V[2,:3]+V[2,3];front=z>1e-6
    if not bool(front.any()):raise ValueError('empty camera support')
    origin=z[front].log().median(); l=torch.where(front,z.clamp_min(1e-6).log()-origin,0.)
    h,w=hw;result={};alpha=None
    for i,mask in enumerate((~layer,layer)):
        m=mask.to(p.dtype);features=torch.stack((m,m*l,m*l.square()),1)
        rgb,a,_=backend(p,q,s,o,features,V[None],K[None],w,h,render_mode='RGB',near_plane=1e-6,packed=True,rasterize_mode='classic')
        if rgb.shape!=(1,h,w,3) or a.shape!=(1,h,w,1):raise ValueError('invalid raster shape')
        a=a[0,...,0];mass,first,second=rgb[0].unbind(-1)
        if not bool(torch.isfinite(rgb).all() and torch.isfinite(a).all() and (a>=0).all() and (a<=1.00001).all() and (mass>=-1e-5).all() and (mass<=a+1e-4).all()):raise ValueError('invalid raster mass')
        if alpha is not None and not torch.allclose(alpha,a,rtol=2e-3,atol=2e-4):raise ValueError('inconsistent full alpha')
        alpha=a;mass=mass.clamp_min(0);covered=mass>1e-6
        mu=first/mass.clamp_min(1e-6);e2=second/mass.clamp_min(1e-6);var=e2-mu.square()
        if bool((covered&(var < -2e-5*(1+e2.abs()+mu.square()))).any()):raise ValueError('invalid layer variance')
        depth=(mu+origin).exp();std=var.clamp_min(0).sqrt()
        if not bool((~covered|(torch.isfinite(depth)&(depth>0))).all()):raise ValueError('invalid layer depth')
        result.update({f'mass{i}':mass,f'depth{i}':torch.where(covered,depth,float('nan')),f'log_std{i}':torch.where(covered,std,float('nan'))})
    if not torch.allclose(result['mass0']+result['mass1'],alpha,rtol=2e-3,atol=2e-4):raise ValueError('layer contributions do not sum to alpha')
    result['alpha']=alpha;result['share1']=torch.where(alpha>1e-6,result['mass1']/alpha.clamp_min(1e-6),float('nan'))
    # Both layers contribute materially; conditional centre depths are not ray/surface intersections.
    both=(alpha>=.9)&(result['mass0']>=.05)&(result['mass1']>=.05)&(result['log_std0']<=.05)&(result['log_std1']<=.05)
    gap=result['depth1'].log()-result['depth0'].log()
    result['both']=both;result['signed_log_gap']=torch.where(both,gap,float('nan'))
    return result


def summarize(m):
    both=m['both']; gap=m['signed_log_gap'][both]
    return dict(high_alpha_pixels=int((m['alpha']>=.9).sum()),both_coherent_pixels=int(both.sum()),
        layer1_share=_stats(m['share1'][m['alpha']>=.9]),signed_log_gap=_stats(gap),
        layer1_in_front_pixels=int((gap<-.01).sum()),layer1_behind_pixels=int((gap>.01).sum()),
        layer1_close_pixels=int((gap.abs()<=.01).sum()),
        role='contribution-weighted log centre depths, not measured surfaces or classification')


def probe(backend,device):
    p=torch.tensor([[0.,0.,2.],[0.,0.,4.]],device=device);q=p.new_tensor([[1,0,0,0]]*2);s=p[:,2,None].expand(-1,3)*.1;o=p.new_tensor([.8,.9]);layer=torch.tensor([False,True],device=device)
    K=p.new_tensor(intrinsics(10.,(3,3)));K[:2,2]+=.5
    m=layer_moments(p,q,s,o,layer,torch.eye(4,device=device),K,(3,3),backend)
    expected={'mass0':.8,'mass1':.18,'depth0':2.,'depth1':4.}
    for key,v in expected.items():
        if not np.isclose(float(m[key][1,1]),v,rtol=2e-3,atol=2e-4):raise RuntimeError('layer contribution probe failed: '+key)
    return {'status':'passed','expected':expected}


def run(job,output,*,max_pixels=250000,device='cuda',backend=None):
    from native_reference import verify
    from enhanced_ply import inspect,to_linear
    from ply_audit import columns
    from perspective_audit import camera,raster_grid,_rgb,probe_camera_contract
    from raster_backend import RasterBackend
    job=Path(job).resolve(strict=True);out=Path(output).resolve()
    if out==job or out.is_relative_to(job):raise ValueError('output must be outside producer job')
    if not 1<=max_pixels<=1_100_000:raise ValueError('invalid audit budget')
    meta=json.loads((job/'animation.json').read_text(encoding='utf-8'))
    if meta['kind']!='image' or len(meta['frames'])!=1 or float(meta.get('metric_scale',1))!=1:raise ValueError('expected unscaled still')
    frame=meta['frames'][0]['name'];r=verify(job,frame);hw=tuple(r['image_hw']);f=r['focal_px'];grid=r['grid_lhw']
    if grid[0]!=2:raise ValueError('expected exactly two native layers')
    path=job/'native_reference'/f'{frame}.ply';manifest=job/'native_reference'/f'{frame}.json';image=job/'cache'/f'{frame}.png'
    tracked=[('ply',path),('manifest',manifest),('image',image),('animation',job/'animation.json'),('depth_cache',job/'cache'/f'{frame}.npz')]
    inputs={k:digest(x) for k,x in tracked}
    if inputs['ply']!=r['ply_sha256'] or inputs['image']!=r['source_sha256']['image'] or inputs['depth_cache']!=r['source_sha256']['depth_cache']:raise ValueError('native provenance mismatch')
    if backend is None and (device!='cuda' or not torch.cuda.is_available()):raise RuntimeError('native CUDA raster required')
    b=backend if backend is not None else RasterBackend(); check=probe(b,device)
    if backend is None:probe_camera_contract(b,device)
    v,_=inspect(path,f,hw[1],hw[0],mmap=False)
    def ten(x):return torch.as_tensor(np.array(x,copy=True),device=device,dtype=torch.float32)
    p=ten(columns(v,('x','y','z')));q=ten(columns(v,('rot_0','rot_1','rot_2','rot_3')));s=ten(columns(v,('scale_0','scale_1','scale_2'))).exp();o=ten(v['opacity']).sigmoid();c=ten(to_linear(np.clip(.5+.28209479177387814*columns(v,('f_dc_0','f_dc_1','f_dc_2')),0,1)));del v
    l=torch.arange(len(p),device=device)>=grid[1]*grid[2]
    shape,k=raster_grid(f,hw,max_pixels);K=ten(k);h,w=shape
    pivot=p.new_tensor([0.,0.,float(p[:,2].median())]);out.mkdir(parents=True,exist_ok=False)
    report=dict(schema='sharp2.layer_role_audit/1',status='diagnostic_complete',input_sha256=inputs,backend=b.version,probe=check,grid_lhw=grid,raster_hw=list(shape),intrinsics_half_pixel=k.tolist(),pivot=pivot.tolist(),views={},geometry_published=False,metric_validated=False,independent_view_validated=False)
    for angle in (0,-15,15,-30,30,-45,45):
        V=camera(pivot,angle,0);m=layer_moments(p,q,s,o,l,V,K,shape,b);folder=out/f'yaw_{angle:+03d}';folder.mkdir()
        files=[]
        with torch.no_grad():
            for name,mask in [('full',torch.ones_like(l)),('layer0',~l),('layer1',l)]:
                rgb,a,_=b(p[mask],q[mask],s[mask],o[mask],c[mask],V[None],K[None],w,h,render_mode='RGB',near_plane=1e-6,packed=True,rasterize_mode='classic')
                # Black background, identical camera. Isolated layers do not preserve full-scene occlusion.
                dest=folder/(name+'.png');_rgb(rgb[0]).save(dest);files.append(dest)
        dest=folder/'maps.npz';np.savez_compressed(dest,**{k:v.cpu().numpy() for k,v in m.items()});files.append(dest)
        from PIL import Image
        share=m['share1'].nan_to_num().clamp(0,1);col=torch.stack((share,torch.zeros_like(share),1-share),-1)*m['alpha'][...,None]
        dest=folder/'contribution.png';Image.fromarray((col.cpu().numpy()*255).round().astype(np.uint8)).save(dest);files.append(dest)
        report['views'][str(angle)]=dict(summarize(m),artifacts={x.name:digest(x) for x in files})
    if inputs!={k:digest(x) for k,x in tracked}:raise ValueError('producer changed during audit')
    atomic_manifest(out/'report.json',report);return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('job');p.add_argument('--output',required=True);p.add_argument('--max-pixels',type=int,default=250000);a=p.parse_args();print(json.dumps(run(a.job,a.output,max_pixels=a.max_pixels),indent=2,allow_nan=False))
