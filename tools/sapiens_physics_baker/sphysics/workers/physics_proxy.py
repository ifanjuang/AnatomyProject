from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path

EVENT_PREFIX = "SPHYSICS_EVENT="

REGION_NAMES = [
    "unknown","torso","head_neck",
    "left_upper_arm","left_lower_arm","left_hand",
    "right_upper_arm","right_lower_arm","right_hand",
    "left_upper_leg","left_lower_leg","left_foot",
    "right_upper_leg","right_lower_leg","right_foot",
]

REGION_UNKNOWN = 0
REGION_TORSO = 1
REGION_HEAD = 2
REGION_L_UPPER_ARM = 3
REGION_L_LOWER_ARM = 4
REGION_L_HAND = 5
REGION_R_UPPER_ARM = 6
REGION_R_LOWER_ARM = 7
REGION_R_HAND = 8
REGION_L_UPPER_LEG = 9
REGION_L_LOWER_LEG = 10
REGION_L_FOOT = 11
REGION_R_UPPER_LEG = 12
REGION_R_LOWER_LEG = 13
REGION_R_FOOT = 14

BG=0; APPAREL=1; EYEGLASS=2; FACE=3; HAIR=4
L_FOOT=5; L_HAND=6; L_LOWER_ARM=7; L_LOWER_LEG=8; L_SHOE=9; L_SOCK=10; L_UPPER_ARM=11; L_UPPER_LEG=12
LOWER_CLOTHING=13
R_FOOT=14; R_HAND=15; R_LOWER_ARM=16; R_LOWER_LEG=17; R_SHOE=18; R_SOCK=19; R_UPPER_ARM=20; R_UPPER_LEG=21
TORSO=22; UPPER_CLOTHING=23; LOWER_LIP=24; UPPER_LIP=25; LOWER_TEETH=26; UPPER_TEETH=27; TONGUE=28

BODY_LABELS = {
    FACE,L_FOOT,L_HAND,L_LOWER_ARM,L_LOWER_LEG,L_UPPER_ARM,L_UPPER_LEG,
    R_FOOT,R_HAND,R_LOWER_ARM,R_LOWER_LEG,R_UPPER_ARM,R_UPPER_LEG,TORSO,
    LOWER_LIP,UPPER_LIP,LOWER_TEETH,UPPER_TEETH,TONGUE,
}
SHELL_LABELS = {APPAREL,EYEGLASS,HAIR,L_SHOE,L_SOCK,LOWER_CLOTHING,R_SHOE,R_SOCK,UPPER_CLOTHING}

LAYER_PROFILE = {
    REGION_UNKNOWN:(0.20,0.60), REGION_TORSO:(0.26,0.64), REGION_HEAD:(0.16,0.52),
    REGION_L_UPPER_ARM:(0.22,0.62), REGION_L_LOWER_ARM:(0.17,0.58), REGION_L_HAND:(0.11,0.48),
    REGION_R_UPPER_ARM:(0.22,0.62), REGION_R_LOWER_ARM:(0.17,0.58), REGION_R_HAND:(0.11,0.48),
    REGION_L_UPPER_LEG:(0.26,0.64), REGION_L_LOWER_LEG:(0.18,0.60), REGION_L_FOOT:(0.12,0.50),
    REGION_R_UPPER_LEG:(0.26,0.64), REGION_R_LOWER_LEG:(0.18,0.60), REGION_R_FOOT:(0.12,0.50),
}

ZERO_CORE_PARTS = {"eye","tongue","teeth","brow","cheek","lip","ear","nose","body_world"}
HELPER_PARTS = {"twist","_null","_proc","helper","aim"}


def emit(event: str, **payload) -> None:
    print(EVENT_PREFIX + json.dumps({"event":event,"time":time.time(),**payload}, separators=(",",":")), flush=True)


def parse_args() -> argparse.Namespace:
    p=argparse.ArgumentParser()
    p.add_argument("--mhr-assets-dir", required=True)
    p.add_argument("--mhr-final", required=True)
    p.add_argument("--alignment", required=True)
    p.add_argument("--surface", required=True)
    p.add_argument("--surface-meta", required=True)
    p.add_argument("--scale-lock", required=True)
    p.add_argument("--output-dir", required=True)
    p.add_argument("--lod", type=int, default=4, choices=list(range(7)))
    p.add_argument("--device", default="cpu")
    p.add_argument("--controller-cell-px", type=int, default=12)
    p.add_argument("--max-observed-controllers", type=int, default=8000)
    p.add_argument("--uv-cost-weight", type=float, default=0.25)
    p.add_argument("--mechanical-profile")
    return p.parse_args()


def side_of(name: str) -> str | None:
    n=name.lower()
    if "left" in n or "_l_" in n or n.startswith("l_") or n.startswith("p_l_"): return "l"
    if "right" in n or "_r_" in n or n.startswith("r_") or n.startswith("p_r_"): return "r"
    return None


def classify_joint(name: str) -> int:
    n=name.lower(); side=side_of(n)
    if any(k in n for k in ("thumb","index","middle","ring","pinky","wrist","hand")):
        return REGION_L_HAND if side=="l" else REGION_R_HAND if side=="r" else REGION_UNKNOWN
    if any(k in n for k in ("foot","talocrural","subtalar","transversetarsal","ball","toe","heel")):
        return REGION_L_FOOT if side=="l" else REGION_R_FOOT if side=="r" else REGION_UNKNOWN
    if any(k in n for k in ("lowarm","lowerarm","lower_arm","forearm")):
        return REGION_L_LOWER_ARM if side=="l" else REGION_R_LOWER_ARM if side=="r" else REGION_UNKNOWN
    if any(k in n for k in ("uparm","upperarm","upper_arm")):
        return REGION_L_UPPER_ARM if side=="l" else REGION_R_UPPER_ARM if side=="r" else REGION_UNKNOWN
    if any(k in n for k in ("lowleg","lowerleg","lower_leg","calf","shin")):
        return REGION_L_LOWER_LEG if side=="l" else REGION_R_LOWER_LEG if side=="r" else REGION_UNKNOWN
    if any(k in n for k in ("upleg","upperleg","upper_leg","thigh")):
        return REGION_L_UPPER_LEG if side=="l" else REGION_R_UPPER_LEG if side=="r" else REGION_UNKNOWN
    if any(k in n for k in ("head","neck","skull","jaw")): return REGION_HEAD
    if any(k in n for k in ("spine","chest","pelvis","hip","clavicle","shoulder","torso","root")): return REGION_TORSO
    if "arm" in n and side is not None: return REGION_L_UPPER_ARM if side=="l" else REGION_R_UPPER_ARM
    if "leg" in n and side is not None: return REGION_L_UPPER_LEG if side=="l" else REGION_R_UPPER_LEG
    return REGION_UNKNOWN


