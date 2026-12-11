"""Conservative native-neighbour continuity proxy, not a surface topology proof.

Only same-layer LHW grid neighbours with source-view evidence and overlapping
native 3D support are candidates. A native depth jump is a protected/unknown
boundary, never a request to bridge or fill it. Virtual projections use fixed
cameras for before/after, and report projected two-sigma gaps, not visible holes.
"""
import math
import torch
from adaptive_confidence import _rotation

LOG_JUMP=.08
# Steep relative to the native ray spacing: ambiguous, not proven occlusion.
AXIAL_TO_TRANSVERSE_MAX=1.
SUPPORT_SIGMA=2.
GAP_PX=.25
ANGLES=(0.,-15.,15.)
# Row i has at most a right and a down edge, never across native layers.
# A boundary is a protected depth-jump candidate, NOT a proved occlusion.
EDGE_CLASSES={0:'no_edge',1:'unobserved',2:'depth_boundary',3:'ambiguous_steep',4:'unsupported_native',5:'plausible_continuity'}


def _root(g, ids):
    return _rotation(g.quaternions[0,ids])*g.singular_values[0,ids,None,:]


def _extent(root, direction):
    return (root.transpose(-1,-2)@direction[...,None]).squeeze(-1).norm(dim=-1)


def _project(p, root, R, pivot, f):
    # Orbit around the source-view median visible depth, not a camera rotation
    # around its optical centre. Same pivot for baseline and candidate.
    v=(p-pivot)@R.T+pivot
    z=v[:,2]; valid=z>1e-6; safe=z.clamp_min(1e-6)
    uv=f*v[:,:2]/safe[:,None]
    J=p.new_zeros((len(p),2,3));J[:,0,0]=f/safe;J[:,1,1]=f/safe
    J[:,:,2]=-uv/safe[:,None]
    return uv,J@R@root,valid


def _gap(a,b,ar,br):
    d=b-a;dist=d.norm(dim=-1);u=d/dist.clamp_min(1e-12)[:,None]
    return dist-SUPPORT_SIGMA*(_extent(ar,u)+_extent(br,u)),dist


