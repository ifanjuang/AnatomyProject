"""Validate decoded source row identity and SplatTransform merge lineage.

No geometric nearest-neighbor matching. Indices must originate from the
actual decoder/reorder or the actual decimator's emission order.
"""
import numpy as np


def _sha(s):
    if not isinstance(s,str) or len(s)!=64 or any(c not in "0123456789abcdef" for c in s):
        raise ValueError("Invalid source geometry SHA256")
    return s


def _ints(a,name):
    a=np.asarray(a)
    if a.ndim!=1 or a.dtype.kind not in "iu":
        raise ValueError("Expected integer vector: "+name)
    if a.dtype.kind=="u" and np.any(a>np.iinfo(np.int64).max):
        raise ValueError("Index exceeds int64: "+name)
    return a.astype(np.int64,copy=False)


def packed_rows(source_sha256, expected_sha256, packed_to_source, count):
    """Return actual packed-to-source and inverse permutation.

    Digest and permutation checks do not prove the renderer actually used
    the provided mapping: the importer must capture it before mutation.
    """
    if _sha(source_sha256)!=_sha(expected_sha256):
        raise ValueError("Source geometry mismatch")
    if type(count) is not int or count<1:
        raise ValueError("Invalid source row count")
    p=_ints(packed_to_source,"packed_to_source")
    if len(p)!=count or np.any(p<0) or np.any(p>=count) or len(np.unique(p))!=count:
        raise ValueError("Not a complete source row permutation")
    inv=np.empty(count,dtype=np.int64)
    inv[p]=np.arange(count,dtype=np.int64)
    return p.copy(),inv


def emission_lineage(order,group_offsets,group_members,member_group,group_min,keys):
    """Pinned SplatTransform 3.13.1 merge-stream emission, one generation.

    order is the actual traversal of owned rows (blocks concatenated).
    CSR output lists the *input generation row indices* per emitted row.
    Cross-key and unknown-key merges fail. A survivor always has one member.
    This validates a captured selection; does not execute SplatTransform.
    """
    g=_ints(member_group,"member_group")
    n=len(g)
    order,_=packed_rows("0"*64,"0"*64,order,n)
    off=_ints(group_offsets,"group_offsets")
    members=_ints(group_members,"group_members")
    mins=_ints(group_min,"group_min")
    k=np.asarray(keys)
    G=len(mins)
    if (k.shape!=(n,4) or k.dtype.kind!="i" or len(off)!=G+1
            or off[0]!=0 or off[-1]!=len(members) or np.any(np.diff(off)<2)
            or np.any(members<0) or np.any(members>=n)
            or len(np.unique(members))!=len(members)
            or np.any(g< -1) or np.any(g>=G)):
        raise ValueError("Invalid selection CSR")
    expected=np.full(n,-1,dtype=np.int64)
    for i in range(G):
        m=members[off[i]:off[i+1]]
        if mins[i]!=m.min():
            raise ValueError("Invalid group minimum")
        if np.any(k[m]<0) or not np.all(k[m]==k[m[0]]):
            raise ValueError("Mechanically incompatible merge group")
        expected[m]=i
    if not np.array_equal(expected,g):
        raise ValueError("Group membership mismatch")
    out_members=np.empty(n,dtype=np.int64)
    out_offsets=[0]
    out_keys=[]
    written=0
    for row in order:
        group=g[row]
        if group<0:
            m=np.array([row],dtype=np.int64)
        elif row==mins[group]:
            m=members[off[group]:off[group+1]]
        else:
            continue
        out_members[written:written+len(m)]=m
        written+=len(m)
        out_offsets.append(written)
        out_keys.append(k[row])
    if written!=n:
        raise ValueError("Incomplete emission")
    return np.array(out_offsets,dtype=np.int64),out_members,np.asarray(out_keys,dtype=k.dtype)


def compose_lineage(previous_offsets,previous_source_rows,offsets,members):
    """Compose generation CSR maps without guessing identity after merge.

    Both stages are exact partitions. Output remains in emitted row order.
    Use only offline diagnostics; materializing every level costs O(N*levels).
    """
    po=_ints(previous_offsets,"previous_offsets")
    ps=_ints(previous_source_rows,"previous_source_rows")
    o=_ints(offsets,"offsets")
    m=_ints(members,"members")
    if (len(po)<2 or len(o)<2 or po[0]!=0 or o[0]!=0
            or po[-1]!=len(ps) or o[-1]!=len(m)
            or np.any(np.diff(po)<=0) or np.any(np.diff(o)<=0)):
        raise ValueError("Invalid lineage CSR")
    packed_rows("0"*64,"0"*64,ps,len(ps))
    packed_rows("0"*64,"0"*64,m,len(po)-1)
    result=np.empty(len(ps),dtype=np.int64)
    result_offsets=[0]
    pos=0
    for a,b in zip(o[:-1],o[1:]):
        for row in m[a:b]:
            chunk=ps[po[row]:po[row+1]]
            result[pos:pos+len(chunk)]=chunk
            pos+=len(chunk)
        result_offsets.append(pos)
    return np.array(result_offsets,dtype=np.int64),result
