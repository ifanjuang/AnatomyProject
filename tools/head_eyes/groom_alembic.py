"""Écrit des mèches dans un fichier Alembic (conteneur Ogawa) que l'importeur Groom d'Unreal Engine 5 lit.

Le conteneur est porté de l'exportateur de mesh-2-hair (vibegameengine/mesh-2-hair, licence MIT).
Repère attendu : centimètres, Z vers le haut. NumPy suffit.
"""

import hashlib
import struct

import numpy as np

EMPTY = 1 << 63
BOOL, U8, I16, I32, F32, F64 = 0, 1, 4, 6, 10, 11
CURVE = "schema=AbcGeom_Curve_v2;schemaBaseType=AbcGeom_GeomBase_v1"
XFORM = "schema=AbcGeom_Xform_v3"


def _key(*parts):
    return hashlib.md5(b"".join(parts), usedforsecurity=False).digest()


def _header(prop):
    name, meta = prop["name"].encode(), prop["meta"].encode()
    out = struct.pack("<I", prop["flags"] | (0xFF << 20 if meta else 0))
    out += b"\x01" if prop["flags"] else b""
    out += bytes([len(name)]) + name
    return out + (bytes([len(meta)]) + meta if meta else b"")


class _Writer:
    def __init__(self, stream):
        self.stream = stream
        stream.write(b"Ogawa\x00\x00\x01" + bytes(8))

    def data(self, *parts):
        size = sum(map(len, parts))
        if not size:
            return EMPTY
        start = self.stream.tell()
        self.stream.write(struct.pack("<Q", size))
        for part in parts:
            self.stream.write(part)
        return start | EMPTY

    def group(self, children):
        if not children:
            return 0
        start = self.stream.tell()
        self.stream.write(struct.pack(f"<{len(children) + 1}Q", len(children), *children))
        return start

    def leaf(self, name, pod, extent, raw, array=False, meta=""):
        key = _key(raw)
        sample = self.data(key, raw)
        flags = (extent << 12) | (pod << 4) | 0xC00 | (2 if array else 1)
        pointer = self.group([sample, EMPTY] if array else [sample])
        return {"name": name, "flags": flags, "meta": meta, "pointer": pointer, "key": key}

    def compound(self, name, children, meta=""):
        headers = b"".join(map(_header, children))
        pointers = [child["pointer"] for child in children]
        if pointers:
            pointers.append(self.data(headers))
        key = _key(headers, *(child["key"] for child in children))
        return {"name": name, "flags": 0, "meta": meta, "pointer": self.group(pointers), "key": key}

    def object(self, name, meta, properties, children=()):
        headers = b"".join(child["header"] for child in children)
        child_key = _key(headers, *(child["key"] for child in children))
        tail = self.data(headers, properties["key"], child_key)
        pointer = self.group([properties["pointer"], *(c["pointer"] for c in children), tail])
        name_, meta_ = name.encode(), meta.encode()
        header = struct.pack("<I", len(name_)) + name_
        header += b"\xff" + struct.pack("<I", len(meta_)) + meta_ if meta_ else b"\0"
        return {"header": header, "pointer": pointer, "key": _key(properties["key"], child_key)}


def _curves(writer, name, points, guide, ids, root_uv, width, color):
    count, length = points.shape[:2]

    def attribute(label, values, scope, pod=F32, extent=1):
        kind = "int32_t" if pod == I32 else "float32_t"
        vector = "interpretation=vector;" if extent > 1 else ""
        meta = f"arrayExtent=1;geoScope={scope};{vector}isGeomParam=true;podExtent={extent};podName={kind}"
        dtype = "<i4" if pod == I32 else "<f4"
        return writer.leaf(label, pod, extent, np.asarray(values, dtype).tobytes(), True, meta)

    widths = attribute("groom_width", width, "vtx")
    attributes = writer.compound(".arbGeomParams", [
        attribute("groom_guide", np.full(count, guide), "uni", I32),
        attribute("groom_group_id", np.zeros(count), "uni", I32),
        attribute("groom_id", ids, "uni", I32),
        attribute("groom_root_uv", root_uv, "uni", F32, 2),
        widths,
        attribute("groom_color", color, "vtx", F32, 3),
    ])
    bounds = np.r_[points.min((0, 1)), points.max((0, 1))].astype("<f8").tobytes()
    geometry = writer.compound(".geom", [
        writer.leaf(".selfBnds", F64, 6, bounds, meta="interpretation=box"),
        writer.leaf("P", F32, 3, np.asarray(points, "<f4").tobytes(), True, "geoScope=vtx;interpretation=point"),
        writer.leaf("nVertices", I32, 1, np.full(count, length, "<i4").tobytes(), True),
        writer.leaf("curveBasisAndType", U8, 4, bytes([1, 0, 0, 0])),
        {**widths, "name": "width"},
        attributes,
    ], CURVE)
    return writer.object(name, f"{CURVE};schemaObjTitle=AbcGeom_Curve_v2:.geom", writer.compound("", [geometry]))


def write_groom(path, points, guides, root_uv, width, color):
    """`points` (mèches, points, 3) en cm ; `guides` indices des mèches guides ; `width` cm ; `color` linéaire."""
    points, guides = np.asarray(points, float), np.asarray(guides, int)
    if points.ndim != 3 or points.shape[2] != 3 or not np.isfinite(points).all():
        raise ValueError("points doit être fini, de forme (mèches, points, 3)")
    count = len(points)
    root_uv, width, color = np.asarray(root_uv), np.asarray(width), np.asarray(color)
    if root_uv.shape != (count, 2) or width.shape != points.shape[:2] or color.shape != points.shape:
        raise ValueError("root_uv, width ou color ne correspond pas aux mèches")
    if not len(guides):
        raise ValueError("il faut au moins une mèche guide")
    with open(path, "wb") as stream:
        w = _Writer(stream)
        children = [
            _curves(w, "Guides", points[guides], 1, np.arange(len(guides)) + count,
                    root_uv[guides], width[guides], color[guides]),
            _curves(w, "RenderStrands", points, 0, np.arange(count), root_uv, width, color),
        ]
        versions = w.compound(".userProperties", [
            w.leaf("groom_version_major", I16, 1, struct.pack("<h", 1)),
            w.leaf("groom_version_minor", I16, 1, struct.pack("<h", 5)),
        ])
        xform = w.compound(".xform", [
            w.leaf(".inherits", BOOL, 1, b"\x01"),
            w.leaf(".ops", U8, 1, b"\x30"),
            w.leaf(".vals", F64, 16, np.eye(4).astype("<f8").tobytes()),
            versions,
        ], XFORM)
        groom = w.object("Groom", f"{XFORM};schemaObjTitle=AbcGeom_Xform_v3:.xform",
                         w.compound("", [xform]), children)
        top = w.object("", "", w.compound("", []), [groom])
        archive = w.group([
            w.data(struct.pack("<i", 0)), w.data(struct.pack("<i", 10809)), top["pointer"],
            w.data(b"_ai_Application=head_eyes"), w.data(struct.pack("<IdId", 1, 1.0, 1, 0.0)), EMPTY,
        ])
        stream.seek(0)
        stream.write(b"Ogawa\xff\x00\x01" + struct.pack("<Q", archive))