def is_structural_joint(name: str) -> bool:
    n=name.lower()
    if any(k in n for k in ZERO_CORE_PARTS): return False
    if any(k in n for k in HELPER_PARTS): return False
    return True


def nearest_structural_ancestor(j: int, names: list[str], parents, structural) -> int:
    seen=set(); cur=int(j)
    while cur>=0 and cur not in seen:
        seen.add(cur)
        if structural[cur]: return cur
        cur=int(parents[cur])
    for idx,enabled in enumerate(structural):
        if enabled: return idx
    return int(j)


def remap_skin_influences(indices, weights, names, parents, np):
    structural=np.asarray([is_structural_joint(n) for n in names], dtype=bool)
    core_map=np.asarray([nearest_structural_ancestor(i,names,parents,structural) for i in range(len(names))], dtype=np.int32)
    vcount,slots=indices.shape
    out_idx=np.zeros((vcount,4),dtype=np.int32); out_w=np.zeros((vcount,4),dtype=np.float32)
    for v in range(vcount):
        acc={}
        for k in range(slots):
            w=float(weights[v,k])
            if w<=1e-8: continue
            mapped=int(core_map[int(indices[v,k])])
            acc[mapped]=acc.get(mapped,0.0)+w
        if not acc: acc[int(core_map[int(indices[v,0])])]=1.0
        items=sorted(acc.items(), key=lambda item:item[1], reverse=True)[:4]
        total=sum(w for _,w in items) or 1.0
        for k,(j,w) in enumerate(items):
            out_idx[v,k]=j; out_w[v,k]=w/total
    return out_idx,out_w,structural,core_map


def quat_xyzw_to_matrix(q,np):
    q=np.asarray(q,dtype=np.float64); q=q/np.clip(np.linalg.norm(q,axis=-1,keepdims=True),1e-12,None)
    x,y,z,w=[q[...,i] for i in range(4)]
    out=np.empty(q.shape[:-1]+(3,3),dtype=np.float64)
    out[...,0,0]=1-2*(y*y+z*z); out[...,0,1]=2*(x*y-z*w); out[...,0,2]=2*(x*z+y*w)
    out[...,1,0]=2*(x*y+z*w); out[...,1,1]=1-2*(x*x+z*z); out[...,1,2]=2*(y*z-x*w)
    out[...,2,0]=2*(x*z-y*w); out[...,2,1]=2*(y*z+x*w); out[...,2,2]=1-2*(x*x+y*y)
    return out


def apply_similarity(points,scale,R,t,np):
    p=np.asarray(points,dtype=np.float64)
    return (scale*(p@R.T)+t).astype(np.float32)


def project_uv(points,K,source_w,source_h,np):
    p=np.asarray(points,dtype=np.float64); z=p[:,2]
    uv=np.full((len(p),2),np.nan,dtype=np.float64); good=z>1e-8
    uv[good,0]=(K[0,0]*p[good,0]/z[good]+K[0,2])/max(1,source_w-1)
    uv[good,1]=(K[1,1]*p[good,1]/z[good]+K[1,2])/max(1,source_h-1)
    return uv.astype(np.float32)


def unique_edges(faces,np):
    e=np.concatenate([faces[:,[0,1]],faces[:,[1,2]],faces[:,[2,0]]],axis=0).astype(np.int64)
    e.sort(axis=1)
    return np.unique(e,axis=0).astype(np.int32)


def vertex_area(vertices,faces,np):
    a=vertices[faces[:,0]]; b=vertices[faces[:,1]]; c=vertices[faces[:,2]]
    tri=0.5*np.linalg.norm(np.cross(b-a,c-a),axis=1)
    area=np.zeros(len(vertices),dtype=np.float64); share=tri/3.0
    np.add.at(area,faces[:,0],share); np.add.at(area,faces[:,1],share); np.add.at(area,faces[:,2],share)
    return area.astype(np.float32)


def profile_arrays(regions,np):
    soft=np.empty(len(regions),dtype=np.float32); core=np.empty(len(regions),dtype=np.float32)
    for rid in range(len(REGION_NAMES)):
        mask=regions==rid; a,b=LAYER_PROFILE.get(rid,LAYER_PROFILE[REGION_UNKNOWN])
        soft[mask]=a; core[mask]=b
    return soft,core


def body_region_from_skin(skin_idx,skin_w,joint_regions,np):
    regions=np.empty(len(skin_idx),dtype=np.uint8)
    for v in range(len(skin_idx)):
        scores={}
        for j,w in zip(skin_idx[v],skin_w[v]):
            r=int(joint_regions[int(j)]); scores[r]=scores.get(r,0.0)+float(w)
        regions[v]=max(scores.items(),key=lambda item:item[1])[0] if scores else REGION_UNKNOWN
    return regions


def build_core_anchor(joint_positions,skin_idx,skin_w,np):
    anchors=np.zeros((len(skin_idx),3),dtype=np.float32)
    for k in range(skin_idx.shape[1]): anchors+=joint_positions[skin_idx[:,k]]*skin_w[:,k:k+1]
    return anchors