@torch.no_grad()
def audit(before,after,grid,f,hw,*,visible,chunk=32768,edge_maps=None):
    p=before.mean_vectors[0];q=after.mean_vectors[0];n=len(p)
    if len(grid)!=3 or any(type(x) is not int or x<1 for x in grid) or math.prod(grid)!=n or q.shape!=p.shape:
        raise ValueError('invalid native continuity grid')
    if visible.shape!=(n,) or visible.dtype!=torch.bool or visible.device!=p.device or not math.isfinite(f) or f<=0 or chunk<1:
        raise ValueError('invalid native continuity inputs')
    for g in (before,after):
        x,s,r=g.mean_vectors[0],g.singular_values[0],g.quaternions[0]
        if x.shape!=(n,3) or s.shape!=(n,3) or r.shape!=(n,4) or not bool(torch.isfinite(x).all()&torch.isfinite(s).all()&torch.isfinite(r).all()&(x[:,2]>0).all()&(s>0).all()&((r.norm(dim=1)-1).abs()<1e-4).all()):
            raise ValueError('invalid native continuity geometry')
    _,h,w=grid
    if edge_maps is not None:
        edge_maps.update(edge_class=torch.zeros((n,2),dtype=torch.uint8,device='cpu'),
            new_3d_gap=torch.zeros((n,2),dtype=torch.bool,device='cpu'),
            comparable_projected=torch.zeros((n,2,len(ANGLES)),dtype=torch.bool,device='cpu'),
            new_projected_gap=torch.zeros((n,2,len(ANGLES)),dtype=torch.bool,device='cpu'))
    def mark(key,ids,axis,value,view=None):
        if edge_maps is not None:
            index=(ids.cpu(),axis) if view is None else (ids.cpu(),axis,view)
            edge_maps[key][index]=value.cpu() if torch.is_tensor(value) else value
    counts=dict(grid_edges=0,unobserved_edges=0,depth_jump_boundaries=0,ambiguous_steep_edges=0,unsupported_native_edges=0,plausible_edges=0,new_3d_gap_edges=0)
    views={str(a):dict(comparable_edges=0,new_projected_gap_edges=0,max_gap_increase_px=0.) for a in ANGLES}
    if not bool(visible.any()):
        # Classify the existing grid edges as unknown, even when no rows are seen.
        for start in range(0,n,chunk):
            i=torch.arange(start,min(start+chunk,n),device=p.device);pix=i%(h*w)
            for axis,valid in enumerate((pix%w<w-1,pix//w<h-1)):
                rows=i[valid];counts['grid_edges']+=len(rows);counts['unobserved_edges']+=len(rows)
                mark('edge_class',rows,axis,1)
        return dict(status='no_visible_rows',counts=counts,views=views,edge_classes=EDGE_CLASSES,edge_axes=['right','down'],independent_view_validated=False)
    pivot=p.new_tensor([0.,0.,0.]);pivot[2]=p[visible,2].median()
    Rs=[]
    for a in ANGLES:
        c,s=math.cos(math.radians(a)),math.sin(math.radians(a))
        Rs.append(p.new_tensor([[c,0,s],[0,1,0],[-s,0,c]]))
    max_ratio=0.
    for start in range(0,n,chunk):
        i=torch.arange(start,min(start+chunk,n),device=p.device);pix=i%(h*w)
        for axis,(step,valid) in enumerate(((1,pix%w<w-1),(w,pix//w<h-1))):
            a=i[valid];b=a+step;counts['grid_edges']+=len(a)
            seen=visible[a]&visible[b];counts['unobserved_edges']+=int((~seen).sum());mark('edge_class',a[~seen],axis,1);a,b=a[seen],b[seen]
            jump=(p[a,2].log()-p[b,2].log()).abs()>LOG_JUMP
            counts['depth_jump_boundaries']+=int(jump.sum());mark('edge_class',a[jump],axis,2);a,b=a[~jump],b[~jump]
            # A small fractional depth jump can be a large discontinuity over
            # one pixel (e.g. nose/cheek at several metres). A steep continuous
            # surface can also pass this test: classify as unknown, not a hole.
            za,zb=p[a,2],p[b,2]
            ray_spacing=(p[a,:2]/za[:,None]-p[b,:2]/zb[:,None]).norm(dim=1)*torch.sqrt(za*zb)
            steep=(za-zb).abs()>AXIAL_TO_TRANSVERSE_MAX*ray_spacing.clamp_min(1e-8)
            counts['ambiguous_steep_edges']+=int(steep.sum());mark('edge_class',a[steep],axis,3);a,b=a[~steep],b[~steep]
            if not len(a):continue
            ar,br=_root(before,a),_root(before,b)
            gap,d=_gap(p[a],p[b],ar,br)
            # Native overlap along the connecting direction is only a necessary
            # proxy for continuity, not sufficient for physical connectivity.
            linked=(gap<=0)&(d>1e-8)
            counts['unsupported_native_edges']+=int((~linked).sum());mark('edge_class',a[~linked],axis,4);a,b=a[linked],b[linked];mark('edge_class',a,axis,5)
            if not len(a):continue
            ar,br=ar[linked],br[linked];d=d[linked];counts['plausible_edges']+=len(a)
            cr,dr=_root(after,a),_root(after,b)
            gap2,d2=_gap(q[a],q[b],cr,dr)
            counts['new_3d_gap_edges']+=int((gap2>.05*d).sum());mark('new_3d_gap',a,axis,gap2>.05*d)
            max_ratio=max(max_ratio,float((d2/d).max()))
            for view,(angle,R) in enumerate(zip(ANGLES,Rs)):
                u,ur,uv=_project(p[a],ar,R,pivot,f);v,vr,vv=_project(p[b],br,R,pivot,f)
                x,xr,xv=_project(q[a],cr,R,pivot,f);y,yr,yv=_project(q[b],dr,R,pivot,f)
                old,_=_gap(u,v,ur,vr);new,_=_gap(x,y,xr,yr)
                # Offscreen or behind-camera rows are unknown, not gaps.
                hh,ww=hw
                def onscreen(t):return (t[:,0].abs()<ww/2)&(t[:,1].abs()<hh/2)
                valid=uv&vv&xv&yv&onscreen(u)&onscreen(v)&onscreen(x)&onscreen(y)&(old<=0)
                entry=views[str(angle)];entry['comparable_edges']+=int(valid.sum())
                entry['new_projected_gap_edges']+=int((valid&(new>GAP_PX)).sum());mark('comparable_projected',a,axis,valid,view);mark('new_projected_gap',a,axis,valid&(new>GAP_PX),view)
                if bool(valid.any()):entry['max_gap_increase_px']=max(entry['max_gap_increase_px'],float((new[valid]-old[valid]).max()))
    return dict(status='diagnostic_only',counts=counts,views=views,max_neighbor_distance_ratio=max_ratio if counts['plausible_edges'] else None,
        thresholds=dict(native_log_jump=LOG_JUMP,axial_to_transverse_max=AXIAL_TO_TRANSVERSE_MAX,support_sigma=SUPPORT_SIGMA,new_projected_gap_px=GAP_PX),
        edge_classes=EDGE_CLASSES,edge_axes=['right','down'],independent_view_validated=False,role='same-layer neighbour proxy; no topology or visibility proof; no filling')
