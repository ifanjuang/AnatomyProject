"""UV0 HD container: one versioned record tying a capture's native raster, its UV0 observations and the
traced zoom layers of a plan-executor run (CPU, no inference, no pixel is rewritten).

UV0 stays the immutable per-capture layout. A layer is never merged into another one: every region keeps
the native crop (`observed_native`) and its derived layers (`derived_interpolated` / `derived_sr`) side by
side, each with its recorded crop transform and a SHA-256. The container stores hashes and file names
relative to the run folder, never absolute paths or photo names.
"""
import json
from pathlib import Path

import numpy as np

import region_crops as rc

SCHEMA = 'sharp2.uv0_container/1'
FLAGS = ('metric_validated', 'independent_view_validated', 'geometry_published', 'F_ready')
KINDS = ('observed_native', 'derived_interpolated', 'derived_sr')


def _layer_entry(run_dir, name, stem, kind, x0, y0, factor):
    f = run_dir / f'{name}_{stem}.png'
    img = rc.read_rgb(f)
    fwd, inv = rc.transform(x0, y0, factor)
    return dict(name=stem, kind=kind, factor=factor, file=f.name, sha256=rc.sha256(f), size_hw=list(img.shape[:2]),
                transform=fwd.tolist(), inverse=inv.tolist())


def build(run_dir, native_hw, observations=None):
    """Container dict from a `run_plan.py` output folder. `observations` is optional
    dict(sha256, rows) taken from a sealed UV0 observation report."""
    run_dir = Path(run_dir).resolve()
    report = json.loads((run_dir / 'run_report.json').read_text(encoding='utf-8'))
    if report.get('schema') != 'sharp2.run_report/1':
        raise ValueError('not a run report')
    h, w = (int(native_hw[0]), int(native_hw[1]))
    if h < 1 or w < 1:
        raise ValueError('invalid native raster')
    regions = {}
    for name, e in report['regions'].items():
        c = e['crop']
        if c['x0'] < 0 or c['y0'] < 0 or c['x0'] + c['size'] > w or c['y0'] + c['size'] > h:
            raise ValueError(f'region {name} lies outside the native raster')
        layers = [_layer_entry(run_dir, name, 'native', 'observed_native', c['x0'], c['y0'], 1)]
        for stem, info in e['layers'].items():
            layers.append(_layer_entry(run_dir, name, stem, info['kind'], c['x0'], c['y0'], e['factor']))
        regions[name] = dict(crop=dict(c), layers=layers)
    out = dict(schema=SCHEMA, source_sha256=report['source_sha256'], native_hw=[h, w], regions=regions,
               observations=dict(observations) if observations else None,
               merged=False, uv0_modified=False, completion=False, executes_inference=False,
               note='UV0 is the immutable per-capture layout. Derived layers are never observations and are never merged.',
               **{f: False for f in FLAGS})
    validate(out)
    return out


def validate(c):
    if c.get('schema') != SCHEMA:
        raise ValueError('not a UV0 container')
    if any(c.get(f) is not False for f in FLAGS) or c.get('merged') is not False or c.get('completion') is not False:
        raise ValueError('container flags must stay false')
    for name, r in c['regions'].items():
        ls = r['layers']
        if not ls or ls[0]['name'] != 'native' or ls[0]['kind'] != 'observed_native':
            raise ValueError(f'region {name}: first layer must be the native crop')
        if len({l['name'] for l in ls}) != len(ls) or any(l['kind'] not in KINDS for l in ls) \
                or sum(l['kind'] == 'observed_native' for l in ls) != 1:
            raise ValueError(f'region {name}: invalid layer set')
        for l in ls:
            if not np.allclose(np.asarray(l['transform']) @ np.asarray(l['inverse']), np.eye(3), atol=1e-9):
                raise ValueError(f'region {name}: transform and inverse disagree')
    return True


def verify(c, run_dir):
    """Re-hash every layer file; raises if one changed."""
    run_dir = Path(run_dir)
    for name, r in c['regions'].items():
        for l in r['layers']:
            if rc.sha256(run_dir / l['file']) != l['sha256']:
                raise ValueError(f"layer {name}/{l['name']} changed on disk")
    return True


def native_to_layer(layer, xy):
    """Layer pixel coordinates (x, y) of native pixel coordinates `xy` (N,2), plus an inside mask."""
    xy = np.asarray(xy, dtype=np.float64)
    if xy.ndim != 2 or xy.shape[1] != 2:
        raise ValueError('xy must be (N,2)')
    m = np.asarray(layer['transform'])
    p = xy @ m[:2, :2].T + m[:2, 2]
    h, w = layer['size_hw']
    inside = np.isfinite(p).all(1) & (p[:, 0] >= 0) & (p[:, 0] <= w - 1) & (p[:, 1] >= 0) & (p[:, 1] <= h - 1)
    return p, inside