def semantic_region_penalty(label:int,body_regions,np):
    adjacent=set()
    if label in {FACE,LOWER_LIP,UPPER_LIP,LOWER_TEETH,UPPER_TEETH,TONGUE,HAIR,EYEGLASS}: preferred={REGION_HEAD}
    elif label==L_HAND: preferred={REGION_L_HAND}; adjacent={REGION_L_LOWER_ARM}
    elif label==L_LOWER_ARM: preferred={REGION_L_LOWER_ARM}; adjacent={REGION_L_HAND,REGION_L_UPPER_ARM}
    elif label==L_UPPER_ARM: preferred={REGION_L_UPPER_ARM}; adjacent={REGION_L_LOWER_ARM,REGION_TORSO}
    elif label==R_HAND: preferred={REGION_R_HAND}; adjacent={REGION_R_LOWER_ARM}
    elif label==R_LOWER_ARM: preferred={REGION_R_LOWER_ARM}; adjacent={REGION_R_HAND,REGION_R_UPPER_ARM}
    elif label==R_UPPER_ARM: preferred={REGION_R_UPPER_ARM}; adjacent={REGION_R_LOWER_ARM,REGION_TORSO}
    elif label==L_FOOT: preferred={REGION_L_FOOT}; adjacent={REGION_L_LOWER_LEG}
    elif label==L_LOWER_LEG: preferred={REGION_L_LOWER_LEG}; adjacent={REGION_L_FOOT,REGION_L_UPPER_LEG}
    elif label==L_UPPER_LEG: preferred={REGION_L_UPPER_LEG}; adjacent={REGION_L_LOWER_LEG,REGION_TORSO}
    elif label==R_FOOT: preferred={REGION_R_FOOT}; adjacent={REGION_R_LOWER_LEG}
    elif label==R_LOWER_LEG: preferred={REGION_R_LOWER_LEG}; adjacent={REGION_R_FOOT,REGION_R_UPPER_LEG}
    elif label==R_UPPER_LEG: preferred={REGION_R_UPPER_LEG}; adjacent={REGION_R_LOWER_LEG,REGION_TORSO}
    elif label==TORSO:
        preferred={REGION_TORSO}; adjacent={REGION_HEAD,REGION_L_UPPER_ARM,REGION_R_UPPER_ARM,REGION_L_UPPER_LEG,REGION_R_UPPER_LEG}
    elif label==UPPER_CLOTHING: preferred={REGION_TORSO,REGION_L_UPPER_ARM,REGION_R_UPPER_ARM,REGION_L_LOWER_ARM,REGION_R_LOWER_ARM}
    elif label==LOWER_CLOTHING: preferred={REGION_TORSO,REGION_L_UPPER_LEG,REGION_R_UPPER_LEG,REGION_L_LOWER_LEG,REGION_R_LOWER_LEG}
    elif label in {L_SHOE,L_SOCK}: preferred={REGION_L_FOOT,REGION_L_LOWER_LEG}
    elif label in {R_SHOE,R_SOCK}: preferred={REGION_R_FOOT,REGION_R_LOWER_LEG}
    else: preferred=set(range(len(REGION_NAMES)))
    penalty=np.full(len(body_regions),0.45,dtype=np.float32)
    if preferred: penalty[np.isin(body_regions,list(preferred))]=0.0
    if adjacent: penalty[np.isin(body_regions,list(adjacent))]=0.04
    unk=body_regions==REGION_UNKNOWN; penalty[unk]=np.minimum(penalty[unk],0.15)
    return penalty


def nearest_body_binding(observed_pos,observed_uv,observed_labels,body_pos,body_uv,body_regions,uv_cost_weight,np):
    n=len(observed_pos); result=np.empty(n,dtype=np.int32)
    bbox_min=np.nanmin(body_pos,axis=0); bbox_max=np.nanmax(body_pos,axis=0)
    body_scale=max(float(np.linalg.norm(bbox_max-bbox_min)),1e-4)
    bp=body_pos.astype(np.float64); body_norm2=np.sum(bp**2,axis=1)[None,:]
    for start in range(0,n,128):
        end=min(n,start+128); q=observed_pos[start:end].astype(np.float64)
        d3=np.maximum(0.0,np.sum(q**2,axis=1)[:,None]+body_norm2-2.0*(q@bp.T))/(body_scale*body_scale)
        quv=observed_uv[start:end].astype(np.float64)
        duv=np.sum((quv[:,None,:]-body_uv[None,:,:].astype(np.float64))**2,axis=2)
        duv[~np.isfinite(duv)]=1.0
        cost=d3+uv_cost_weight*duv
        for li,label in enumerate(observed_labels[start:end]): cost[li]+=semantic_region_penalty(int(label),body_regions,np)
        result[start:end]=np.argmin(cost,axis=1).astype(np.int32)
    return result


def build_vertex_face_adjacency(faces, vertex_count):
    adjacency=[[] for _ in range(vertex_count)]
    for fi,tri in enumerate(faces):
        adjacency[int(tri[0])].append(fi)
        adjacency[int(tri[1])].append(fi)
        adjacency[int(tri[2])].append(fi)
    return adjacency


def closest_point_triangle(p,a,b,c,np):
    # Real-Time Collision Detection (Christer Ericson), constrained barycentrics.
    ab=b-a; ac=c-a; ap=p-a
    d1=float(np.dot(ab,ap)); d2=float(np.dot(ac,ap))
    if d1<=0.0 and d2<=0.0: return a.copy(),np.asarray([1.0,0.0,0.0],dtype=np.float32)
    bp=p-b; d3=float(np.dot(ab,bp)); d4=float(np.dot(ac,bp))
    if d3>=0.0 and d4<=d3: return b.copy(),np.asarray([0.0,1.0,0.0],dtype=np.float32)
    vc=d1*d4-d3*d2
    if vc<=0.0 and d1>=0.0 and d3<=0.0:
        v=d1/max(d1-d3,1e-12)
        return (a+v*ab).astype(np.float32),np.asarray([1.0-v,v,0.0],dtype=np.float32)
    cp=p-c; d5=float(np.dot(ab,cp)); d6=float(np.dot(ac,cp))
    if d6>=0.0 and d5<=d6: return c.copy(),np.asarray([0.0,0.0,1.0],dtype=np.float32)
    vb=d5*d2-d1*d6
    if vb<=0.0 and d2>=0.0 and d6<=0.0:
        w=d2/max(d2-d6,1e-12)
        return (a+w*ac).astype(np.float32),np.asarray([1.0-w,0.0,w],dtype=np.float32)
    va=d3*d6-d5*d4
    if va<=0.0 and (d4-d3)>=0.0 and (d5-d6)>=0.0:
        bc=c-b
        w=(d4-d3)/max((d4-d3)+(d5-d6),1e-12)
        return (b+w*bc).astype(np.float32),np.asarray([0.0,1.0-w,w],dtype=np.float32)
    denom=1.0/max(va+vb+vc,1e-12)
    v=vb*denom; w=vc*denom; u=1.0-v-w
    q=u*a+v*b+w*c
    return q.astype(np.float32),np.asarray([u,v,w],dtype=np.float32)


def interpolate_triangle_skin(tri,bary,skin_idx,skin_w,np):
    acc={}
    for corner,vertex in enumerate(tri):
        bw=float(bary[corner])
        if bw<=1e-8: continue
        for joint,weight in zip(skin_idx[int(vertex)],skin_w[int(vertex)]):
            value=bw*float(weight)
            if value<=1e-8: continue
            j=int(joint); acc[j]=acc.get(j,0.0)+value
    if not acc:
        v=int(tri[int(np.argmax(bary))])
        return skin_idx[v].copy(),skin_w[v].copy()
    items=sorted(acc.items(),key=lambda item:item[1],reverse=True)[:4]
    out_idx=np.zeros(4,dtype=np.int32); out_w=np.zeros(4,dtype=np.float32)
    total=sum(weight for _,weight in items) or 1.0
    for k,(joint,weight) in enumerate(items):
        out_idx[k]=joint; out_w[k]=weight/total
    return out_idx,out_w


