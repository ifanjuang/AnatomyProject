"""Run the reviewed upstream RealDenseFace entrypoint in its OWN environment.
Opt-in export hook only; does not install dependencies or mutate upstream files.
Run from a separate process, with trusted reviewed repo/model resources.
"""
import argparse, hashlib, json, os, subprocess, sys
from pathlib import Path
import numpy as np

REVIEWED={
 'fit_single_image.py':'4a265c1f24c9e50cbfd6c3ae8e8e650b690a70fd',
 'camera/camera.py':'b0723657185a21221af0a56eec6b99a10b63fbb4',
 'tracker/fitting/gn_flame_optimizer.py':'af9c43a8569939bd0eea063548c5c2c1cde01f30',
}

def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def blob(p):
    b=Path(p).read_bytes();return hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()

def verify(root):
    for name,h in REVIEWED.items():
        if blob(root/name)!=h:raise ValueError('unreviewed upstream blob: '+name)
    # Require pinned checkout and no tracked modifications. Untracked weight assets allowed.
    if subprocess.check_output(['git','-C',str(root),'status','--porcelain','--untracked-files=no'],text=True).strip():
        raise ValueError('upstream tracked working tree is dirty')
    return subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip()

def instrument(source):
    mark='    # 4-panel viz\n'
    if source.count(mark)!=1:raise ValueError('unreviewed export insertion point')
    return source.replace(mark,'    _sharp2_export(args, optimizer, optimizer_config, fit_result, flame_config, image_width, image_height, input_path)\n\n'+mark)

def run(root,image,out,fov=None,no_compile=False):
    root=Path(root).resolve(strict=True); image=Path(image).resolve(strict=True);out=Path(out).resolve()
    if out.exists() or out.is_relative_to(root) or image.is_relative_to(out):raise ValueError('new independent output directory required')
    if fov is not None and not 0<fov<180:raise ValueError('invalid override')
    rev=verify(root); source_sha=sha(image)
    defaults=dict(model_config='configs/model/vitb.yaml',model_weights='weights/realdenseface/vitb.pth',fitting_config='configs/fitting/single_image.yaml',flame_model='weights/flame/flame2023.pkl',flame_assets='weights/flame/flame_assets.npz',facebox_weights='weights/facebox/face_box.pth')
    initial_resources={name:sha(root/path) for name,path in defaults.items()}
    out.mkdir(parents=True,exist_ok=False)
    oldcwd=Path.cwd();oldargv=sys.argv[:];oldpath=sys.path[:]
    try:
        os.chdir(root);sys.path.insert(0,str(root))
        def export(args,optimizer,config,fit,flame,w,h,input_path):
            import torch
            # Use upstream decode, not guesses about opaque x ordering.
            with torch.no_grad():
                verts,_=optimizer.decode(fit)
                canonical,_=optimizer._calc_canonical_flame(fit.identity.to(device=optimizer.device,dtype=torch.float32).reshape(300))
                cam=namespace['build_visualization_camera'](fit,w,h,config,args.fov_y_deg)
                projected,valid=cam.project_points(verts,in_viewport=True)
            def arr(t):return t.detach().cpu().numpy()
            v=arr(verts); neutral=arr(canonical).reshape(-1,3)
            with np.load(flame.flame_assets_path,allow_pickle=False) as d:faces=d['faces'].copy()
            if v.ndim!=2 or neutral.shape!=v.shape or faces.ndim!=2 or faces.shape[1]!=3 or faces.dtype.kind not in 'iu' or faces.min()<0 or faces.max()>=len(v):raise ValueError('unexpected native mesh topology')
            if sha(input_path)!=source_sha or verify(root)!=rev:raise ValueError('source changed during inference')
            resources={name:sha(Path(getattr(args,name))) for name in ('model_config','model_weights','fitting_config','flame_model','flame_assets','facebox_weights')}
            if resources!=initial_resources:raise ValueError('resources changed during inference')
            np.savez_compressed(out/'native_mesh.npz',vertices=v,faces=faces,canonical_identity_vertices=neutral,
                K=arr(cam.intrisics),world_to_camera=arr(cam.get_w2v),native_pixels=arr(projected)[...,:2],native_visible=arr(valid).astype(bool),
                source_rgb_sha256=np.array(source_sha),image_hw=np.array([h,w]),
                report_json=np.array(json.dumps(dict(schema='sharp2.rdf_native/1',revision=rev,reviewed_blobs=REVIEWED,resources=resources,
                    source_rgb_sha256=source_sha,units='native_model_not_metric_qualified',canonical='native_identity_space_not_camera',geometry_published=False))))
        namespace={'__name__':'__main__','__file__':str(root/'fit_single_image.py'),'_sharp2_export':export}
        sys.argv=[str(root/'fit_single_image.py'),'--input',str(image),'--output_npz',str(out/'native_parameters.npz')]
        if fov is not None:sys.argv+=['--fov_y_deg',str(fov)]
        if no_compile:sys.argv+=['--no_compile']
        # Execute exactly the reviewed entrypoint plus one explicit export hook.
        exec(compile(instrument((root/'fit_single_image.py').read_text(encoding='utf-8-sig')),str(root/'fit_single_image.py'),'exec'),namespace)
        if not (out/'native_mesh.npz').is_file():raise RuntimeError('missing native export')
        (out/'complete.json').write_text(json.dumps({p.name:sha(p) for p in (out/'native_mesh.npz',out/'native_parameters.npz')},indent=2))
    finally:
        os.chdir(oldcwd);sys.argv=oldargv;sys.path[:]=oldpath
    return out

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('repo');p.add_argument('image');p.add_argument('--output',required=True);p.add_argument('--fov-y',type=float);p.add_argument('--no-compile',action='store_true');a=p.parse_args();run(a.repo,a.image,a.output,a.fov_y,a.no_compile)
