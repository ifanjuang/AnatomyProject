"""Bounded, scale-binned Gaussian neighborhood diagnostics on PyTorch.

The pooled Mahalanobis test is a proximity criterion, not proof of surface
membership. No geometry is modified. Incomplete searches are explicitly marked.
"""
import math
import torch
from adaptive_confidence import _rotation


def _hash(c):
    return (c[...,0]*73856093) ^ (c[...,1]*19349663) ^ (c[...,2]*83492791)


@torch.no_grad()
def select_queries(visible, residual, *, limit=4096, complexity=None):
    """Share diagnostic budget between total residual and residual per mass."""
    if type(limit) is not int or limit<1 or visible.ndim!=1 or residual.shape!=visible.shape:
        raise ValueError('invalid query selection')
    ids=torch.where(torch.isfinite(visible)&torch.isfinite(residual)&(visible>0)&(residual>=0))[0]
    if complexity is not None:
        if complexity.shape!=visible.shape or complexity.device!=visible.device:raise ValueError('invalid complexity')
    if len(ids)<=limit:return ids
    if complexity is not None and limit>=3:
        # Reserve a third for geometry, independent of photometric residual.
        geom=ids[torch.isfinite(complexity[ids])&(complexity[ids]>0)]
        g=geom[torch.argsort(complexity[geom],descending=True,stable=True)[:limit//3]]
        chosen=torch.zeros_like(visible,dtype=torch.bool);chosen[g]=True
        other=ids[~chosen[ids]]
        a=other[torch.argsort(residual[other],descending=True,stable=True)[:(limit-len(g)+1)//2]]
        chosen[a]=True
        b=other[torch.argsort(residual[other]/visible[other].clamp_min(1e-6),descending=True,stable=True)]
        b=b[~chosen[b]][:limit-len(g)-len(a)]
        return torch.cat((g,a,b)).sort().values
    a=ids[torch.argsort(residual[ids],descending=True,stable=True)[:(limit+1)//2]]
    # Avoid ranking vanishing contributions by numerical noise.
    b=ids[torch.argsort(residual[ids]/visible[ids].clamp_min(1e-6),descending=True,stable=True)]
    chosen=torch.zeros_like(visible,dtype=torch.bool);chosen[a]=True
    b=b[~chosen[b]][:limit-len(a)]
    return torch.cat((a,b)).sort().values


@torch.no_grad()
def neighborhood_evidence(means, scales, quats, queries, *, normals=None,
                          radius=3., max_candidates=4096, batch=64, normal_angle=30., normal_sources=None, weights=None):
    """Scale-binned sparse hash grids; exact pooled-distance filter after search.

    Per-query budget counts broad-phase candidates (including hash collisions).
    No top-K truncation before the exact test. An exceeded budget or unstable
    solve makes all summary values for that query unknown (-1/NaN).
    Normal compatibility is unsigned and deliberately separate from overlap.
    """
    n=len(means);dev=means.device;dtype=means.dtype
    if dtype not in (torch.float32,torch.float64) or means.shape!=(n,3) or scales.shape!=(n,3) or quats.shape!=(n,4):raise ValueError('invalid geometry')
    if any(v.device!=dev or v.dtype!=dtype for v in (scales,quats)):raise ValueError('device/precision mismatch')
    if queries.ndim!=1 or queries.dtype!=torch.long or queries.device!=dev or bool(((queries<0)|(queries>=n)).any()) or len(torch.unique(queries))!=len(queries):raise ValueError('invalid queries')
    if type(max_candidates) is not int or not 1<=max_candidates<=65536 or type(batch) is not int or not 1<=batch<=256 or not math.isfinite(radius) or not 0<radius<=10 or not 0<normal_angle<90:raise ValueError('invalid search settings')
    if batch*max_candidates>524288:raise ValueError('pair batch exceeds memory bound')
    sources={} if normal_sources is None else dict(normal_sources)
    if set(sources)-{'depth','external'}:raise ValueError('unsupported normal source')
    if normals is not None:sources['gs']=normals
    if any(v.shape!=(n,3) or v.device!=dev or v.dtype!=dtype for v in sources.values()):raise ValueError('invalid normals')
    if weights is not None and (weights.shape!=(n,) or weights.device!=dev or weights.dtype!=dtype or not bool(torch.isfinite(weights).all()) or not bool(((weights>=0)&(weights<=1)).all())):raise ValueError('invalid neighborhood weights')
    weighted={key:means.new_zeros(n) for key in ('gs','depth','external')}
    valid=torch.isfinite(means).all(1)&torch.isfinite(scales).all(1)&(scales>0).all(1)&torch.isfinite(quats).all(1)&((quats.norm(dim=1)-1).abs()<1e-4)
    asked=torch.zeros(n,device=dev,dtype=torch.bool);asked[queries]=True
    complete=asked&valid
    # Invalid geometry cannot be silently omitted from a complete search.
    if not bool(valid.all()):complete.zero_()
    count=torch.zeros(n,device=dev,dtype=torch.long);broad=count.clone()
    min_q=means.new_full((n,),float('inf'))
    summaries={key:(count.clone(),count.clone(),means.new_zeros(n)) for key in ('gs','depth','external')}
    relations={key:(count.clone(),count.clone()) for key in ('gs','depth','external')}
    def out():
        result=dict(neighborhood_queried=asked,neighborhood_complete=complete,
            neighborhood_overlap_count=torch.where(complete,count,-1),
            neighborhood_broad_count=torch.where(asked,broad,-1),
            neighborhood_min_pooled_distance=torch.where(complete&torch.isfinite(min_q),min_q.sqrt(),float('nan')))
        for key,(observed,compatible,separation) in summaries.items():
            prefix='neighborhood_' if key=='gs' else 'neighborhood_'+key+'_'
            result[prefix+'normal_observed_count']=torch.where(complete,observed,-1)
            result[prefix+'normal_compatible_count']=torch.where(complete,compatible,-1)
            result[prefix+'mean_normal_separation']=torch.where(complete&(compatible>0),separation/compatible.clamp_min(1),float('nan'))
            same,separate=relations[key]
            result[prefix+'tangent_compatible_count']=torch.where(complete,same,-1)
            result[prefix+'parallel_separated_count']=torch.where(complete,separate,-1)
            if weights is not None:result[prefix+'tangent_weight']=torch.where(complete,weighted[key],float('nan'))
        return result
    if not len(queries) or not bool(complete.any()):return out()
    s=scales.amax(1);bins=s.double().log2().floor().long()
    # Normal-map channels stay separate from the covariance-axis cue. Unknown
    # normals never count as a disagreement or a compatible observation.
    normalized={}
    for key,v in sources.items():
        length=v.norm(dim=1);ok=torch.isfinite(v).all(1)&torch.isfinite(length)&(length>1e-6)
        normalized[key]=(torch.where(ok[:,None],v/length.clamp_min(1e-6)[:,None],0.),ok)
    offsets=torch.cartesian_prod(*(torch.arange(-1,2,device=dev) for _ in range(3)))
    # FP64 indexing avoids missed cells due to FP32 division near boundaries.
    origin=means[0].double();p=means.double()-origin
    groups=[torch.where(bins==b)[0] for b in torch.unique(bins).tolist()]
    for qb in torch.unique(bins[queries]).tolist():
        qi=queries[bins[queries]==qb]
        for target in groups:
            width=radius*math.hypot(float(s[qi].max()),float(s[target].max()))*1.001
            # Bound integer cell coordinates. Extremely disparate scales are
            # reported incomplete rather than risking overflow or missed pairs.
            if not math.isfinite(width) or width<=0:complete[qi]=False;continue
            tc=p[target]/width;qc=p[qi]/width
            if bool((tc.abs()>2**40).any() or (qc.abs()>2**40).any()):complete[qi]=False;continue
            tc=tc.floor().long();qc=qc.floor().long()
            keys,order=torch.sort(_hash(tc));target=target[order];tc=tc[order]
            for start in range(0,len(qi),batch):
                ids=qi[start:start+batch];cells=qc[start:start+batch,None,:]+offsets
                h=_hash(cells).contiguous();lo=torch.searchsorted(keys,h);hi=torch.searchsorted(keys,h,right=True)
                sizes=hi-lo;total=sizes.sum(1);broad[ids]+=total
                ok=complete[ids]&(broad[ids]<=max_candidates)
                complete[ids]=ok
                sizes=torch.where(ok[:,None],sizes,0).flatten();ends=sizes.cumsum(0);num=int(ends[-1])
                if not num:continue
                linear=torch.arange(num,device=dev);slot=torch.searchsorted(ends,linear,right=True)
                ix=lo.flatten()[slot]+linear-(ends-sizes)[slot]
                a=ids[slot//27];b=target[ix]
                keep=(a!=b)&(tc[ix]==cells.reshape(-1,3)[slot]).all(1)
                a,b=a[keep],b[keep]
                if not len(a):continue
                # FP64 only for bounded narrow-phase pairs, not all scene
                # covariance matrices. Normalize scale and rotation before
                # Cholesky; refuse extreme conditioning instead of inventing
                # regularization that changes the overlap criterion.
                scale=torch.maximum(s[a],s[b]).double()
                sa=scales[a].double()/scale[:,None];sb=scales[b].double()/scale[:,None]
                qa=quats[a].double();qb_=quats[b].double()
                ra=_rotation(qa/qa.norm(dim=1,keepdim=True))*sa[:,None,:]
                rb=_rotation(qb_/qb_.norm(dim=1,keepdim=True))*sb[:,None,:]
                C=ra@ra.transpose(1,2)+rb@rb.transpose(1,2);d=(means[b].double()-means[a].double())/scale[:,None]
                L,info=torch.linalg.cholesky_ex(C,check_errors=False)
                # Conservative lower bound on pooled covariance eigenvalue.
                lower=sa.amin(1).square()+sb.amin(1).square()
                good=(info==0)&(lower>1e-12)&torch.isfinite(L).all((1,2))&torch.isfinite(d).all(1)
                safe=torch.where(good[:,None,None],L,torch.eye(3,device=dev,dtype=torch.float64))
                y=torch.linalg.solve_triangular(safe,d[:,:,None],upper=False).squeeze(-1);q=y.square().sum(1)
                good=good&torch.isfinite(q)
                complete[a[~good]]=False
                keep=good&(q<=radius**2);a,b,q=a[keep],b[keep],q[keep]
                pooled=C[keep];pair_scale=scale[keep]
                count.scatter_add_(0,a,torch.ones_like(a));min_q.scatter_reduce_(0,a,q.to(dtype),reduce='amin',include_self=True)
                for key,(normal,normal_ok) in normalized.items():
                    observed,compatible,separation=summaries[key]
                    both=normal_ok[a]&normal_ok[b];observed.scatter_add_(0,a,both.long())
                    agree=both&((normal[a]*normal[b]).sum(1).abs()>=math.cos(math.radians(normal_angle)))
                    aa,bb=a[agree],b[agree];compatible.scatter_add_(0,aa,torch.ones_like(aa))
                    # Symmetric absolute normal separation in metres; not a
                    # surface classifier (parallel layers can agree in angle).
                    delta=means[bb]-means[aa]
                    sep=.5*((delta*normal[aa]).sum(1).abs()+(delta*normal[bb]).sum(1).abs())
                    separation.scatter_add_(0,aa,sep)
                    # Symmetric tangent-plane offset relative to the pooled
                    # normal thickness. Conservative proxy, not layer IDs.
                    va,vb=normal[aa].double(),normal[bb].double()
                    c=pooled[agree]
                    def sigma(v):
                        return (v[:,None,:]@c@v[:,:,None]).reshape(-1).clamp_min(1e-24).sqrt()
                    dd=(means[bb].double()-means[aa].double())/pair_scale[agree,None]
                    offset=torch.maximum((dd*va).sum(1).abs()/sigma(va),(dd*vb).sum(1).abs()/sigma(vb))
                    same,separate=relations[key]
                    same.scatter_add_(0,aa,(offset<=1.).long())
                    if weights is not None:weighted[key].scatter_add_(0,aa,weights[bb]*torch.exp(-.5*q[agree].to(dtype))*(offset<=1.).to(dtype))
                    separate.scatter_add_(0,aa,(offset>2.).long())
    return out()
