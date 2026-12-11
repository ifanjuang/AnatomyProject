"""Transactional progressive Gaussian fusion for validated synthetic views.

Safety properties:
- the real/base PLY is never modified;
- base vertices are copied first and verified value-identical after export;
- candidate Gaussians must pass subject-footprint, clip, DP2-depth, global RoMa and
  metric pose-scale gates;
- points contradicting observed anchor free space are always rejected;
- locally supported additions go to master.ply, unsupported novel surfaces go to a
  separate hypothesis.ply (optional), never silently into the master;
- provenance is a sidecar, so the Gaussian PLY schema stays compatible with LichtFeld.

Candidate PLYs are expected to be Direct-GS degree-zero files. The base may carry higher SH;
missing candidate fields are zero-filled in the base schema.
"""
from __future__ import annotations
import argparse,json,math,os,tempfile
from dataclasses import dataclass
from pathlib import Path
import numpy as np
from PIL import Image
from ply_audit import read_vertices,columns,audit,REQUIRED
from advanced_gaussians import footprint_allowed
from fusion import classify

TYPE_TO_PLY={('i',1):'char',('u',1):'uchar',('i',2):'short',('u',2):'ushort',('i',4):'int',('u',4):'uint',('f',4):'float',('f',8):'double'}
XYZ=('x','y','z');Q=('rot_0','rot_1','rot_2','rot_3');S=('scale_0','scale_1','scale_2')


def _depth(path,metric_scale=1.0):
    metric_scale=float(metric_scale)
    if not math.isfinite(metric_scale) or metric_scale<=0:raise ValueError('invalid metric scale')
    with np.load(path) as f:d=np.asarray(f['depth'],np.float32)*metric_scale;focal=float(f['focallength_px'])
    if d.ndim!=2 or not math.isfinite(focal) or focal<=0:raise ValueError(f'invalid depth {path}')
    return d,focal

def _mask(path,shape):
    with Image.open(path) as im:m=np.asarray(im.convert('L'))>=128
    h,w=shape
    if m.shape!=(h,w):m=np.asarray(Image.fromarray(m.astype(np.uint8)*255).resize((w,h),Image.Resampling.NEAREST))>=128
    return m

def _map(path,shape,key='candidate_confidence'):
    with np.load(path) as f:m=np.asarray(f[key],np.float32)
    h,w=shape
    if m.shape!=(h,w):m=np.asarray(Image.fromarray(np.clip(m,0,1),mode='F').resize((w,h),Image.Resampling.BILINEAR),np.float32)
    return np.clip(m,0,1)

def _project(p,f,shape):
    h,w=shape;z=p[:,2];safe=np.where(z>0,z,1.);u=np.rint(p[:,0]*f/safe+(w-1)/2).astype(np.int64);v=np.rint(p[:,1]*f/safe+(h-1)/2).astype(np.int64);inside=np.isfinite(p).all(1)&(z>0)&(u>=0)&(u<w)&(v>=0)&(v<h);return u,v,inside

def _quat_from_R(R):
    R=np.asarray(R,float);tr=np.trace(R)
    if tr>0:
        s=math.sqrt(tr+1)*2;q=np.array([.25*s,(R[2,1]-R[1,2])/s,(R[0,2]-R[2,0])/s,(R[1,0]-R[0,1])/s])
    else:
        i=int(np.argmax(np.diag(R)))
        if i==0:
            s=math.sqrt(max(1+R[0,0]-R[1,1]-R[2,2],0))*2;q=np.array([(R[2,1]-R[1,2])/s,.25*s,(R[0,1]+R[1,0])/s,(R[0,2]+R[2,0])/s])
        elif i==1:
            s=math.sqrt(max(1+R[1,1]-R[0,0]-R[2,2],0))*2;q=np.array([(R[0,2]-R[2,0])/s,(R[0,1]+R[1,0])/s,.25*s,(R[1,2]+R[2,1])/s])
        else:
            s=math.sqrt(max(1+R[2,2]-R[0,0]-R[1,1],0))*2;q=np.array([(R[1,0]-R[0,1])/s,(R[0,2]+R[2,0])/s,(R[1,2]+R[2,1])/s,.25*s])
    return q/np.linalg.norm(q)

