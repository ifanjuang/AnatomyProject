"""Three-node binding, little endian, 8 bytes per Gaussian."""
import math
import struct

RECORD = struct.Struct("<3H2B")

def pack(indices, weights, node_count):
    if not 1 <= node_count <= 65536 or len(indices) != 3 or len(weights) != 3:
        raise ValueError("Invalid binding dimensions")
    if any(type(i) is not int or not 0 <= i < node_count for i in indices):
        raise ValueError("Invalid node index")
    if any(not math.isfinite(w) or w < 0 for w in weights):
        raise ValueError("Invalid weight")
    total = math.fsum(weights)
    if total <= 0:
        raise ValueError("Zero weight")
    scaled = [255*(w/total) for w in weights]
    q = [math.floor(w) for w in scaled]
    for i in sorted(range(3), key=lambda i: (-(scaled[i]-q[i]), i))[:255-sum(q)]:
        q[i] += 1
    return RECORD.pack(*indices, *q[:2])

def unpack(record, node_count):
    if not 1 <= node_count <= 65536:
        raise ValueError("Invalid node count")
    a,b,c,u,v = RECORD.unpack(record)
    if max(a,b,c) >= node_count or u+v > 255:
        raise ValueError("Invalid packed binding")
    return (a,b,c), (u/255,v/255,(255-u-v)/255)

def validate_stream(stream, gaussian_count, node_count):
    if gaussian_count <= 0:
        raise ValueError("Invalid Gaussian count")
    for _ in range(gaussian_count):
        record = stream.read(RECORD.size)
        if len(record) != RECORD.size:
            raise ValueError("Truncated bindings")
        unpack(record,node_count)
    if stream.read(1):
        raise ValueError("Trailing binding data")
