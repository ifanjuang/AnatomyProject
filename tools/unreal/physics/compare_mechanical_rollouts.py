"""Compare qualified mechanical trajectories, not render or collision quality."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
from nedo_case import load_case
from mesh_qualification import qualify_deformation

SCHEMAS = {"gs.xpbd_rollout.v1", "gs.nedo_rollout.v1", "gs.newton_rollout.v1"}


def digest(p):
    with open(p,"rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def read_rollout(case, case_hash, folder):
    folder=Path(folder)
    r=json.loads((folder/"report.json").read_text())
    path=folder/"mechanical_rollout.npz"
    if (r.get("schema") not in SCHEMAS or r.get("case_sha256")!=case_hash
            or r.get("rollout_sha256")!=digest(path) or r.get("contact") is not False
            or r.get("runtime_cache") is not False):
        raise ValueError("Incompatible or unverified rollout")
    with np.load(path,allow_pickle=False) as a:
        x,t,rgn,times=(a[k] for k in ("positions","tets","regions","times"))
    n=len(x)
    if (x.shape!=(n,len(case["rest"]),3) or n<1 or n>len(case["pin_targets"])
            or not np.isfinite(x).all()
            or not np.array_equal(t,case["tets"]) or not np.array_equal(rgn,case["regions"])
            or times.shape!=(n,) or not np.allclose(times,np.arange(n)*case["dt"],rtol=0,atol=1e-12)
            or not np.allclose(x[0],case["initial"],rtol=0,atol=1e-6)
            or r.get("steps")!=n-1 or r.get("requested_steps")!=len(case["pin_targets"])-1
            or r.get("dt")!=case["dt"]):
        raise ValueError("Rollout topology, time or initial state mismatch")
    # Recompute metrics from actual frames, rather than trusting accepted flags.
    pin_error=float(np.linalg.norm(x[:,case["pinned"]]-case["pin_targets"][:n],axis=-1).max())
    q=[qualify_deformation(case["rest"],y,t,rgn) for y in x]
    complete=(n==len(case["pin_targets"]))
    accepted=(complete and r.get("accepted") is True and pin_error<=1e-6
              and all(z["accepted"] for z in q))
    return x,dict(schema=r["schema"],accepted=accepted,complete=complete,
                  frames=n,max_pin_error_m=pin_error,
                  min_j=min(z["summary"]["min_j"] for z in q),
                  max_j=max(z["summary"]["max_j"] for z in q),
                  max_local_volume_error=max(z["summary"]["mean_absolute_local_volume_error"] for z in q),
                  max_stretch=max(z["summary"]["max_principal_stretch"] for z in q))


def compare(case_path,left,right):
    c=load_case(case_path)
    h=digest(case_path)
    a,qa=read_rollout(c,h,left)
    b,qb=read_rollout(c,h,right)
    n=min(len(a),len(b))
    free=~c["pinned"]
    err=np.linalg.norm(a[:n,free]-b[:n,free],axis=-1)
    return dict(schema="gs.mechanical_comparison.v1",case_sha256=h,
                left=qa,right=qb,shared_frames=n,
                both_qualified=qa["accepted"] and qb["accepted"],
                free_node_rms_difference_m=float(np.sqrt(np.mean(err**2))),
                free_node_max_difference_m=float(err.max()),
                last_shared_frame_rms_difference_m=float(np.sqrt(np.mean(err[-1]**2))),
                note="Trajectory difference is not ground-truth error; constitutive models and CPU/GPU timings are not equivalent.")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("case",type=Path)
    p.add_argument("left",type=Path)
    p.add_argument("right",type=Path)
    a=p.parse_args()
    print(json.dumps(compare(a.case,a.left,a.right),indent=2,allow_nan=False))