def _qmul(a,b):
    a=np.asarray(a,float);b=np.asarray(b,float);aw=a[...,0];av=a[...,1:];bw=b[...,0];bv=b[...,1:]
    return np.concatenate(((aw*bw-np.sum(av*bv,axis=-1))[...,None],aw[...,None]*bv+bw[...,None]*av+np.cross(av,bv)),axis=-1)

def _header(dtype,count):
    lines=['ply','format binary_little_endian 1.0',f'element vertex {count}']
    for name in dtype.names:
        dt=dtype.fields[name][0];kind=TYPE_TO_PLY.get((dt.kind,dt.itemsize))
        if kind is None:raise ValueError(f'unsupported PLY dtype {dt} for {name}')
        lines.append(f'property {kind} {name}')
    return ('\n'.join(lines)+'\nend_header\n').encode('ascii')

def _sigmoid(x):return 1/(1+np.exp(-np.clip(x,-30,30)))
def _logit(a):a=np.clip(a,1e-4,1-1e-4);return np.log(a)-np.log1p(-a)

@dataclass
class Plan:
    source:dict
    vertices:object
    keep_master:np.ndarray
    keep_hyp:np.ndarray
    confidence:np.ndarray
    R:np.ndarray
    t:np.ndarray
    report:dict


def plan_candidate(c,anchor_depth,anchor_focal,anchor_subject,near,far,min_local):
    roma=json.loads(Path(c['roma_report']).read_text());pose=json.loads(Path(c['pose_scale']).read_text())
    if not roma.get('accepted'):return None,{'view_id':c.get('view_id'),'status':'rejected','reason':'roma_rejected'}
    if not pose.get('accepted'):return None,{'view_id':c.get('view_id'),'status':'rejected','reason':'metric_pose_rejected'}
    v,hdr=read_vertices(c['ply'])
    if hdr['format']!='binary_little_endian' or hdr['elements']!=['vertex']:raise ValueError('candidate PLY must be binary little-endian vertex-only')
    if any(n.startswith('f_rest_') for n in (v.dtype.names or ())):raise ValueError('candidate synthetic PLY must be Direct-GS degree-zero')
    if any(n not in v.dtype.names for n in REQUIRED):raise ValueError('candidate missing Gaussian fields')
    candidate_scale=float(c.get('metric_scale',1.0));d,f=_depth(c['depth_npz'],candidate_scale);subject=_mask(c['subject_mask'],d.shape);local=_map(c['roma_dense'],d.shape)
    p=columns(v,XYZ);sc=np.exp(columns(v,S));radius=3*sc.max(1)
    allowed=subject & np.isfinite(d)&(d>0)&(d>=near)
    if far:allowed &= d<=far
    footprint=footprint_allowed(p,radius,f,allowed,near,far)
    u,wv,inside=_project(p,f,d.shape);center=np.zeros(len(v),bool);obs=np.zeros(len(v),np.float32)
    ids=np.flatnonzero(inside);obs[ids]=d[wv[ids],u[ids]];center[ids]=allowed[wv[ids],u[ids]] & (np.abs(p[ids,2]-obs[ids])<=np.maximum(.01,.05*obs[ids]))
    candidate_ok=footprint&center
    lc=np.zeros(len(v),np.float32);lc[ids]=local[wv[ids],u[ids]]
    R=np.asarray(pose['anchor_from_candidate_R'],float);t=np.asarray(pose['anchor_from_candidate_t_m'],float)
    if R.shape!=(3,3) or t.shape!=(3,) or not np.isfinite(R).all() or not np.isfinite(t).all():raise ValueError('invalid metric candidate transform')
    pa=p@R.T+t
    status=classify(pa,anchor_depth,anchor_focal,np.eye(4),relative_tolerance=.03,absolute_tolerance=.01)
    au,av,ain=_project(pa,anchor_focal,anchor_depth.shape)
    anchor_fp=footprint_allowed(pa,radius,anchor_focal,anchor_subject & np.isfinite(anchor_depth)&(anchor_depth>0),near,far)
    anchor_gate=(~ain)|anchor_fp
    novel=(status==0)|(status==2)
    admit=candidate_ok&anchor_gate&novel
    supported=admit&(lc>=min_local)
    hypothesis=admit&~supported
    pose_support=float(pose.get('reprojection_inlier_ratio',pose.get('vggt_global_support',0)))
    global_conf=float(np.clip(math.sqrt(max(0,float(roma.get('inlier_ratio',0)))*max(0,pose_support)*max(0,float(pose.get('candidate_depth_consistency_ratio',0)))),0,1))
    conf=np.where(supported,global_conf*np.maximum(lc,min_local),global_conf*.35).astype(np.float32)
    report={'view_id':c.get('view_id'),'status':'planned','input_vertices':len(v),'candidate_subject_clip':int(candidate_ok.sum()),'contradictions':int((candidate_ok&(status==3)).sum()),'consistent_duplicates_skipped':int((candidate_ok&(status==1)).sum()),'master_additions':int(supported.sum()),'hypothesis_additions':int(hypothesis.sum()),'global_confidence':global_conf,'candidate_metric_scale':candidate_scale}
    return Plan(c,v,supported,hypothesis,conf,R,t,report),report


