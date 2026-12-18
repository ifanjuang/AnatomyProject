"""Mouth guard for UV0/UV1 bakes: the mouth zone stays `unknown`, never filled.

The MHR/SAM-3D-Body mouth is placed too low (cavity centre 0.27-1.06 inter-ocular
distances below the observed lips on 7/7 local test photos). Baking through that mesh
would paint chin skin into mouth texels, or lip colour onto the chin. The guard removes
the photo mouth zone, plus a downward margin covering the known placement error,
from the evidence mask `core` before `observed_uv_bake.bake`: strict sampling then
fails there and the texels keep provenance 2 (unknown). No fill, no padding, no completion.
The source photo is not modified; only a copy of the boolean evidence mask changes.
"""
import numpy as np
from scipy import ndimage

# Diagnostic constants, not calibrated. TOLERANCE: a mesh mouth within this offset of the
# observed lips (in inter-ocular distances) is accepted and nothing is masked. MARGIN: padding
# around the observed lips and around the measured offset span.
TOLERANCE_IOD = .1
SIDE_MARGIN_IOD = .15
# Fixed fallback band when no per-view offset can be measured: largest MHR drop seen on 7 local
# photos of one subject, plus margin. Blunt on purpose; it is only a last safety net.
MHR_MOUTH_DROP_IOD = 1.2


def guard_mask(mouth, iod_px, *, drop=MHR_MOUTH_DROP_IOD, side=SIDE_MARGIN_IOD, rise=0.):
    """Dilate a boolean photo mouth mask: `side` all around, `drop` extra downward (rows grow down).

    The result is the union of the mask shifted down by 0..drop*iod pixels and widened by side*iod."""
    m = np.asarray(mouth)
    if m.ndim != 2 or m.dtype != bool:
        raise ValueError('mouth must be a 2D boolean mask')
    if not np.isfinite(iod_px) or iod_px <= 0 or drop < 0 or side < 0 or rise < 0:
        raise ValueError('invalid iod or margins')
    if not m.any():
        raise ValueError('empty mouth mask: refuse to guess a mouth zone')
    # A segmentation can label a few stray pixels (neck, clothing) as lips: keep the main component only.
    lab, n = ndimage.label(m, structure=np.ones((3, 3)))
    if n > 1:
        m = lab == (1 + int(np.argmax(np.bincount(lab.ravel())[1:])))
    h, w = m.shape
    dn = int(np.ceil(drop * iod_px)); sd = int(np.ceil(side * iod_px)); up = int(np.ceil(rise * iod_px))
    # Separable dilation by running max along rows then columns (no scipy dependency).
    out = m.copy()
    rows = np.flatnonzero(m.any(1)); cols = np.flatnonzero(m.any(0))
    y0, y1 = max(rows[0] - sd - up, 0), min(rows[-1] + sd + dn, h - 1)
    x0, x1 = max(cols[0] - sd, 0), min(cols[-1] + sd, w - 1)
    # Horizontal widening.
    wide = np.zeros_like(m)
    for d in range(-sd, sd + 1):
        a = max(0, d); b = min(w, w + d)
        wide[:, a:b] |= m[:, a - d:b - d]
    # Downward extension and upward `side` margin.
    full = np.zeros_like(m)
    for d in range(-sd - up, sd + dn + 1):
        a = max(0, d); b = min(h, h + d)
        full[a:b] |= wide[a - d:b - d]
    out = full
    out[:y0] = False; out[y1 + 1:] = False; out[:, :x0] = False; out[:, x1 + 1:] = False
    return out


def guarded_core(core, mouth, iod_px, **kwargs):
    """Return (core copy without the mouth zone, report). Raises if nothing would remain."""
    c = np.asarray(core)
    if c.dtype != bool or c.ndim != 2:
        raise ValueError('core must be a 2D boolean mask')
    g = guard_mask(mouth, iod_px, **kwargs)
    if g.shape != c.shape:
        raise ValueError('mouth and core shapes differ')
    out = c & ~g
    if not out.any():
        raise ValueError('guard removes all evidence')
    return out, dict(schema='sharp2.mouth_guard/1', removed_pixels=int((c & g).sum()),
                     guard_pixels=int(g.sum()), iod_px=float(iod_px),
                     drop_iod=float(kwargs.get('drop', MHR_MOUTH_DROP_IOD)),
                     side_iod=float(kwargs.get('side', SIDE_MARGIN_IOD)),
                     note='Mouth zone excluded from evidence; texels stay unknown. Diagnostic constant, not calibrated.')


def mouth_offset(mesh_mouth_xy, observed_mouth_xy, iod_px):
    """Signed offset (mesh minus observed) of the mouth centre in inter-ocular distances.

    Inputs are Nx2 pixel points of the same mouth landmarks (e.g. inner lips) in the same photo.
    dy > 0: mesh mouth lower than observed (image rows grow down). Returns dict(dx, dy, norm)."""
    a = np.asarray(mesh_mouth_xy, float); b = np.asarray(observed_mouth_xy, float)
    if a.ndim != 2 or a.shape[1] != 2 or a.shape != b.shape or len(a) < 3 or not (np.isfinite(a).all() and np.isfinite(b).all()):
        raise ValueError('need matching finite Nx2 (N>=3) mouth points')
    if not np.isfinite(iod_px) or iod_px <= 0:
        raise ValueError('invalid iod')
    d = (a.mean(0) - b.mean(0)) / iod_px
    return dict(dx=float(d[0]), dy=float(d[1]), norm=float(np.hypot(*d)))


def measured_guard(core, mouth, iod_px, mesh_mouth_xy, observed_mouth_xy, *, tol=TOLERANCE_IOD, side=SIDE_MARGIN_IOD):
    """Per-view guard driven by the measured mesh-vs-observed mouth offset.

    Within `tol` nothing is masked (core returned as a copy). Otherwise the zone between the
    observed lips and the mesh-projected mouth, plus margins, becomes unknown. The offset is in the report."""
    c = np.asarray(core)
    if c.dtype != bool or c.ndim != 2:
        raise ValueError('core must be a 2D boolean mask')
    off = mouth_offset(mesh_mouth_xy, observed_mouth_xy, iod_px)
    if off['norm'] <= tol:
        return c.copy(), dict(schema='sharp2.mouth_guard/2', action='accepted', offset_iod=off, tol_iod=float(tol), removed_pixels=0)
    out, rep = guarded_core(c, mouth, iod_px, drop=max(off['dy'], 0.) + side, rise=max(-off['dy'], 0.), side=side + abs(off['dx']))
    rep.update(schema='sharp2.mouth_guard/2', action='masked', offset_iod=off, tol_iod=float(tol))
    return out, rep