def sample(img, p):
    """Bilinear sample of an (H,W,3) image at pixel coordinates p (N,2); callers pass only in-bounds points."""
    h, w = img.shape[:2]
    x = np.clip(p[:, 0], 0, w - 1); y = np.clip(p[:, 1], 0, h - 1)
    x0 = np.minimum(np.floor(x).astype(int), w - 2 if w > 1 else 0); y0 = np.minimum(np.floor(y).astype(int), h - 2 if h > 1 else 0)
    x1 = np.minimum(x0 + 1, w - 1); y1 = np.minimum(y0 + 1, h - 1)
    fx = (x - x0)[:, None]; fy = (y - y0)[:, None]
    f = img.astype(np.float64)
    return (f[y0, x0] * (1 - fx) * (1 - fy) + f[y0, x1] * fx * (1 - fy) + f[y1, x0] * (1 - fx) * fy + f[y1, x1] * fx * fy)


def coverage(c):
    """int16 map at native resolution: how many regions cover each native pixel (0 = native only, nothing derived)."""
    h, w = c['native_hw']
    out = np.zeros((h, w), np.int16)
    for r in c['regions'].values():
        k = r['crop']
        out[k['y0']:k['y0'] + k['size'], k['x0']:k['x0'] + k['size']] += 1
    return out


def oriented_to_raw(orientation, raw_hw):
    """3x3 matrix mapping pixel coordinates of the EXIF-ORIENTED image to the RAW pixel grid (orientations
    1, 3, 6, 8). The plan executor works on raw pixels; sealed UV0 observations may use the oriented frame."""
    h, w = int(raw_hw[0]), int(raw_hw[1])
    m = {1: [[1, 0, 0], [0, 1, 0]],
         3: [[-1, 0, w - 1], [0, -1, h - 1]],
         6: [[0, 1, 0], [-1, 0, h - 1]],
         8: [[0, -1, w - 1], [1, 0, 0]]}
    if orientation not in m:
        raise ValueError('unsupported EXIF orientation (mirrored orientations need an explicit matrix)')
    return np.vstack((np.asarray(m[orientation], dtype=np.float64), [0, 0, 1.]))


def oriented_size(orientation, raw_hw):
    h, w = int(raw_hw[0]), int(raw_hw[1])
    return (w, h) if orientation in (6, 8) else (h, w)


def compare_with_observations(c, run_dir, native_xy, observed_rgb, *, observation_hw, obs_to_raw=None):
    """For UV0 observations (pixel position + the colour they recorded), how each layer's pixels agree.
    `observation_hw` is the raster the positions refer to. If it is not the container's raw raster the caller
    MUST give `obs_to_raw` (see `oriented_to_raw`): frames are never guessed or silently mixed.
    Derived layers are only compared, never substituted. Returns per region/layer stats."""
    run_dir = Path(run_dir)
    xy = np.asarray(native_xy, dtype=np.float64); ref = np.asarray(observed_rgb, dtype=np.float64)
    if ref.shape != (len(xy), 3) or xy.ndim != 2 or xy.shape[1] != 2:
        raise ValueError('observed_rgb must be (N,3) and native_xy (N,2)')
    if obs_to_raw is None:
        if list(observation_hw) != list(c['native_hw']):
            raise ValueError('observation frame differs from the container raster: give an explicit obs_to_raw')
    else:
        m = np.asarray(obs_to_raw, dtype=np.float64)
        if m.shape != (3, 3) or not np.isfinite(m).all() or not np.allclose(m[2], [0, 0, 1]):
            raise ValueError('invalid obs_to_raw')
        xy = xy @ m[:2, :2].T + m[:2, 2]
    out = {}
    for name, r in c['regions'].items():
        out[name] = {}
        for l in r['layers']:
            p, inside = native_to_layer(l, xy)
            n = int(inside.sum()); row = dict(kind=l['kind'], observations_inside=n)
            if n:
                s = sample(rc.read_rgb(run_dir / l['file']), p[inside]); d = s - ref[inside]
                row.update(mean_abs_diff=float(np.abs(d).mean()), rmse=float(np.sqrt((d ** 2).mean())))
            out[name][l['name']] = row
    return out


def write(c, out_dir):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=False)
    p = out_dir / 'uv0_container.json'
    p.write_text(json.dumps(c, indent=1, ensure_ascii=False), encoding='utf-8')
    return p