def _write_candidate_records(f,plan,mask,target_dtype,hypothesis=False,chunk=65536):
    src=plan.vertices;ids=np.flatnonzero(mask);qR=_quat_from_R(plan.R);written=0
    for start in range(0,len(ids),chunk):
        ix=ids[start:start+chunk];a=src[ix];out=np.zeros(len(ix),dtype=target_dtype)
        for name in target_dtype.names:
            if name in a.dtype.names:out[name]=a[name]
        p=columns(a,XYZ)@plan.R.T+plan.t
        for j,k in enumerate(XYZ):out[k]=p[:,j]
        q=columns(a,Q);q/=np.maximum(np.linalg.norm(q,axis=1,keepdims=True),1e-12);qr=np.broadcast_to(qR,q.shape);qn=_qmul(qr,q);qn/=np.maximum(np.linalg.norm(qn,axis=1,keepdims=True),1e-12)
        for j,k in enumerate(Q):out[k]=qn[:,j]
        if all(n in target_dtype.names for n in ('nx','ny','nz')) and all(n in a.dtype.names for n in ('nx','ny','nz')):
            n=columns(a,('nx','ny','nz'))@plan.R.T
            for j,k in enumerate(('nx','ny','nz')):out[k]=n[:,j]
        alpha=_sigmoid(np.asarray(a['opacity'],np.float32));weight=np.sqrt(np.clip(plan.confidence[ix],0,1));
        if hypothesis:weight*=.6
        out['opacity']=_logit(alpha*weight)
        out.tofile(f);written+=len(ix)
    return written


