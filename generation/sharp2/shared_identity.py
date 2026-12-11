"""Opt-in multi-photo MHR identity hypotheses, not a reconstruction or a fit.

Uses the reviewed SAM3DB export convention only. Select an *existing* coherent
shape/scale pair as a diagnostic initialization; poses and expressions stay
per-view. Optional exact model replay is a convention gate, not independent
anatomical validation. No changes to the monocular pipeline or any PLY.
"""
import argparse
import json
from pathlib import Path
import re
import numpy as np
from metric_integrity import digest
from sam3d_body_export import REVISION

MODEL_KEYS = ('source_revision', 'checkpoint_sha256', 'mhr_sha256', 'config_sha256', 'inference_type')
SHAPE, SCALE, MODEL, EXPR = 45, 28, 204, 72
SCALE_TAIL = 68
MAX_VIEWS = 32


def _scalar(a, key):
    x = a[key]
    if np.asarray(x).ndim != 0:
        raise ValueError(f'expected scalar {key}')
    return str(x.item())


def _vector(a, key, n):
    x = np.asarray(a[key])
    if x.dtype.kind != 'f' or x.shape != (n,) or not np.isfinite(x).all():
        raise ValueError(f'invalid {key}, expected {n} native coefficients')
    return x.astype(np.float64)


def read_view(view_id, raw, image, mask):
    paths = dict(raw=Path(raw), image=Path(image), mask=Path(mask))
    hashes = {k:digest(v) for k,v in paths.items()}
    with np.load(paths['raw'], allow_pickle=False) as a:
        if _scalar(a, 'schema') != 'sharp2.mhr_evidence/1' or _scalar(a, 'source_revision') != REVISION:
            raise ValueError('unsupported SAM3DB export revision')
        if any(_scalar(a,k+'_sha256') != hashes[k] for k in ('image','mask')):
            raise ValueError('source image/mask digest mismatch')
        meta = {k:_scalar(a,k) for k in MODEL_KEYS}
        if any(not re.fullmatch('[0-9a-f]{64}',meta[k]) for k in MODEL_KEYS[1:4]) or meta['inference_type'] not in ('body','full'):
            raise ValueError('invalid model provenance')
        vertices = np.asarray(a['vertices'],dtype=np.float64)
        faces = np.asarray(a['faces'])
        if (vertices.ndim != 2 or vertices.shape[1:] != (3,) or not 3 <= len(vertices) <= 2_000_000 or
            not np.isfinite(vertices).all() or np.any(vertices[:,2]<=0) or faces.dtype.kind not in 'iu' or
            faces.ndim != 2 or faces.shape[1:] != (3,) or not len(faces) or faces.min()<0 or faces.max()>=len(vertices)):
            raise ValueError('invalid camera mesh')
        row = dict(id=view_id, hashes=hashes, paths=paths, meta=meta, vertices=vertices, faces=faces.copy(),
                   shape=_vector(a,'shape_params',SHAPE), scale=_vector(a,'scale_params',SCALE),
                   params=_vector(a,'mhr_model_params',MODEL), expression=_vector(a,'expr_params',EXPR),
                   camera_translation=_vector(a,'camera_translation',3))
    return row


def candidates(views, primary, holdout=()):
    """Medoid in uncalibrated coefficient space; not confidence or anatomy truth."""
    ids = [v['id'] for v in views]
    holdout = set(holdout)
    if not 2 <= len(ids) <= MAX_VIEWS or len(set(ids)) != len(ids) or primary not in ids or not holdout <= set(ids) or primary in holdout:
        raise ValueError('need 2..32 unique views, valid primary and held-out IDs')
    fit = [i for i,v in enumerate(views) if v['id'] not in holdout]
    if len(fit)<2:
        raise ValueError('multi-photo option needs at least two fitting views')
    first = views[0]
    if len({v['hashes']['image'] for v in views}) != len(views):
        raise ValueError('duplicate image is not independent evidence')
    for v in views:
        if v['meta'] != first['meta'] or v['vertices'].shape != first['vertices'].shape or not np.array_equal(v['faces'],first['faces']):
            raise ValueError('different model provenance or ordered topology')
    shape = np.stack([v['shape'] for v in views]); scale = np.stack([v['scale'] for v in views])
    ds = np.sqrt(np.mean((shape[:,None]-shape[None,:])**2,axis=-1))
    dc = np.sqrt(np.mean((scale[:,None]-scale[None,:])**2,axis=-1))
    # Equal weight to the two blocks after dimension normalization. Not a
    # calibrated metric: avoid averaging coefficients or automatic publication.
    d = np.hypot(ds,dc)
    if not np.isfinite(d).all(): raise ValueError('invalid coefficient distances')
    costs = {i:float(np.median(d[i,[j for j in fit if j!=i]])) for i in fit}
    p = ids.index(primary)
    best = min(fit,key=lambda i:(costs[i], i!=p, ids[i]))
    return dict(primary=primary, medoid=ids[best], fitting_views=[ids[i] for i in fit], heldout_views=sorted(holdout),
                shape_rms=ds.tolist(), scale_rms=dc.tolist(), medoid_cost={ids[i]:costs[i] for i in fit},
                distance_semantics='uncalibrated native coefficient RMS per block; median distance to other fitting views, not anatomical error',
                candidate=dict(shape=shape[best].tolist(),scale=scale[best].tolist(),native_scale_tail=views[best]['params'][-SCALE_TAIL:].tolist()),
                candidate_origin='one existing coherent model hypothesis; no geometry changed')


