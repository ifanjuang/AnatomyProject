"""Canonical offline tet case and NeDO material mapping. No ML imports.

Coordinates: right-handed metric Y-up, never implicit camera-space conversion.
NeDO supports element density and scalar stiffness at a shared Poisson ratio.
This module intentionally does not approximate anisotropy or per-element nu.
"""
from pathlib import Path
import numpy as np
from mesh_qualification import qualify_rest, qualify_deformation

SCHEMA = "gs.nedo_tet_case.v1"
FIELDS = {"schema", "frame", "rest", "initial", "velocity", "tets", "regions",
          "density", "young", "poisson", "pinned", "pin_targets", "dt"}


def validate_case(data):
    if set(data) != FIELDS:
        raise ValueError("Unexpected or missing case fields")
    if np.asarray(data["schema"]).shape != () or str(data["schema"]) != SCHEMA:
        raise ValueError("Unsupported schema")
    if np.asarray(data["frame"]).shape != () or str(data["frame"]) != "right_handed_y_up_m":
        raise ValueError("Explicit right-handed Y-up meters required")
    rest = np.asarray(data["rest"], dtype=np.float64)
    tets = np.asarray(data["tets"])
    quality = qualify_rest(rest, tets)
    if not quality["accepted"]:
        raise ValueError("Rest mesh rejected")
    n, m = len(rest), len(tets)
    out = dict(data, rest=rest, tets=tets.astype(np.int64))
    for k in ("initial", "velocity"):
        a = np.asarray(data[k], dtype=np.float64)
        if a.shape != (n, 3) or not np.isfinite(a).all():
            raise ValueError("Invalid " + k)
        out[k] = a
    r = np.asarray(data["regions"])
    if r.shape != (m,) or r.dtype.kind not in "iu" or np.any(r < 0):
        raise ValueError("Explicit element regions required")
    out["regions"] = r
    for k in ("density", "young"):
        a = np.asarray(data[k], dtype=np.float64)
        if a.shape != (m,) or not np.isfinite(a).all() or np.any(a <= 0):
            raise ValueError("Invalid " + k)
        out[k] = a
    nu = np.asarray(data["poisson"], dtype=np.float64)
    dt = np.asarray(data["dt"], dtype=np.float64)
    if nu.shape != () or not np.isfinite(nu) or not -1 < nu < .5:
        raise ValueError("One physically valid Poisson ratio required")
    if dt.shape != () or not np.isfinite(dt) or dt <= 0:
        raise ValueError("Invalid dt")
    out["poisson"], out["dt"] = float(nu), float(dt)
    mask = np.asarray(data["pinned"])
    if mask.shape != (n,) or mask.dtype.kind != "b" or not mask.any() or mask.all():
        raise ValueError("Require both free and pinned nodes")
    targets = np.asarray(data["pin_targets"], dtype=np.float64)
    if (targets.ndim != 3 or targets.shape[1:] != (int(mask.sum()), 3)
            or len(targets) < 2 or not np.isfinite(targets).all()):
        raise ValueError("Pin trajectory must use ascending canonical pinned IDs")
    if not np.allclose(targets[0], out["initial"][mask], rtol=0, atol=1e-8):
        raise ValueError("Initial pin targets disagree with initial state")
    if not qualify_deformation(rest, out["initial"], tets, r)["accepted"]:
        raise ValueError("Initial state rejected")
    out["pinned"], out["pin_targets"] = mask, targets
    return out


def load_case(path):
    with np.load(Path(path), allow_pickle=False) as archive:
        return validate_case(dict(archive))


def material_parameters(case):
    """Use geometric midpoint of min/max E to avoid arbitrary material loss."""
    a = case["young"]
    base = float(np.exp((np.log(a.min()) + np.log(a.max())) * .5))
    ratio = a / base
    if not np.isfinite(ratio).all() or np.any(ratio <= 0):
        raise ValueError("Unrepresentable stiffness scale")
    return base, ratio


def compression_case(steps=120, strain=.2, cells=3):
    """Displacement-controlled compression, no contact, no gravity.

    Opposite face constraints; free lateral sides; synthetic SI materials.
    Two bands deliberately use different density and stiffness.
    """
    from tissue_field import Tissue
    from volume_fixture import build
    if type(steps) is not int or steps < 1 or type(cells) is not int or not 2 <= cells <= 16:
        raise ValueError("Invalid fixture resolution")
    if not np.isfinite(strain) or not 0 < strain < .5:
        raise ValueError("Invalid strain")
    size = .06
    x, _, elements = build(cells, cells, cells, (size,)*3,
                           Tissue(20000., 20000., 40000., 1000., 0., 0.))
    x = np.asarray(x)
    t = np.asarray([e.indices for e in elements], dtype=np.int64)
    regions = (x[t].mean(axis=1)[:, 0] >= size/2).astype(np.int64)
    pins = np.isclose(x[:, 1], 0) | np.isclose(x[:, 1], size)
    targets = np.repeat(x[pins][None], steps+1, axis=0)
    top = np.isclose(x[pins, 1], size)
    targets[:, top, 1] -= np.linspace(0, size*strain, steps+1)[:, None]
    return validate_case(dict(schema=SCHEMA, frame="right_handed_y_up_m",
                              rest=x, initial=x.copy(), velocity=np.zeros_like(x),
                              tets=t, regions=regions,
                              density=np.where(regions == 0, 1000., 1100.),
                              young=np.where(regions == 0, 20000., 40000.),
                              poisson=.4, pinned=pins, pin_targets=targets, dt=1/300))
