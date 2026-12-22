"""Ecrit un fichier Alembic (.abc, Ogawa) de cheveux pour l'importeur Groom d'Unreal 5. numpy seul.
Schema des attributs : https://dev.epicgames.com/documentation/en-us/unreal-engine/using-alembic-for-grooms-in-unreal-engine
Conteneur Ogawa porte de mesh-2-hair (vibegameengine, licence MIT)."""
import struct, hashlib, numpy as np
BIT = 1 << 63; I32, F32, F64, U8, I16, BOOL = 6, 10, 11, 1, 4, 0
CURVE = 'schema=AbcGeom_Curve_v2;schemaBaseType=AbcGeom_GeomBase_v1'; XF = 'schema=AbcGeom_Xform_v3'
cle = lambda *b: hashlib.md5(b''.join(b)).digest()


class Ecrivain:
    def __init__(self, f): self.f = f; f.write(b'Ogawa\x00\x00\x01' + b'\0' * 8)
    def data(self, *b):
        n = sum(map(len, b))
        if not n: return BIT
        a = self.f.tell(); self.f.write(struct.pack('<Q', n)); [self.f.write(x) for x in b]; return a | BIT
    def groupe(self, e):
        if not e: return 0
        a = self.f.tell(); self.f.write(struct.pack(f'<{len(e) + 1}Q', len(e), *e)); return a
    def feuille(self, nom, pod, ext, brut, tab=False, meta=''):
        k = cle(brut); s = self.data(k, brut); return dict(nom=nom, fl=(ext << 12) | (pod << 4) | 0xC00 | (2 if tab else 1), meta=meta, p=self.groupe([s, BIT] if tab else [s]), k=k)
    def compose(self, nom, enf, meta=''):
        h = b''.join(entete(c) for c in enf); e = [c['p'] for c in enf]
        if e: e.append(self.data(h))
        return dict(nom=nom, fl=0, meta=meta, p=self.groupe(e), k=cle(h, *(c['k'] for c in enf)))
    def objet(self, nom, meta, props, enf=()):
        h = b''.join(c['h'] for c in enf); ck = cle(h, *(c['k'] for c in enf)); p = self.groupe([props['p'], *(c['p'] for c in enf), self.data(h, props['k'], ck)]); n, m = nom.encode(), meta.encode()
        return dict(h=struct.pack('<I', len(n)) + n + (b'\xff' + struct.pack('<I', len(m)) + m if m else b'\0'), p=p, k=cle(props['k'], ck))


def entete(c):
    n, m = c['nom'].encode(), c['meta'].encode(); return struct.pack('<I', c['fl'] | (0xff << 20 if m else 0)) + (b'\x01' if c['fl'] else b'') + bytes([len(n)]) + n + (bytes([len(m)]) + m if m else b'')


def courbes(w, nom, P, guide, ident, uv, larg, rgb):
    """P (n, t, 3)"""
    n, t = P.shape[:2]
    def gp(nm, a, sc, pod=F32, ext=1): return w.feuille(nm, pod, ext, np.ascontiguousarray(a).tobytes(), True, f"arrayExtent=1;geoScope={sc};{'interpretation=vector;' if ext > 1 else ''}isGeomParam=true;podExtent={ext};podName={'int32_t' if pod == I32 else 'float32_t'}")
    i = lambda v: np.broadcast_to(np.asarray(v, np.int32), n).astype('<i4'); f = lambda a: np.asarray(a, '<f4'); lg = gp('groom_width', f(larg), 'vtx')
    arb = w.compose('.arbGeomParams', [gp('groom_guide', i(guide), 'uni', I32), gp('groom_group_id', i(0), 'uni', I32), gp('groom_id', i(ident), 'uni', I32), gp('groom_root_uv', f(uv), 'uni', F32, 2), lg, gp('groom_color', f(rgb), 'vtx', F32, 3)])
    b = np.r_[P.min((0, 1)), P.max((0, 1))].astype('<f8')
    g = w.compose('.geom', [w.feuille('.selfBnds', F64, 6, b.tobytes(), False, 'interpretation=box'), w.feuille('P', F32, 3, f(P).tobytes(), True, 'geoScope=vtx;interpretation=point'), w.feuille('nVertices', I32, 1, i(t).tobytes(), True), w.feuille('curveBasisAndType', U8, 4, bytes([1, 0, 0, 0])), {**lg, 'nom': 'width'}, arb], CURVE)
    return w.objet(nom, f'{CURVE};schemaObjTitle=AbcGeom_Curve_v2:.geom', w.compose('', [g]))


def ecrire(chemin, P, guides, uv, larg, rgb):
    """P (n, t, 3) deja en cm, repere Unreal ; guides : indices des meches guides"""
    with open(chemin, 'wb') as f:
        w = Ecrivain(f); g = np.asarray(guides); n = len(P)
        enf = [courbes(w, 'Guides', P[g], 1, np.arange(len(g)) + n, uv[g], larg[g], rgb[g]), courbes(w, 'RenderStrands', P, 0, np.arange(n), uv, larg, rgb)]
        us = w.compose('.userProperties', [w.feuille('groom_version_major', I16, 1, struct.pack('<h', 1)), w.feuille('groom_version_minor', I16, 1, struct.pack('<h', 5))])
        x = w.compose('.xform', [w.feuille('.inherits', BOOL, 1, b'\x01'), w.feuille('.ops', U8, 1, b'\x30'), w.feuille('.vals', F64, 16, np.eye(4).astype('<f8').tobytes()), us], XF)
        top = w.objet('', '', w.compose('', []), [w.objet('Groom', f'{XF};schemaObjTitle=AbcGeom_Xform_v3:.xform', w.compose('', [x]), enf)])
        ar = w.groupe([w.data(struct.pack('<i', 0)), w.data(struct.pack('<i', 10809)), top['p'], w.data(b'_ai_Application=Face3D;_ai_Description=cheveux (cm, repere Unreal)'), w.data(struct.pack('<IdId', 1, 1., 1, 0.)), BIT])
        f.seek(0); f.write(b'Ogawa\xff\x00\x01' + struct.pack('<Q', ar))
