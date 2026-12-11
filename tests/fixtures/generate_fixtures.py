#!/usr/bin/env python3
"""Generate deterministic Gaussian PLY/SPZ fixtures; Python standard library only."""
import gzip
import json
import math
import struct
from pathlib import Path

OUT = Path(__file__).resolve().parent / "generated"
POINTS = [(1., 2., 3.), (-2., .5, 1.), (.25, -1., 2.)]
ODD_X = {2, 3, 6, 9, 12, 14}  # excludes DC

def ply(degree, mixed=False, crlf=False, drop=(), trailing_element=False, leading_element=False):
    n = (degree + 1)**2 - 1
    names = ["x","y","z","f_dc_0","f_dc_1","f_dc_2","opacity",
             "scale_0","scale_1","scale_2","rot_0","rot_1","rot_2","rot_3"]
    names += [f"f_rest_{i}" for i in range(3*n)]
    names = [x for x in names if x not in drop]
    props = ["property float " + x for x in names]
    if mixed:
        props.insert(1, "property uchar marker")
    lines = ["ply","format binary_little_endian 1.0"]
    if leading_element:
        lines.append("element extrinsic 16")
    lines += [f"element vertex {len(POINTS)}", *props]
    if trailing_element:
        lines.append("element extrinsic 16")
    lines.append("end_header")
    sep = "\r\n" if crlf else "\n"
    data = bytearray((sep.join(lines)+sep).encode("ascii"))
    if leading_element:
        data.extend(struct.pack("<"+"f"*16, *range(16)))
    for i,p in enumerate(POINTS):
        vals = [*p,.1,.2,.3,2.,-2.,-3.,-4.,1.,0.,0.,0.]
        vals = [v for v,nm in zip(vals, [x for x in ["x","y","z","f_dc_0","f_dc_1","f_dc_2","opacity","scale_0","scale_1","scale_2","rot_0","rot_1","rot_2","rot_3"]]) if nm not in drop]
        vals += [(c+1)*.1 + (j+1)*.001 for c in range(3) for j in range(n)]
        if mixed:
            data.extend(struct.pack("<fB", vals[0], 231))
            data.extend(struct.pack("<"+"f"*(len(vals)-1),*vals[1:]))
        else:
            data.extend(struct.pack("<"+"f"*len(vals),*vals))
    if trailing_element:
        data.extend(struct.pack("<"+"f"*16, *range(16)))
    return bytes(data)

def pack_q(q):
    largest = max(range(4),key=lambda i:abs(q[i]))
    sign = -1 if q[largest]<0 else 1
    word = largest
    for i,v in enumerate(q):
        if i==largest: continue
        v *= sign
        mag = min(511, int(abs(v)*math.sqrt(2)*511+.5))
        word = (word<<10) | ((v<0)<<9) | mag
    return struct.pack("<I",word)

def spz(version, degree):
    n=(degree+1)**2-1
    qs=[(0.,0.,0.,1.),(.8,-.6,0.,0.),(0.,.6,-.8,0.)]
    header=struct.pack("<IIIBBBB",0x5053474e,version,len(POINTS),degree,12,0,0)
    pos=b"".join(int(v*4096).to_bytes(3,"little",signed=True) for p in POINTS for v in p)
    alpha=bytes([180,200,220])
    color=bytes([130,140,150]*3)
    scale=bytes([128,112,96]*3)
    if version==3:
        rot=b"".join(pack_q(q) for q in qs)
    else:
        rot=bytes(max(0,min(255,int((v+1)*127.5+.5))) for q in qs for v in q[:3])
    sh=bytes(128+((j*7+c*11+i*3)%61)-30 for i in range(3) for j in range(n) for c in range(3))
    return header+pos+alpha+color+scale+rot+sh

def main():
    OUT.mkdir(exist_ok=True)
    manifest={"coordinate_policy":"existing Unity X reflection; source conventions still require reference validation","positions_source":POINTS,"positions_mirror_x":[[-x,y,z] for x,y,z in POINTS],"odd_sh_indices_excluding_dc":sorted(ODD_X),"fixtures":[]}
    def write(name,data,valid,**meta):
        (OUT/name).write_bytes(data)
        manifest["fixtures"].append(dict(file=name,valid=valid,**meta))
    for d in range(4):
        write(f"sh{d}.ply",ply(d),True,degree=d,count=3)
        for v in (2,3):
            write(f"v{v}_sh{d}.spz",gzip.compress(spz(v,d),mtime=0),True,degree=d,count=3)
    write("mixed_crlf.ply",ply(2,True,True),True,degree=2,count=3)
    # SHARP-like layout: extra element AFTER the vertex data must be ignored (expected: 3 splats).
    write("sharp_trailing_element.ply",ply(0,trailing_element=True),True,degree=0,count=3)
    # Expected rejections under the strict runtime parser.
    write("missing_f_dc.ply",ply(0,drop=("f_dc_0","f_dc_1","f_dc_2")),False)
    write("nonempty_element_before_vertex.ply",ply(0,leading_element=True),False)
    write("truncated.ply",ply(3)[:-1],False)
    write("missing_sh.ply",ply(1).replace(b"f_rest_8",b"f_rest_9"),False)
    write("truncated.spz",gzip.compress(spz(3,3)[:-1],mtime=0),False)
    write("trailing.spz",gzip.compress(spz(3,0)+b"x",mtime=0),False)
    bad=bytearray(spz(3,0));bad[13]=31
    write("invalid_fraction.spz",gzip.compress(bad,mtime=0),False)
    (OUT/"manifest.json").write_text(json.dumps(manifest,indent=2)+"\n")
    print(f"Generated {len(manifest['fixtures'])} fixtures in {OUT}")

if __name__=="__main__":
    main()
