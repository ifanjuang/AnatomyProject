"""Metric calibration from two pixels in a cached Z-depth map."""
import numpy as np

def point(depth, focal, xy):
    d=np.asarray(depth); h,w=d.shape
    x,y=map(float,xy)
    if not np.isfinite([x,y,focal]).all() or focal<=0 or not (0<=x<=w-1 and 0<=y<=h-1):
        raise ValueError('Invalid pixel or focal')
    u,v=int(round(x)),int(round(y)); z=float(d[v,u])
    if not np.isfinite(z) or z<=0: raise ValueError('Invalid depth at selected pixel')
    return np.array([(u-(w-1)/2)*z/focal,(v-(h-1)/2)*z/focal,z])

def calibrate(depth,focal,a,b,distance):
    if not np.isfinite(distance) or distance<=0: raise ValueError('Positive reference distance required')
    estimated=float(np.linalg.norm(point(depth,focal,a)-point(depth,focal,b)))
    if estimated<=1e-9: raise ValueError('Coincident points')
    return estimated,distance/estimated

if __name__=='__main__':
    import argparse,json
    p=argparse.ArgumentParser(); p.add_argument('depth_npz'); p.add_argument('--a',nargs=2,type=float,required=True); p.add_argument('--b',nargs=2,type=float,required=True); p.add_argument('--distance',type=float,required=True,help='Metres'); a=p.parse_args()
    with np.load(a.depth_npz) as f: estimated,scale=calibrate(f['depth'],float(f['focallength_px']),a.a,a.b,a.distance)
    print(json.dumps({'estimated_m':estimated,'reference_m':a.distance,'metric_scale':scale},indent=2))


def normalized_reference(a,b,distance):
    """Validate a reference defined in the upright/rectified image (0..1)."""
    a,b=np.asarray(a,dtype=float),np.asarray(b,dtype=float)
    if a.shape!=(2,) or b.shape!=(2,) or not np.isfinite([a,b]).all() or np.any(np.array([a,b])<0) or np.any(np.array([a,b])>1):
        raise ValueError('Calibration points must be normalized image coordinates in [0,1]')
    if not np.isfinite(distance) or distance<=0 or np.linalg.norm(a-b)<1e-9: raise ValueError('Invalid calibration reference')
    return dict(a=a.tolist(),b=b.tolist(),distance_m=float(distance))


def evaluate_reference(depth,focal,reference):
    ref=normalized_reference(reference['a'],reference['b'],reference['distance_m'])
    h,w=depth.shape
    a=np.asarray(ref['a'])*[w-1,h-1]; b=np.asarray(ref['b'])*[w-1,h-1]
    measured,scale=calibrate(depth,focal,a,b,ref['distance_m'])
    return dict(**ref,estimated_m=measured,metric_scale=scale,depth_size=[w,h],focal_px=float(focal))