def refine_bindings_to_triangles(observed_pos,bind_vertex,body,faces,skin_idx,skin_w,body_regions,np):
    adjacency=build_vertex_face_adjacency(faces,len(body))
    n=len(observed_pos)
    face_out=np.full(n,-1,dtype=np.int32)
    bary_out=np.zeros((n,3),dtype=np.float32)
    point_out=np.empty((n,3),dtype=np.float32)
    skin_idx_out=np.zeros((n,4),dtype=np.int32)
    skin_w_out=np.zeros((n,4),dtype=np.float32)
    region_out=np.zeros(n,dtype=np.uint8)

    for i,(p,v0) in enumerate(zip(observed_pos,bind_vertex)):
        candidates=adjacency[int(v0)]
        if not candidates:
            point_out[i]=body[int(v0)]
            bary_out[i]=[1.0,0.0,0.0]
            skin_idx_out[i]=skin_idx[int(v0)]
            skin_w_out[i]=skin_w[int(v0)]
            region_out[i]=body_regions[int(v0)]
            continue

        best_face=-1; best_dist=float("inf"); best_point=None; best_bary=None
        for fi in candidates:
            tri=faces[int(fi)]
            q,bary=closest_point_triangle(
                p,
                body[int(tri[0])],
                body[int(tri[1])],
                body[int(tri[2])],
                np,
            )
            dist=float(np.dot(p-q,p-q))
            if dist<best_dist:
                best_dist=dist; best_face=int(fi); best_point=q; best_bary=bary

        tri=faces[best_face]
        face_out[i]=best_face
        point_out[i]=best_point
        bary_out[i]=best_bary
        si,sw=interpolate_triangle_skin(tri,best_bary,skin_idx,skin_w,np)
        skin_idx_out[i]=si; skin_w_out[i]=sw

        region_score={}
        for corner,vertex in enumerate(tri):
            rid=int(body_regions[int(vertex)])
            region_score[rid]=region_score.get(rid,0.0)+float(best_bary[corner])
        region_out[i]=max(region_score.items(),key=lambda item:item[1])[0]

    return face_out,bary_out,point_out,skin_idx_out,skin_w_out,region_out


def joint_mechanical_target(name: str):
    """
    Return dimensionless simulation priors for one MHR rig influence.

    These values are intentionally not anatomical measurements. They are
    smooth control priors derived from the canonical MHR rig so the source
    image never needs a separate cheek/nose/ear detector.
    """
    n=name.lower()

    # structural_attachment, jaw_attachment, softness, sliding,
    # volume_preservation, damping, max_displacement_fraction
    if "cheek" in n:
        return (0.35,0.20,0.85,0.40,0.92,0.55,0.35)
    if "lip" in n or "mouth" in n:
        return (0.30,0.35,0.75,0.30,0.88,0.60,0.28)
    if "ear" in n:
        return (0.50,0.05,0.60,0.20,0.75,0.55,0.30)
    if "nose" in n:
        return (0.82,0.03,0.24,0.07,0.86,0.75,0.12)
    if "jaw" in n or "chin" in n:
        return (0.22,0.96,0.24,0.06,0.95,0.80,0.12)
    if "eye" in n or "lid" in n:
        return (0.78,0.02,0.20,0.06,0.90,0.80,0.10)
    if "brow" in n or "forehead" in n or "skull" in n:
        return (0.96,0.01,0.08,0.02,0.96,0.88,0.06)
    if "head" in n:
        return (0.93,0.02,0.12,0.03,0.95,0.85,0.07)
    if "neck" in n:
        return (0.86,0.02,0.22,0.05,0.95,0.78,0.10)

    # Body-wide fallback. Region/Core fields remain the primary body model;
    # these values only provide a continuous mechanical control field.
    return (0.68,0.00,0.42,0.10,0.92,0.68,0.22)


def build_mechanical_fields(raw_idx,raw_w,names,np):
    targets=np.asarray([joint_mechanical_target(n) for n in names],dtype=np.float32)
    weights=np.asarray(raw_w,dtype=np.float32)
    denom=np.clip(weights.sum(axis=1,keepdims=True),1e-8,None)
    weights=weights/denom

    fields=np.zeros((len(raw_idx),targets.shape[1]),dtype=np.float32)
    for k in range(raw_idx.shape[1]):
        fields+=targets[raw_idx[:,k]]*weights[:,k:k+1]

    # Clamp because upstream skin weights can contain tiny numerical noise.
    fields=np.clip(fields,0.0,1.0)
    return {
        "structural_attachment":fields[:,0],
        "jaw_attachment":fields[:,1],
        "softness":fields[:,2],
        "sliding":fields[:,3],
        "volume_preservation":fields[:,4],
        "damping":fields[:,5],
        "max_displacement_fraction":fields[:,6],
    }


def apply_mechanical_profile_override(fields,path,vertex_count,np):
    if not path:
        return fields,"mhr_rig_priors"
    profile=np.load(path)
    out={k:np.asarray(v,dtype=np.float32).copy() for k,v in fields.items()}
    for key in list(out):
        if key not in profile:
            continue
        value=np.asarray(profile[key],dtype=np.float32).reshape(-1)
        if len(value)!=vertex_count:
            raise RuntimeError(
                f"Mechanical profile {key} has {len(value)} values; expected {vertex_count}"
            )
        out[key]=np.clip(value,0.0,1.0)
    return out,"authored_profile_override"