def _write_master(path,base,plans,total):
    path=Path(path);tmp=path.with_suffix(path.suffix+'.partial');
    if tmp.exists():tmp.unlink()
    try:
        header=_header(base.dtype,total)
        with tmp.open('wb') as f:
            f.write(header)
            for i in range(0,len(base),65536):np.asarray(base[i:i+65536]).tofile(f)
            for p in plans:_write_candidate_records(f,p,p.keep_master,base.dtype,False)
        if audit(tmp)['status']!='passed':raise ValueError('master PLY audit failed')
        # Validate the fixed-record binary output without mapping the temporary file.
        with tmp.open('rb') as f:
            if f.read(len(header))!=header:raise ValueError('master PLY header mismatch')
            if os.fstat(f.fileno()).st_size!=len(header)+total*base.dtype.itemsize:raise ValueError('master vertex count mismatch')
            for i in range(0,len(base),65536):
                a=np.asarray(base[i:i+65536])
                raw=f.read(len(a)*base.dtype.itemsize)
                if len(raw)!=len(a)*base.dtype.itemsize:raise ValueError('short master prefix')
                b=np.frombuffer(raw,dtype=base.dtype)
                for n in base.dtype.names:
                    if not np.array_equal(a[n],b[n]):raise ValueError(f'base lock changed field {n}')
        os.replace(tmp,path)
    finally:tmp.unlink(missing_ok=True)


def _write_hyp(path,base_dtype,plans,total):
    if total==0:return None
    path=Path(path);tmp=path.with_suffix(path.suffix+'.partial')
    try:
        with tmp.open('wb') as f:
            f.write(_header(base_dtype,total))
            for p in plans:_write_candidate_records(f,p,p.keep_hyp,base_dtype,True)
        if audit(tmp)['status']!='passed':raise ValueError('hypothesis PLY audit failed')
        os.replace(tmp,path);return path
    finally:tmp.unlink(missing_ok=True)


def run(manifest_path,output_dir,min_local=.35,allow_hypothesis=True):
    m=json.loads(Path(manifest_path).read_text());out=Path(output_dir);out.mkdir(parents=True,exist_ok=False)
    base,header=read_vertices(m['base_ply'])
    if header['format']!='binary_little_endian' or header['elements']!=['vertex']:raise ValueError('base PLY must be binary little-endian vertex-only')
    if any(n not in base.dtype.names for n in REQUIRED):raise ValueError('base PLY missing Gaussian fields')
    anchor_scale=float(m.get('anchor_metric_scale',1.0));anchor_depth,anchor_focal=_depth(m['anchor_depth_npz'],anchor_scale);anchor_subject=_mask(m['anchor_subject_mask'],anchor_depth.shape)
    near=float(m.get('near') or 0);far=float(m.get('far') or 0)
    if near<0 or far<0 or (far and near>=far):raise ValueError('invalid clip')
    plans=[];reports=[]
    for c in m.get('candidates',[]):
        p,r=plan_candidate(c,anchor_depth,anchor_focal,anchor_subject,near,far,min_local);reports.append(r)
        if p is not None:plans.append(p)
    master_add=sum(int(p.keep_master.sum()) for p in plans);hyp_add=sum(int(p.keep_hyp.sum()) for p in plans) if allow_hypothesis else 0
    master=out/'master.ply';_write_master(master,base,plans,len(base)+master_add)
    hyp=_write_hyp(out/'hypothesis.ply',base.dtype,plans,hyp_add) if allow_hypothesis else None
    provenance={'base_ply':str(Path(m['base_ply']).resolve()),'base_vertices':len(base),'base_locked':True,'master':str(master),'master_vertices':len(base)+master_add,'hypothesis':str(hyp) if hyp else None,'hypothesis_vertices':hyp_add,'candidates':reports,'min_local_confidence':min_local,'clip':[near,far],'subject_required':True,'anchor_metric_scale':anchor_scale,'geometry_policy':'base immutable; contradictions rejected; consistent duplicates skipped; unsupported novel surfaces separated'}
    (out/'provenance.json').write_text(json.dumps(provenance,indent=2,allow_nan=False),encoding='utf-8')
    return provenance

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('manifest');p.add_argument('output');p.add_argument('--min-local',type=float,default=.35);p.add_argument('--no-hypothesis',action='store_true');a=p.parse_args(argv);r=run(a.manifest,a.output,a.min_local,not a.no_hypothesis);print(json.dumps(r,indent=2));return 0
if __name__=='__main__':raise SystemExit(main())
