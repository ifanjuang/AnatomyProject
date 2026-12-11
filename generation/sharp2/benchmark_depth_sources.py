"""Compare explicitly aligned axial-Z maps on one identical camera and RGB.
No implicit resize, scale fit, or model inference; reference is not truth by default.
"""
import argparse
from pathlib import Path
import numpy as np
from PIL import Image
from camera_contract import intrinsics
from metric_integrity import digest
from metric_artifacts import atomic_manifest


def load(path,image_hash,shape):
    before=digest(path)
    with np.load(path,allow_pickle=False) as data:
        if str(data['image_sha256'].item())!=image_hash:raise ValueError('RGB digest mismatch')
        if str(data['convention'].item())!='camera_z_m_aligned':raise ValueError('explicit aligned axial metric Z required')
        z=data['depth']; K=intrinsics(data['reference_intrinsics'])
        if z.shape!=shape or z.dtype.kind!='f':raise ValueError('depth grid mismatch')
        valid=np.isfinite(z)&(z>0)
        if 'valid' in data:
            mask=data['valid']
            if mask.shape!=shape or mask.dtype.kind!='b':raise ValueError('invalid support mask')
            valid &= mask
        if 'alpha' in data:
            alpha=data['alpha']
            if alpha.shape!=shape or not np.isfinite(alpha).all() or np.any((alpha<0)|(alpha>1)):raise ValueError('invalid alpha')
            valid &= alpha>.8
    if digest(path)!=before:raise ValueError('depth artifact changed during read')
    return z,valid,K,before


def compare(image,reference,candidates,*,reference_kind='prediction',jump=.08):
    if reference_kind not in ('prediction','declared_ground_truth') or not 0<jump<=.25:raise ValueError('invalid benchmark settings')
    if not candidates or any(not isinstance(k,str) or not k.strip() for k in candidates):raise ValueError('candidate labels required')
    image_hash=digest(image)
    with Image.open(image) as im:shape=(im.height,im.width)
    ref,ref_valid,K,ref_hash=load(reference,image_hash,shape);common=ref_valid.copy();coverage={};hashes={}
    for label,path in candidates.items():
        _,valid,k,h=load(path,image_hash,shape)
        if not np.allclose(k,K,rtol=1e-8,atol=1e-6):raise ValueError(f'{label}: incompatible camera')
        common &= valid; coverage[label]=int(valid.sum());hashes[label]=h
    n=int(common.sum())
    if n==0:raise ValueError('no common valid support')
    r=ref[common].astype(np.float64);lr=np.log(r);results={}
    # Compare exactly the same support for all candidates. Also report coverage.
    for label,path in candidates.items():
        z,_,k,h=load(path,image_hash,shape)
        if h!=hashes[label]:raise ValueError('candidate changed between passes')
        p=z[common].astype(np.float64);lp=np.log(p);err=lp-lr
        # All supported float32/64 values, but avoid nonfinite ratios/metrics.
        with np.errstate(over='ignore',invalid='ignore',divide='ignore'):
            absrel=float(np.mean(np.abs(p-r)/r));rmse=float(np.sqrt(np.mean(np.square(p-r))))
        if not np.isfinite([absrel,rmse]).all():raise ValueError('metric overflow; inspect depth range')
        # Edge comparisons at adjacent pixels, not a boundary-matching benchmark.
        tp=fp=fn=0
        for a,b in ((np.s_[:,:-1],np.s_[:,1:]),(np.s_[:-1,:],np.s_[1:,:])):
            ok=common[a]&common[b]
            e=np.abs(np.log(ref[a][ok].astype(np.float64))-np.log(ref[b][ok].astype(np.float64)))>jump
            f=np.abs(np.log(z[a][ok].astype(np.float64))-np.log(z[b][ok].astype(np.float64)))>jump
            tp+=int((e&f).sum());fp+=int((~e&f).sum());fn+=int((e&~f).sum())
        results[label]=dict(sha256=h,valid_pixels=coverage[label],valid_fraction=coverage[label]/ref.size,
            abs_relative_to_reference=absrel,rmse_m_to_reference=rmse,log_rmse_to_reference=float(np.sqrt(np.mean(err**2))),
            delta1_to_reference=float(np.mean(np.abs(err)<np.log(1.25))),median_log_ratio=float(np.median(err)),
            adjacent_jump_f1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None,adjacent_jump_counts=dict(tp=tp,fp=fp,fn=fn))
    if digest(image)!=image_hash or digest(reference)!=ref_hash:raise ValueError('reference or image changed during comparison')
    return dict(schema_version=1,reference_kind=reference_kind,independent_truth_verified=False,
        no_scale_fit=True,image_sha256=image_hash,reference_sha256=ref_hash,reference_intrinsics=K.tolist(),grid_hw=list(shape),
        reference_valid_pixels=int(ref_valid.sum()),common_pixels=n,common_fraction=n/ref.size,jump_log_threshold=jump,results=results)