def rasterize_mhr_projection(body,faces,K,source_w,source_h,raster_w,raster_h,np):
    """
    Rasterize the fitted MHR body into the same raster used by the observed
    Sapiens surface. Barycentrics are perspective-correct, so a source pixel
    maps to a true point on the visible MHR triangle rather than to a nearest
    3D vertex.
    """
    zbuffer=np.full((raster_h,raster_w),np.inf,dtype=np.float32)
    face_map=np.full((raster_h,raster_w),-1,dtype=np.int32)
    bary_map=np.zeros((raster_h,raster_w,3),dtype=np.float32)

    z=body[:,2].astype(np.float64)
    projected=np.full((len(body),2),np.nan,dtype=np.float64)
    good=z>1e-8
    u=K[0,0]*body[good,0]/z[good]+K[0,2]
    v=K[1,1]*body[good,1]/z[good]+K[1,2]
    projected[good,0]=u*max(1,raster_w-1)/max(1,source_w-1)
    projected[good,1]=v*max(1,raster_h-1)/max(1,source_h-1)

    for fi,tri in enumerate(faces):
        tri=np.asarray(tri,dtype=np.int64)
        tz=z[tri]
        if np.any(~np.isfinite(tz)) or np.any(tz<=1e-8):
            continue
        p=projected[tri]
        if not np.isfinite(p).all():
            continue

        x0,y0=p[0]; x1,y1=p[1]; x2,y2=p[2]
        denom=(y1-y2)*(x0-x2)+(x2-x1)*(y0-y2)
        if abs(float(denom))<1e-10:
            continue

        xmin=max(0,int(math.floor(min(x0,x1,x2))))
        xmax=min(raster_w-1,int(math.ceil(max(x0,x1,x2))))
        ymin=max(0,int(math.floor(min(y0,y1,y2))))
        ymax=min(raster_h-1,int(math.ceil(max(y0,y1,y2))))
        if xmin>xmax or ymin>ymax:
            continue

        yy,xx=np.mgrid[ymin:ymax+1,xmin:xmax+1]
        l0=((y1-y2)*(xx-x2)+(x2-x1)*(yy-y2))/denom
        l1=((y2-y0)*(xx-x2)+(x0-x2)*(yy-y2))/denom
        l2=1.0-l0-l1
        inside=(l0>=-1e-5)&(l1>=-1e-5)&(l2>=-1e-5)
        if not np.any(inside):
            continue

        invz=l0/tz[0]+l1/tz[1]+l2/tz[2]
        valid=inside&(invz>1e-12)
        if not np.any(valid):
            continue
        depth=np.zeros_like(invz,dtype=np.float64)
        depth[valid]=1.0/invz[valid]

        current=zbuffer[ymin:ymax+1,xmin:xmax+1]
        update=valid&(depth<current)
        if not np.any(update):
            continue

        beta0=np.zeros_like(invz,dtype=np.float64)
        beta1=np.zeros_like(invz,dtype=np.float64)
        beta2=np.zeros_like(invz,dtype=np.float64)
        beta0[valid]=(l0[valid]/tz[0])/invz[valid]
        beta1[valid]=(l1[valid]/tz[1])/invz[valid]
        beta2[valid]=(l2[valid]/tz[2])/invz[valid]

        current[update]=depth[update].astype(np.float32)
        fmap=face_map[ymin:ymax+1,xmin:xmax+1]
        fmap[update]=fi
        bmap=bary_map[ymin:ymax+1,xmin:xmax+1]
        bmap[...,0][update]=beta0[update].astype(np.float32)
        bmap[...,1][update]=beta1[update].astype(np.float32)
        bmap[...,2][update]=beta2[update].astype(np.float32)

    zbuffer[~np.isfinite(zbuffer)]=np.nan
    return face_map,bary_map,zbuffer


def interpolate_vertex_field_for_bindings(face_ids,bary,bind_vertex,faces,field,np):
    out=np.empty(len(face_ids),dtype=np.float32)
    for i,fi in enumerate(face_ids):
        if int(fi)>=0:
            tri=faces[int(fi)]
            out[i]=float(
                field[int(tri[0])]*bary[i,0]
                +field[int(tri[1])]*bary[i,1]
                +field[int(tri[2])]*bary[i,2]
            )
        else:
            out[i]=float(field[int(bind_vertex[i])])
    return np.clip(out,0.0,1.0)


def apply_projected_bindings(
    selected,
    surface,
    body,
    faces,
    skin_idx,
    skin_w,
    body_regions,
    fallback_vertex,
    fallback_face,
    fallback_bary,
    fallback_point,
    fallback_skin_idx,
    fallback_skin_w,
    fallback_region,
    face_map,
    bary_map,
    depth_map,
    body_diag,
    np,
):
    xy=np.asarray(surface["source_grid_xy"],dtype=np.int32)[selected]
    observed=np.asarray(surface["vertices"],dtype=np.float32)[selected]
    geom_conf=np.asarray(surface["geometry_confidence"],dtype=np.float32)[selected]
    labels=np.asarray(surface["semantic_label"],dtype=np.uint8)[selected]

    bind_vertex=fallback_vertex.copy()
    bind_face=fallback_face.copy()
    bind_bary=fallback_bary.copy()
    bind_point=fallback_point.copy()
    out_skin_idx=fallback_skin_idx.copy()
    out_skin_w=fallback_skin_w.copy()
    out_region=fallback_region.copy()
    source=np.zeros(len(selected),dtype=np.uint8)  # 0 fallback, 1 projected
    corr_conf=np.clip(geom_conf,0.0,1.0).astype(np.float32)

    for i,(x,y) in enumerate(xy):
        if x<0 or y<0 or y>=face_map.shape[0] or x>=face_map.shape[1]:
            continue
        fi=int(face_map[y,x])
        if fi<0:
            continue

        bary=np.asarray(bary_map[y,x],dtype=np.float32)
        if not np.isfinite(bary).all() or abs(float(bary.sum())-1.0)>0.05:
            continue

        tri=faces[fi]
        point=(
            body[int(tri[0])]*bary[0]
            +body[int(tri[1])]*bary[1]
            +body[int(tri[2])]*bary[2]
        ).astype(np.float32)

        bind_face[i]=fi
        bind_bary[i]=bary
        bind_point[i]=point
        bind_vertex[i]=int(tri[int(np.argmax(bary))])
        si,sw=interpolate_triangle_skin(tri,bary,skin_idx,skin_w,np)
        out_skin_idx[i]=si
        out_skin_w[i]=sw

        region_score={}
        for corner,vertex in enumerate(tri):
            rid=int(body_regions[int(vertex)])
            region_score[rid]=region_score.get(rid,0.0)+float(bary[corner])
        out_region[i]=max(region_score.items(),key=lambda item:item[1])[0]
        source[i]=1

        # Structural body may legitimately sit behind clothing. Penalize an
        # MHR surface that incorrectly appears in front of the observation much
        # more strongly than a body surface lying behind an outer shell.
        mhr_z=float(depth_map[y,x])
        obs_z=float(observed[i,2])
        if math.isfinite(mhr_z) and math.isfinite(obs_z):
            front_violation=max(0.0,obs_z-mhr_z)
            behind=max(0.0,mhr_z-obs_z)
            front_sigma=max(1e-5,0.015*body_diag)
            shell=int(labels[i]) in SHELL_LABELS
            behind_sigma=max(1e-5,(0.14 if shell else 0.05)*body_diag)
            depth_agreement=math.exp(
                -front_violation/front_sigma
                -behind/behind_sigma
            )
            corr_conf[i]=float(
                np.clip(math.sqrt(max(0.0,float(geom_conf[i])))*depth_agreement,0.0,1.0)
            )

    return (
        bind_vertex,bind_face,bind_bary,bind_point,
        out_skin_idx,out_skin_w,out_region,source,corr_conf
    )


