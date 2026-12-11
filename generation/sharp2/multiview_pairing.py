"""Plan the minimum useful RoMa-Omega pair validations from VGGT-Omega geometry.

For few-view scenes we prefer a connected, matchable spanning tree plus one or two
redundant edges.  This creates a constraint cycle for optional BA without paying
for all O(N^2) dense matches.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np

from vggt_geometry import load_geometry, camera_centers, relative_camera, rotation_angle_deg


def _median_depth(depth: np.ndarray) -> float:
    d = np.asarray(depth, float)
    v = np.isfinite(d) & (d > 0)
    return float(np.median(d[v])) if v.any() else float("nan")


def _pair_metrics(g: dict, i: int, j: int, med_depths: list[float], centers: np.ndarray) -> dict:
    R, _ = relative_camera(g["extrinsics"][i], g["extrinsics"][j])
    rotation = rotation_angle_deg(R)
    baseline = float(np.linalg.norm(centers[j] - centers[i]))
    ds = [x for x in (med_depths[i], med_depths[j]) if math.isfinite(x) and x > 0]
    depth_scale = float(np.mean(ds)) if ds else float("nan")
    br = baseline / depth_scale if math.isfinite(depth_scale) and depth_scale > 0 else float("inf")
    # Matchability intentionally prefers overlap.  Parallax term prevents a tree
    # made entirely of numerically redundant views.
    matchability = math.exp(-((rotation / 70.0) ** 2)) * math.exp(-((br / 0.35) ** 2)) if math.isfinite(br) else 0.0
    parallax = max(np.clip(rotation / 18.0, 0, 1), np.clip((br - 0.002) / 0.04, 0, 1)) if math.isfinite(br) else 0.0
    score = float(matchability * (0.35 + 0.65 * parallax))
    difficulty = "precise_retry" if rotation > 45 or (math.isfinite(br) and br > 0.12) or score < 0.30 else "fast"
    return {"a_index": i, "b_index": j, "rotation_deg": float(rotation),
            "baseline_depth_ratio": float(br) if math.isfinite(br) else None,
            "matchability": float(matchability), "parallax_value": float(parallax),
            "pair_score": score, "recommended_setting": difficulty}


def _kruskal(n: int, pairs: list[dict]) -> list[dict]:
    parent = list(range(n))
    rank = [0] * n
    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]; x = parent[x]
        return x
    def union(a,b):
        ra,rb=find(a),find(b)
        if ra==rb:return False
        if rank[ra]<rank[rb]:ra,rb=rb,ra
        parent[rb]=ra
        if rank[ra]==rank[rb]:rank[ra]+=1
        return True
    out=[]
    for p in sorted(pairs,key=lambda x:(x["pair_score"],x["matchability"],-x["rotation_deg"]),reverse=True):
        if union(int(p["a_index"]),int(p["b_index"])):
            q=dict(p);q["role"]="spanning_tree";out.append(q)
            if len(out)==n-1:break
    return out


def plan_pairs(geometry_npz: str | Path, cameras_json: str | Path, *, max_pairs: int | None = None) -> dict:
    meta=json.loads(Path(cameras_json).read_text(encoding="utf-8"));images=[str(Path(x).resolve()) for x in meta.get("images",[])]
    g=load_geometry(geometry_npz);n=len(g["extrinsics"])
    if n<2:raise ValueError("at least two views are required")
    if len(images)!=n:raise ValueError("VGGT image/camera count mismatch")
    centers=camera_centers(g["extrinsics"]);med=[_median_depth(x) for x in g["depth"]]
    all_pairs=[_pair_metrics(g,i,j,med,centers) for i in range(n) for j in range(i+1,n)]
    tree=_kruskal(n,all_pairs)
    used={(p["a_index"],p["b_index"]) for p in tree}
    complete=len(all_pairs)
    if max_pairs is None:
        target=1 if n==2 else (3 if n==3 else min(complete,n+1,12))
    else:
        target=max(n-1,min(int(max_pairs),complete))
    extra=[]
    for p in sorted(all_pairs,key=lambda x:(x["pair_score"],x["matchability"]),reverse=True):
        key=(p["a_index"],p["b_index"])
        if key in used:continue
        q=dict(p);q["role"]="constraint_cycle";extra.append(q);used.add(key)
        if len(tree)+len(extra)>=target:break
    pairs=tree+extra
    return {"version":1,"images":images,"view_count":n,"pairs":pairs,"pair_count":len(pairs),
            "complete_pair_count":complete,"target_pair_count":target,
            "strategy":"VGGT matchability spanning tree + minimal redundant RoMa cycles",
            "ba_policy":"2-3 views: off; 4+ views: only after accepted dense graph contains a cycle"}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("geometry_npz");p.add_argument("cameras_json");p.add_argument("output");p.add_argument("--max-pairs",type=int)
    a=p.parse_args(argv);r=plan_pairs(a.geometry_npz,a.cameras_json,max_pairs=a.max_pairs);Path(a.output).write_text(json.dumps(r,indent=2,allow_nan=False),encoding="utf-8");return 0
if __name__=="__main__":raise SystemExit(main())