def pack(image,source,output,focal):
    """Explicit declaration for external maps already on the RGB camera grid."""
    image_hash=digest(image);source_hash=digest(source)
    with Image.open(image) as im:shape=(im.height,im.width)
    K=intrinsics(focal,shape);extras={}
    if Path(source).suffix.lower()=='.npy':z=np.load(source,allow_pickle=False)
    else:
        with np.load(source,allow_pickle=False) as d:
            z=d['depth']
            if 'image_sha256' in d and str(d['image_sha256'].item())!=image_hash:raise ValueError('existing RGB digest mismatch')
            if 'reference_intrinsics' in d and not np.allclose(intrinsics(d['reference_intrinsics']),K,rtol=1e-8,atol=1e-6):raise ValueError('existing camera mismatch')
            if 'convention' in d and str(d['convention'].item())!='camera_z_m_aligned':raise ValueError('existing convention incompatible; convert explicitly')
            for key in ('focallength_px','focal_length_px'):
                if key in d and not np.isclose(float(d[key].item()),focal,rtol=1e-6,atol=1e-3):raise ValueError('existing focal mismatch')
            for key in ('valid','alpha'):
                if key in d:extras[key]=d[key]
    if z.shape!=shape or z.dtype.kind!='f':raise ValueError('depth grid mismatch: no automatic resize/conversion')
    if 'valid' in extras and (extras['valid'].shape!=shape or extras['valid'].dtype.kind!='b'):raise ValueError('invalid support mask')
    if 'alpha' in extras and (extras['alpha'].shape!=shape or not np.isfinite(extras['alpha']).all() or np.any((extras['alpha']<0)|(extras['alpha']>1))):raise ValueError('invalid alpha')
    if digest(image)!=image_hash or digest(source)!=source_hash:raise ValueError('source changed during packing')
    output=Path(output)
    if output.suffix.lower()!='.npz' or output.exists():raise ValueError('new .npz output required')
    np.savez_compressed(output,depth=z,image_sha256=image_hash,reference_intrinsics=K,convention='camera_z_m_aligned',alignment_status='user_declared_not_verified',source_sha256=source_hash,**extras)


def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    q=sub.add_parser('pack');q.add_argument('image',type=Path);q.add_argument('source',type=Path);q.add_argument('output',type=Path);q.add_argument('--focal-px',type=float,required=True)
    q=sub.add_parser('compare');q.add_argument('image',type=Path);q.add_argument('reference',type=Path);q.add_argument('output',type=Path);q.add_argument('--candidate',action='append',required=True,metavar='LABEL=PATH');q.add_argument('--reference-kind',choices=['prediction','declared_ground_truth'],default='prediction')
    a=p.parse_args()
    if a.command=='pack':pack(a.image,a.source,a.output,a.focal_px);return
    candidates={}
    for v in a.candidate:
        label,sep,path=v.partition('=')
        if not sep or not label.strip() or not path or label in candidates:raise ValueError('unique LABEL=PATH required')
        candidates[label]=Path(path)
    if a.output.exists():raise ValueError('new report output required')
    atomic_manifest(a.output,compare(a.image,a.reference,candidates,reference_kind=a.reference_kind))


if __name__=='__main__':main()