def controller_priority(surface,meta,joint_uv,cell_px,max_controllers,np):
    xy=np.asarray(surface["source_grid_xy"],dtype=np.int32)
    labels=np.asarray(surface["semantic_label"],dtype=np.uint8)
    conf=np.asarray(surface["geometry_confidence"],dtype=np.float32)
    normals=np.asarray(surface["normal_phys"],dtype=np.float32)
    entropy=np.asarray(surface["semantic_entropy"],dtype=np.float32)
    h,w=[int(x) for x in meta["raster_size_hw"]]
    grid=np.full((h,w),-1,dtype=np.int32); grid[xy[:,1],xy[:,0]]=np.arange(len(xy),dtype=np.int32)
    boundary=np.zeros(len(xy),dtype=np.float32); curvature=np.zeros(len(xy),dtype=np.float32)
    for dx,dy in ((1,0),(0,1)):
        x2=xy[:,0]+dx; y2=xy[:,1]+dy; valid=(x2>=0)&(x2<w)&(y2>=0)&(y2<h)
        nbr=np.full(len(xy),-1,dtype=np.int32); nbr[valid]=grid[y2[valid],x2[valid]]
        ok=nbr>=0
        if not np.any(ok): continue
        ii=np.nonzero(ok)[0]; jj=nbr[ok]; diff=labels[ii]!=labels[jj]
        boundary[ii[diff]]=1.0; boundary[jj[diff]]=1.0
        dots=np.clip(np.sum(normals[ii]*normals[jj],axis=1),-1.0,1.0); curv=1.0-dots
        curvature[ii]=np.maximum(curvature[ii],curv); curvature[jj]=np.maximum(curvature[jj],curv)
    boost_grid=np.zeros((h,w),dtype=np.float32); radius=max(2,int(cell_px*2))
    for uv in joint_uv:
        if not np.isfinite(uv).all(): continue
        cx=int(round(float(uv[0])*max(1,w-1))); cy=int(round(float(uv[1])*max(1,h-1)))
        x0,x1=max(0,cx-radius),min(w,cx+radius+1); y0,y1=max(0,cy-radius),min(h,cy+radius+1)
        if x0>=x1 or y0>=y1: continue
        yy,xx=np.mgrid[y0:y1,x0:x1]; d2=(xx-cx)**2+(yy-cy)**2
        boost=np.exp(-0.5*d2/max(1.0,(0.65*radius)**2)).astype(np.float32)
        boost_grid[y0:y1,x0:x1]=np.maximum(boost_grid[y0:y1,x0:x1],boost)
    joint_boost=boost_grid[xy[:,1],xy[:,0]]
    priority=np.clip(conf,0.02,1.0)*(1.0+1.8*curvature+1.2*boundary+2.0*joint_boost+0.25*np.clip(entropy,0,1))
    effective=max(1,int(cell_px)); estimated=math.ceil(w/effective)*math.ceil(h/effective)
    if max_controllers>0 and estimated>max_controllers:
        effective=max(effective,int(math.ceil(math.sqrt((w*h)/max_controllers))))
    cols=int(math.ceil(w/effective)); cell_id=(xy[:,1]//effective)*cols+(xy[:,0]//effective)
    order=np.lexsort((-priority,cell_id)); sorted_cells=cell_id[order]; _,first=np.unique(sorted_cells,return_index=True)
    selected=order[first]
    if max_controllers>0 and len(selected)>max_controllers: selected=selected[np.argsort(priority[selected])[-max_controllers:]]
    return np.sort(selected),priority[selected],effective


def main() -> int:
    args=parse_args()
    import numpy as np
    import torch
    from mhr import MHR

    assets=Path(args.mhr_assets_dir)
    required=[assets/"rig.npz",assets/f"lod{args.lod}.npz"]
    missing=[str(p) for p in required if not p.is_file()]
    if missing:
        raise FileNotFoundError("Missing MHR converted assets: "+", ".join(missing)+f". Run mhr-download-assets --lod {args.lod}")

    final=np.load(args.mhr_final); alignment=np.load(args.alignment); surface=np.load(args.surface)
    meta=json.loads(Path(args.surface_meta).read_text(encoding="utf-8"))
    scale_meta=json.loads(Path(args.scale_lock).read_text(encoding="utf-8"))
    if not bool(scale_meta.get("locked", False)):
        raise RuntimeError("Physics requires a locked scale")
    global_scale=float(scale_meta.get("global_scale_factor", 1.0))
    if not math.isfinite(global_scale) or global_scale <= 0.0:
        raise RuntimeError(f"Invalid locked scale factor: {global_scale}")

    device=torch.device(args.device)
    emit("phase",phase="load_mhr_lod",progress=0.0,lod=args.lod,device=str(device))
    model=MHR.from_files(folder=assets,device=device,lod=args.lod); model.eval()
    identity=torch.as_tensor(final["identity_coeffs"],dtype=torch.float32,device=device).reshape(1,-1)
    params=torch.as_tensor(final["model_parameters"],dtype=torch.float32,device=device).reshape(1,-1)
    expr=torch.as_tensor(final["face_expr_coeffs"],dtype=torch.float32,device=device).reshape(1,-1)
    with torch.inference_mode(): vertices_raw,skeleton_state=model(identity,params,expr)
    vertices_raw=vertices_raw[0].detach().cpu().numpy().astype(np.float32)
    skeleton_raw=skeleton_state[0].detach().cpu().numpy().astype(np.float32)

    char=model.character_torch
    faces=model.faces.detach().cpu().numpy().astype(np.int32)
    names=[str(x) for x in char.skeleton.joint_names]
    parents=char.skeleton.joint_parents.detach().cpu().numpy().astype(np.int32)
    raw_idx=char.linear_blend_skinning.skin_indices.detach().cpu().numpy().astype(np.int32)
    raw_w=char.linear_blend_skinning.skin_weights.detach().cpu().numpy().astype(np.float32)
    emit("phase",phase="load_mhr_lod",progress=1.0,body_vertices=len(vertices_raw),faces=len(faces),joints=len(names))

    A=np.diag([1.0,-1.0,-1.0]).astype(np.float64)
    cam_t=np.asarray(final["camera_translation"],dtype=np.float64).reshape(3)
    va=vertices_raw.astype(np.float64)/100.0; va[:,1:3]*=-1.0; vc=va+cam_t[None,:]
    ja=skeleton_raw[:,:3].astype(np.float64)/100.0; ja[:,1:3]*=-1.0; jc=ja+cam_t[None,:]
    scale=float(np.asarray(alignment["scale"]).reshape(-1)[0]); R=np.asarray(alignment["rotation"],dtype=np.float64).reshape(3,3)
    t=np.asarray(alignment["translation"],dtype=np.float64).reshape(3); K=np.asarray(alignment["pointmap_intrinsics"],dtype=np.float64).reshape(3,3)
    body=apply_similarity(vc,scale,R,t,np); joints=apply_similarity(jc,scale,R,t,np)

    # Source dimensions are reconstructed from the source-normalized mesh UV range and fitted principal point.
    source_w=max(2,int(round(2.0*K[0,2]+1.0))); source_h=max(2,int(round(2.0*K[1,2]+1.0)))

    raw_rot=quat_xyzw_to_matrix(skeleton_raw[:,3:7],np)
    global_rot=np.einsum("ab,jbc->jac",R@A,raw_rot).astype(np.float32)
    local_rot=np.empty_like(global_rot); local_offset=np.zeros((len(names),3),dtype=np.float32); bone_length=np.zeros(len(names),dtype=np.float32)
    for j in range(len(names)):
        p=int(parents[j])
        if p<0: local_rot[j]=global_rot[j]
        else:
            local_rot[j]=global_rot[p].T@global_rot[j]
            delta=joints[j]-joints[p]; local_offset[j]=global_rot[p].T@delta; bone_length[j]=float(np.linalg.norm(delta))

    mechanical_fields=build_mechanical_fields(raw_idx,raw_w,names,np)
    mechanical_fields,mechanical_profile_source=apply_mechanical_profile_override(
        mechanical_fields,args.mechanical_profile,len(vertices_raw),np
    )

    skin_idx,skin_w,structural,core_map=remap_skin_influences(raw_idx,raw_w,names,parents,np)
    joint_regions=np.asarray([classify_joint(n) for n in names],dtype=np.uint8)
    body_regions=body_region_from_skin(skin_idx,skin_w,joint_regions,np)
    anchor=build_core_anchor(joints,skin_idx,skin_w,np)
    radial=anchor-body; radius=np.linalg.norm(radial,axis=1).astype(np.float32); direction=radial/np.clip(radius[:,None],1e-6,None)
    soft_frac,core_frac=profile_arrays(body_regions,np)
    soft=body+direction*(radius*soft_frac)[:,None]; core=body+direction*(radius*core_frac)[:,None]

    area=vertex_area(body,faces,np); vol=area.astype(np.float64)*np.clip(radius.astype(np.float64),1e-5,None)
    mass=(vol/vol.sum()).astype(np.float32) if float(vol.sum())>1e-12 else np.full(len(body),1.0/max(1,len(body)),dtype=np.float32)
    joint_mass=np.zeros(len(names),dtype=np.float64)
    for k in range(skin_idx.shape[1]): np.add.at(joint_mass,skin_idx[:,k],mass.astype(np.float64)*skin_w[:,k].astype(np.float64))
    if joint_mass.sum()>0: joint_mass/=joint_mass.sum()

    physics_parent=np.full(len(names),-1,dtype=np.int32)
    for j in range(len(names)):
        if not structural[j]: continue
        p=int(parents[j]); seen=set()
        while p>=0 and p not in seen and not structural[p]: seen.add(p); p=int(parents[p])
        physics_parent[j]=p

    edges=unique_edges(faces,np)
    body_uv=project_uv(body,K,source_w,source_h,np); joint_uv=project_uv(joints,K,source_w,source_h,np)
    selected,priority,effective=controller_priority(surface,meta,joint_uv,args.controller_cell_px,args.max_observed_controllers,np)
    all_pos=np.asarray(surface["vertices"],dtype=np.float32); all_uv=np.asarray(surface["uv_source_top_left"],dtype=np.float32)
    all_label=np.asarray(surface["semantic_label"],dtype=np.uint8); all_conf=np.asarray(surface["geometry_confidence"],dtype=np.float32)
    all_normal=np.asarray(surface["normal_phys"],dtype=np.float32)
    opos=all_pos[selected]; ouv=all_uv[selected]; olab=all_label[selected]; oconf=all_conf[selected]; onormal=all_normal[selected]
    emit("phase",phase="bind_observed_surface",progress=0.0,controllers=len(selected),cell_px=effective)

    # Fallback binding remains available for pixels where fitted MHR is not
    # visible in the source camera.
    fallback_vertex=nearest_body_binding(
        opos,ouv,olab,body,body_uv,body_regions,args.uv_cost_weight,np
    )
    (
        fallback_face,fallback_bary,fallback_point,
        fallback_skin_idx,fallback_skin_w,fallback_region
    )=refine_bindings_to_triangles(
        opos,fallback_vertex,body,faces,skin_idx,skin_w,body_regions,np
    )

    raster_h,raster_w=[int(x) for x in meta["raster_size_hw"]]
    emit("phase",phase="project_mhr_correspondence",progress=0.0,raster_size_hw=[raster_h,raster_w])
    projection_face,projection_bary,projection_depth=rasterize_mhr_projection(
        body,faces,K,source_w,source_h,raster_w,raster_h,np
    )
    body_diag=max(
        float(np.linalg.norm(np.nanmax(body,axis=0)-np.nanmin(body,axis=0))),
        1e-5,
    )
    (
        bind,bind_face,bind_bary,bind_point,
        oskin_idx,oskin_w,oregion,binding_source,correspondence_confidence
    )=apply_projected_bindings(
        selected,surface,body,faces,skin_idx,skin_w,body_regions,
        fallback_vertex,fallback_face,fallback_bary,fallback_point,
        fallback_skin_idx,fallback_skin_w,fallback_region,
        projection_face,projection_bary,projection_depth,body_diag,np
    )
    emit(
        "phase",
        phase="project_mhr_correspondence",
        progress=1.0,
        projected_controllers=int(np.sum(binding_source==1)),
        fallback_controllers=int(np.sum(binding_source==0)),
    )

    observed_mechanical={
        key:interpolate_vertex_field_for_bindings(
            bind_face,bind_bary,bind,faces,value,np
        )
        for key,value in mechanical_fields.items()
    }

    offset=opos-bind_point
    okind=np.asarray([0 if int(x) in BODY_LABELS else 1 if int(x) in SHELL_LABELS else 2 for x in olab],dtype=np.uint8)
    emit("phase",phase="bind_observed_surface",progress=1.0)

    # Scale is applied only after correspondence/binding so the UV/camera-space
    # association remains unchanged. Uniform scaling about the camera origin
    # preserves projection while locking all physical lengths to meters.
    body*=global_scale; soft*=global_scale; core*=global_scale; anchor*=global_scale
    radius*=global_scale; joints*=global_scale; local_offset*=global_scale; bone_length*=global_scale
    opos*=global_scale; bind_point*=global_scale; offset*=global_scale

    out=Path(args.output_dir); out.mkdir(parents=True,exist_ok=True)
    np.savez_compressed(out/"physics_proxy.npz",
        body_surface=body.astype(np.float32),body_soft=soft.astype(np.float32),body_core=core.astype(np.float32),
        body_core_anchor=anchor.astype(np.float32),body_core_direction=direction.astype(np.float16),body_core_radius=radius,
        body_region=body_regions,body_soft_fraction=soft_frac.astype(np.float16),body_core_fraction=core_frac.astype(np.float16),
        body_mechanical_structural_attachment=mechanical_fields["structural_attachment"].astype(np.float16),
        body_mechanical_jaw_attachment=mechanical_fields["jaw_attachment"].astype(np.float16),
        body_mechanical_softness=mechanical_fields["softness"].astype(np.float16),
        body_mechanical_sliding=mechanical_fields["sliding"].astype(np.float16),
        body_mechanical_volume_preservation=mechanical_fields["volume_preservation"].astype(np.float16),
        body_mechanical_damping=mechanical_fields["damping"].astype(np.float16),
        body_mechanical_max_displacement_fraction=mechanical_fields["max_displacement_fraction"].astype(np.float16),
        body_mass_weight=mass,body_faces=faces,body_edges=edges,body_skin_indices=skin_idx,body_skin_weights=skin_w.astype(np.float16),
        mhr_projection_triangle=projection_face,mhr_projection_barycentric=projection_bary.astype(np.float16),
        mhr_projection_depth=projection_depth.astype(np.float32),
        joint_positions=joints.astype(np.float32),joint_global_rotations=global_rot,joint_local_rotations=local_rot,
        joint_local_rest_offset=local_offset,joint_bone_length=bone_length,joint_parent=parents,joint_physics_parent=physics_parent,
        joint_structural_mask=structural.astype(np.uint8),joint_region=joint_regions,joint_mass_fraction=joint_mass.astype(np.float32),
        observed_position=opos,observed_uv=ouv,observed_normal_phys=onormal.astype(np.float16),observed_semantic_label=olab,
        observed_geometry_confidence=oconf.astype(np.float16),observed_priority=priority.astype(np.float16),observed_kind=okind,
        observed_body_bind_vertex=bind,observed_body_bind_face=bind_face,
        observed_body_bind_barycentric=bind_bary.astype(np.float16),
        observed_body_bind_point=bind_point.astype(np.float32),
        observed_body_region=oregion,observed_skin_indices=oskin_idx,
        observed_skin_weights=oskin_w.astype(np.float16),observed_rest_offset=offset.astype(np.float32),
        observed_binding_source=binding_source,
        observed_correspondence_confidence=correspondence_confidence.astype(np.float16),
        observed_mechanical_structural_attachment=observed_mechanical["structural_attachment"].astype(np.float16),
        observed_mechanical_jaw_attachment=observed_mechanical["jaw_attachment"].astype(np.float16),
        observed_mechanical_softness=observed_mechanical["softness"].astype(np.float16),
        observed_mechanical_sliding=observed_mechanical["sliding"].astype(np.float16),
        observed_mechanical_volume_preservation=observed_mechanical["volume_preservation"].astype(np.float16),
        observed_mechanical_damping=observed_mechanical["damping"].astype(np.float16),
        observed_mechanical_max_displacement_fraction=observed_mechanical["max_displacement_fraction"].astype(np.float16))

    unknown=int(np.sum(body_regions==REGION_UNKNOWN)); structural_count=int(np.sum(structural))
    metadata={
        "schema":"sphysics.physics_proxy.v1","mhr_lod":args.lod,
        "scale":scale_meta,"body_vertex_count":len(body),"body_face_count":len(faces),
        "body_edge_count":len(edges),"joint_count":len(names),"structural_joint_count":structural_count,
        "observed_controller_count":len(selected),"observed_controller_cell_px":effective,
        "correspondence":{
            "method":"source_camera_mhr_zbuffer_then_fallback",
            "projected_controller_count":int(np.sum(binding_source==1)),
            "fallback_controller_count":int(np.sum(binding_source==0)),
            "mean_confidence":float(np.mean(correspondence_confidence)) if len(correspondence_confidence) else 0.0,
            "raster_size_hw":[raster_h,raster_w],
            "perspective_correct_barycentrics":True,
        },
        "mechanical_profile":{
            "source":mechanical_profile_source,
            "fields":[
                "structural_attachment","jaw_attachment","softness","sliding",
                "volume_preservation","damping","max_displacement_fraction"
            ],
            "note":"Dimensionless MHR-rig-derived simulation priors, not anatomical measurements."
        },
        "observed_kind_counts":{"body":int(np.sum(okind==0)),"shell":int(np.sum(okind==1)),"other":int(np.sum(okind==2))},
        "region_names":REGION_NAMES,"body_region_counts":{REGION_NAMES[i]:int(np.sum(body_regions==i)) for i in range(len(REGION_NAMES))},
        "joint_names":names,
        "layer_profiles":{REGION_NAMES[i]:{"surface_to_soft_fraction_of_core_radius":float(LAYER_PROFILE[i][0]),"surface_to_core_fraction_of_core_radius":float(LAYER_PROFILE[i][1])} for i in range(len(REGION_NAMES))},
        "mass_model":{"type":"normalized_area_times_core_radius","note":"Total mass is assigned later; tessellation density does not set physical mass."},
        "notes":[
            "MHR low-LOD envelope is the complete body proxy, including occluded/backside regions.",
            "Observed controllers first use source-camera MHR z-buffer projection with perspective-correct barycentrics; semantic/UV nearest binding is fallback only where no projected MHR triangle is visible.",
            "Barycentric skin weights are interpolated from the bound triangle; the legacy nearest-vertex index is retained only as a coarse/debug reference.",
            "Sapiens observed controllers bind visible geometry to the MHR structure; they do not invent hidden anatomy.",
            "Surface/Soft/Core depths are dimensionless simulation priors by body region, not anatomical measurements.",
            "Facial micro/helper/twist joints are collapsed only for mechanical core anchoring; raw MHR skin weights remain available to generate continuous facial mechanical priors.",
            "Cheek/lip/ear/nose/jaw behavior is inferred from canonical MHR rig influences, not redetected from the source image.",
            "Clothing/hair/shoes are shell controllers and are not converted into body Soft/Core thickness."
        ],
        "quality_flags":[]
    }
    if unknown/max(1,len(body_regions))>0.20: metadata["quality_flags"].append("many_mhr_vertices_have_unknown_physics_region")
    if structural_count<10: metadata["quality_flags"].append("too_few_structural_joints_detected")
    (out/"physics_proxy.json").write_text(json.dumps(metadata,indent=2),encoding="utf-8")
    emit("physics_proxy_complete",body_vertices=len(body),structural_joints=structural_count,observed_controllers=len(selected),
         quality="ok" if not metadata["quality_flags"] else "warning",flags=metadata["quality_flags"])
    return 0


if __name__=="__main__":
    raise SystemExit(main())
