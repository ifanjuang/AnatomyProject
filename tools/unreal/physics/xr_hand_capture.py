"""Versioned raw hand capture/replay contract, independent of headset and solver.

JSONL: one header followed by consecutive dual-hand frames. Coordinates are
right-handed Y-up meters in a declared capture space, not implicit asset space.
No poses are invented, no optical/controller sources are blended.
"""
from pathlib import Path
import json
import numpy as np
from xr_hand_proxy import build_hand
from xr_hand_contact import transform_capsules, interpolate

SCHEMA="gs.xr_hand_capture.v1"
SOURCES={"optical","controller_estimated","runtime_unclassified","synthetic"}
HEADER={"schema","space","basis","units"}
FRAME={"seq","time_ns","epoch","left","right"}
HAND={"source","joints"}
JOINT={"p","q","r"}
MAX_GAP_NS=100_000_000


def _integer(x):
    return type(x) is int and x>=0


def _vec(x,n):
    if not isinstance(x,list) or len(x)!=n or any(type(v) not in (int,float) for v in x):
        raise ValueError("Invalid vector")
    a=np.asarray(x,dtype=float)
    if not np.isfinite(a).all():
        raise ValueError("Nonfinite vector")
    return a


def validate_header(h):
    if (not isinstance(h,dict) or set(h)!=HEADER or h["schema"]!=SCHEMA
            or h["basis"]!="right_handed_y_up" or h["units"]!="m"
            or h["space"] not in ("capture_world","asset_local")):
        raise ValueError("Invalid capture header")
    return h


def validate_hand(h):
    if h is None:
        return None
    if not isinstance(h,dict) or set(h)!=HAND or h["source"] not in SOURCES:
        raise ValueError("Invalid hand source")
    j=h["joints"]
    if not isinstance(j,list) or len(j)!=26:
        raise ValueError("Expected 26 ordered OpenXR joints")
    for v in j:
        if v is None:
            continue
        if not isinstance(v,dict) or set(v)!=JOINT:
            raise ValueError("Invalid joint fields")
        _vec(v["p"],3)
        if v["q"] is not None:
            q=_vec(v["q"],4)
            if abs(np.linalg.norm(q)-1)>1e-4:
                raise ValueError("Quaternion xyzw must be unit length")
        if v["r"] is not None and (type(v["r"]) not in (int,float)
                or not np.isfinite(v["r"]) or not 0<v["r"]<=.05):
            raise ValueError("Invalid radius in meters")
    return h


def validate_frame(f,prev=None):
    if (not isinstance(f,dict) or set(f)!=FRAME
            or not all(_integer(f[k]) for k in ("seq","time_ns","epoch"))):
        raise ValueError("Invalid frame")
    if prev is None:
        if f["seq"]!=0:
            raise ValueError("Capture must start at sequence zero")
    elif (f["seq"]!=prev["seq"]+1 or f["time_ns"]<=prev["time_ns"]
          or f["epoch"]<prev["epoch"]):
        raise ValueError("Sequence, timestamp or epoch discontinuity")
    validate_hand(f["left"])
    validate_hand(f["right"])
    return f


def _reject_constant(s):
    raise ValueError("Nonfinite JSON constant: "+s)


def _unique_pairs(pairs):
    out={}
    for k,v in pairs:
        if k in out:
            raise ValueError("Duplicate JSON key")
        out[k]=v
    return out


def _parse(line):
    return json.loads(line,parse_constant=_reject_constant,object_pairs_hook=_unique_pairs)


def read_capture(path):
    """Read strict JSONL. Reject truncated records; empty captures invalid."""
    with Path(path).open("r",encoding="utf-8") as file:
        header=validate_header(_parse(file.readline()))
        frames=[]
        for line in file:
            frames.append(validate_frame(_parse(line),frames[-1] if frames else None))
    if not frames:
        raise ValueError("Empty capture")
    return header,frames


def write_capture(path,header,frames):
    validate_header(header)
    frames=list(frames)
    if not frames:
        raise ValueError("Empty capture")
    prev=None
    for f in frames:
        prev=validate_frame(f,prev)
    with Path(path).open("x",encoding="utf-8",newline="\n") as file:
        for record in [header,*frames]:
            file.write(json.dumps(record,separators=(",",":"),allow_nan=False)+"\n")


def proxies(frame,side):
    h=frame[side]
    if h is None:
        return ()
    p=np.zeros((26,3))
    r=np.zeros(26)
    valid=np.zeros(26,bool)
    for i,j in enumerate(h["joints"]):
        if j is not None and j["r"] is not None:
            p[i],r[i],valid[i]=j["p"],j["r"],True
    return build_hand(side,p,r,valid)


def replay_intervals(header,frames,*,basis=None,origin=None,meters_per_unit=1.,
                     max_gap_ns=MAX_GAP_NS,**policy):
    """Yield per-interval bounded samples in asset-local meters.

    Missing hand/source changes/recenter or a long gap disable contact.
    Capture-world replay requires an explicit fixed placement transform.
    A moving asset needs an external synchronized placement capture, not
    currently supported. Output is diagnostic, not continuous collision.
    """
    validate_header(header)
    if type(max_gap_ns) is not int or max_gap_ns<=0:
        raise ValueError("Invalid gap")
    if header["space"]=="capture_world":
        if basis is None or origin is None:
            raise ValueError("Explicit capture-world to asset transform required")
    elif basis is not None or origin is not None or meters_per_unit!=1.:
        raise ValueError("Do not transform asset-local capture twice")
    prev=None
    for f in frames:
        validate_frame(f,prev)
        if prev is not None:
            gap=f["time_ns"]-prev["time_ns"]
            a,b=[],[]
            stable=prev["epoch"]==f["epoch"] and gap<=max_gap_ns
            for side in ("left","right"):
                u,v=prev[side],f[side]
                pa,pb=proxies(prev,side),proxies(f,side)
                # Source switch is a discontinuity even with identical poses.
                if u is None or v is None or u["source"]!=v["source"]:
                    a.extend(pa)
                    # Explicitly suppress current IDs on source transition.
                    # Include them in diagnostic discontinuities separately.
                    continue
                a.extend(pa)
                b.extend(pb)
            if basis is not None:
                a=transform_capsules(a,basis,origin,meters_per_unit)
                b=transform_capsules(b,basis,origin,meters_per_unit)
            samples,dropped=interpolate(a,b,gap*1e-9,same_epoch=stable,**policy)
            # Include newly acquired and source-switched current IDs.
            ignored=set(dropped)
            for side in ("left","right"):
                u,v=prev[side],f[side]
                if u is None or v is None or u["source"]!=v["source"]:
                    ignored.update(p.primitive_id for p in proxies(f,side))
            yield dict(seq=f["seq"],time_ns=f["time_ns"],dt=gap*1e-9,
                       samples=samples if stable else [],discarded=tuple(sorted(ignored)),
                       gap_or_epoch_reset=not stable)
        prev=f
