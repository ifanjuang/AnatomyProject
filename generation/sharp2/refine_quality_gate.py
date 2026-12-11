"""Conservative paired render gate. Does not launch a renderer or promote a scene."""
import numpy as np


def compare(reference, candidate, target, *, max_psnr_loss_db=.25, max_mae_increase=.005):
    """RGB arrays in [0,1], shape (views,height,width,3), identical camera settings."""
    a,b,t=(np.asarray(x,dtype=np.float32) for x in (reference,candidate,target))
    if a.shape!=b.shape or a.shape!=t.shape or a.ndim!=4 or a.shape[-1]!=3 or min(a.shape)<1:
        raise ValueError('paired RGB render arrays required')
    if any(not np.isfinite(x).all() or x.min()<0 or x.max()>1 for x in (a,b,t)):
        raise ValueError('invalid RGB values')
    if not np.isfinite([max_psnr_loss_db,max_mae_increase]).all() or min(max_psnr_loss_db,max_mae_increase)<0:
        raise ValueError('invalid gate thresholds')
    mse0=np.array([np.mean((x-y)**2,dtype=np.float64) for x,y in zip(a,t)])
    mse1=np.array([np.mean((x-y)**2,dtype=np.float64) for x,y in zip(b,t)])
    loss=10*np.log10(np.maximum(mse1,1e-12)/np.maximum(mse0,1e-12))
    mae=np.array([np.mean(abs(y-z),dtype=np.float64)-np.mean(abs(x-z),dtype=np.float64) for x,y,z in zip(a,b,t)])
    return {'accepted':bool(np.all(loss<=max_psnr_loss_db)&np.all(mae<=max_mae_increase)),
            'psnr_loss_db':loss.tolist(),'mae_increase':mae.tolist(),'views':len(a),
            'promoted':False,'requires_verified_camera_pairing':True}


def run_validated(original, cameras, destination, render, target, *, ratios=(.05,.10,.20), prune=None):
    """Renderer callback (ply, cameras) -> normalized RGB; caller owns camera binding.

    Publishes a separate validated candidate, never mutates the active scene.
    """
    from pathlib import Path
    import shutil
    import hashlib
    from dataset_transaction import staged_dataset
    from metric_artifacts import atomic_manifest
    from refine_prune_adapter import run_refine
    original=Path(original).resolve(); cameras=Path(cameras).resolve()
    destination=Path(destination).resolve()
    if original.is_relative_to(destination) or cameras.is_relative_to(destination):
        raise ValueError('destination overlaps source')
    prune=prune or run_refine
    def digest(p):
        with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
    identity=(digest(original),digest(cameras))
    baseline=np.array(render(original,cameras),copy=True)
    reports=[]; best=None; best_count=float("inf")
    with staged_dataset(destination) as stage:
        stage.mkdir()
        for i,ratio in enumerate(sorted(set(ratios))):
            if not 0<ratio<1: raise ValueError('invalid pruning ratio')
            report=prune(original,cameras,stage/f'trial_{i}',prune_ratio=ratio)
            path=Path(report['output_ply']).resolve()
            if not path.is_relative_to(stage.resolve()) or not path.is_file(): raise ValueError('invalid candidate path')
            gate=compare(baseline,render(path,cameras),target)
            reports.append(dict(ratio=ratio,gate=gate))
            if gate['accepted']:
                if prune is run_refine:
                    from ply_audit import read_vertices
                    count=len(read_vertices(path)[0])
                else:
                    count=report.get('audit',{}).get('output_vertices',1-ratio)
                if count<best_count: best=path; best_count=count
        if identity!=(digest(original),digest(cameras)): raise RuntimeError('source or cameras changed during validation')
        if best is not None: shutil.copy2(best,stage/'validated.ply')
        result=dict(accepted=best is not None,promoted=False,output_ply='validated.ply' if best else None,source_sha256=identity[0],cameras_sha256=identity[1],trials=reports)
        atomic_manifest(stage/'validation.json',result)
    return result
