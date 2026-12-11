"""Optional LiteCalib diagnostic. Never changes the selected camera.
OpenCV export already uses integer pixel centers; do not shift twice.
"""
import argparse
import json
from pathlib import Path
import numpy as np
from PIL import Image
from camera_contract import intrinsics
from metric_integrity import digest
from source_adapters import positive_scalar


def candidate_report(calibration,image,model,version,manual_focal=None):
    with Image.open(image) as im: h,w=im.height,im.width
    if tuple(calibration.image_size)!=(h,w): raise ValueError('Calibration raster mismatch')
    if calibration.cam_id not in ('pinhole','radial:1','radial:2','radial:3'):
        raise ValueError('Only pinhole/Brown radial candidates supported')
    K,dist=calibration.to_opencv()
    K=np.asarray(K,dtype=float); dist=np.asarray(dist,dtype=float)
    if K.shape==(1,3,3): K=K[0]
    K=intrinsics(K)
    if dist.ndim>2 or (dist.ndim==2 and min(dist.shape)!=1) or not np.isfinite(dist).all(): raise ValueError('Invalid distortion')
    dist=dist.reshape(-1)
    f=float(K[0,0]); delta=np.linalg.norm(K[:2,2]-[(w-1)/2,(h-1)/2])
    compatible=(calibration.cam_id=='pinhole' and np.all(dist==0) and abs(K[0,1])<1e-8 and abs(K[1,1]/f-1)<=.001 and delta<=.5)
    manual=positive_scalar(manual_focal,'manual focal') if manual_focal is not None else None
    return dict(schema_version=1,source='litecalib',model=model,package_version=version,image_sha256=digest(image),image_hw=[h,w],camera_model=calibration.cam_id,intrinsics=K.tolist(),distortion_opencv=dist.tolist(),pixel_centers='integer',calibration_status='model_estimated',scalar_compatible=bool(compatible),candidate_focal_px=f if compatible else None,manual_focal_px=manual,relative_focal_disagreement=(f/manual-1) if manual is not None else None,requires_manual_admission=True,auto_applied=False)


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('image'); p.add_argument('output'); p.add_argument('--model',default='litecalib_vitb'); p.add_argument('--camera',choices=['pinhole','radial:1','radial:2','radial:3'],default='pinhole'); p.add_argument('--device',default='cuda'); p.add_argument('--manual-focal-px',type=float); a=p.parse_args()
    from importlib.metadata import version
    import litecalib
    if Path(a.image).resolve()==Path(a.output).resolve(): raise ValueError('Cannot overwrite source')
    source_hash=digest(a.image)
    with Image.open(a.image) as f: im=f.convert('RGB')
    model=litecalib.load(a.model,device=a.device)
    calibration=model.calibrate(im,cam_id=a.camera)
    report=candidate_report(calibration,a.image,a.model,version('litecalib'),a.manual_focal_px)
    if digest(a.image)!=source_hash or report['image_sha256']!=source_hash: raise ValueError('Image changed during calibration')
    out=Path(a.output); tmp=out.with_name(out.name+'.tmp'); tmp.write_text(json.dumps(report,indent=2,allow_nan=False),encoding='utf-8'); tmp.replace(out)
    print(json.dumps(report,indent=2,allow_nan=False))

if __name__=='__main__': main()