def replay(views, proposal, forward, *, max_error=1e-4):
    """forward(shape, native_model_params, expr) -> native MHR vertices in cm.
    Pinned SAM3DB flips Y/Z and divides by 100, then adds camera translation.
    Reject the entire experiment if any own-parameter replay fails. No fitting.
    """
    if not np.isfinite(max_error) or max_error<=0: raise ValueError('invalid replay tolerance')
    by_id={v['id']:v for v in views}
    def evaluate(v, identity):
        p=v['params'].copy(); p[-SCALE_TAIL:]=identity['params'][-SCALE_TAIL:]
        native=np.asarray(forward(identity['shape'].copy(),p,v['expression'].copy()),dtype=float)
        if native.shape!=v['vertices'].shape or not np.isfinite(native).all(): raise ValueError('invalid replay model output')
        xyz=native*np.array([.01,-.01,-.01])+v['camera_translation']
        if np.any(xyz[:,2]<=0): raise ValueError('replay crosses camera')
        e=np.linalg.norm(xyz-v['vertices'],axis=-1)
        return dict(rmse=float(np.sqrt(np.mean(e**2))),max=float(e.max()))
    own={v['id']:evaluate(v,v) for v in views}
    if any(v['max']>max_error for v in own.values()): raise ValueError('own-parameter MHR replay mismatch; no shared identity evaluation')
    return dict(own=own, primary={v['id']:evaluate(v,by_id[proposal['primary']]) for v in views},
                medoid={v['id']:evaluate(v,by_id[proposal['medoid']]) for v in views},
                semantics='fixed pose/camera discrepancy against monocular model predictions; not surface truth or a joint fit')


def run(subject_id, shape_session, primary, entries, output, *, holdout=(), model=None):
    if not subject_id.strip() or not shape_session.strip(): raise ValueError('explicit subject and shape session required')
    if not 2 <= len(entries) <= MAX_VIEWS: raise ValueError('multi-photo option requires 2..32 views')
    output=Path(output)
    if output.exists(): raise FileExistsError(output)
    views=[read_view(*entry) for entry in entries]
    proposal=candidates(views,primary,holdout)
    report=dict(schema='sharp2.shared_identity/1', status='diagnostic_only',subject_id=subject_id,shape_session=shape_session,
                source_ids=[v['id'] for v in views], model=views[0]['meta'], sources={v['id']:v['hashes'] for v in views},
                expression_nonzero={v['id']:bool(np.any(v['expression'])) for v in views},
                proposal=proposal, model_replay=None, metric_validated=False, anatomical_binding_qualified=False,
                independent_view_validated=False, geometry_published=False)
    if model is not None:
        model=Path(model)
        if digest(model)!=views[0]['meta']['mhr_sha256']: raise ValueError('wrong MHR model digest')
        import torch
        m=torch.jit.load(str(model),map_location='cpu').eval()
        def forward(s,p,e):
            with torch.inference_mode():
                out=m(*(torch.as_tensor(x,dtype=torch.float32)[None] for x in (s,p,e)))
            return out[0][0].detach().cpu().numpy()
        report['model_replay']=replay(views,proposal,forward)
        if digest(model)!=views[0]['meta']['mhr_sha256']: raise ValueError('model changed during replay')
    if any(digest(path)!=v['hashes'][k] for v in views for k,path in v['paths'].items()):
        raise ValueError('source changed during analysis')
    with output.open('x',encoding='utf-8') as f: json.dump(report,f,indent=2,allow_nan=False)
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--subject-id',required=True); p.add_argument('--shape-session',required=True)
    p.add_argument('--primary',required=True); p.add_argument('--view',action='append',nargs=4,required=True,metavar=('ID','MHR_NPZ','IMAGE','MASK'))
    p.add_argument('--holdout',action='append',default=[]); p.add_argument('--mhr-model',help='optional trusted exact TorchScript checkpoint, CPU replay')
    p.add_argument('--output',required=True); a=p.parse_args()
    run(a.subject_id,a.shape_session,a.primary,a.view,a.output,holdout=a.holdout,model=a.mhr_model)

if __name__=='__main__': main()
