"""Bake the traced layers of a plan-executor run into SEPARATE partial UV atlases (CPU diagnostic).

Each layer (native crop, interpolated or SR enlargement, blend) is baked with the existing
`observed_uv_bake.bake`, using the inverse of its recorded crop transform as the layer frame, so the
geometry camera, depth, occlusion and face admission tests stay exactly those of the full-photo bake.
Layers are never merged: the native-crop atlas keeps kind `observed_native`; every other atlas is
derived (`derived_interpolated` or `derived_sr`) and is only compared to the native one. Texels no
layer supports stay unknown: no fill, no padding, no completion. UV0 and the source photo are untouched.
"""
import json
from pathlib import Path

import numpy as np

import region_crops as rc
from observed_uv_bake import bake

SCHEMA = 'sharp2.regional_uv_bake/1'
FLAGS = ('metric_validated', 'independent_view_validated', 'geometry_published', 'F_ready')


def layer_frame(x0, y0, factor):
    """Matrix mapping layer pixel centres to native photo pixels (inverse of the crop transform)."""
    return rc.transform(x0, y0, factor)[1]


def compare(reference, other):
    """Agreement of two bakes on the texels both support (observed status 1). Derived vs native only."""
    both = (reference['provenance'] == 1) & (other['provenance'] == 1)
    n = int(both.sum())
    out = dict(texels_both=n, texels_only_reference=int(((reference['provenance'] == 1) & ~both).sum()),
               texels_only_layer=int(((other['provenance'] == 1) & ~both).sum()))
    if n:
        a = reference['rgb'][both].astype(np.float64); b = other['rgb'][both].astype(np.float64)
        mse = float(np.mean((a - b) ** 2))
        out.update(mean_abs_diff=float(np.mean(np.abs(a - b))), identical=bool(mse == 0), psnr=float(10 * np.log10(255 ** 2 / mse)) if mse > 0 else None)
    return out


def bake_layers(vertices, faces, corner_uv, face_allowed, depth, core, K, native_hw, layers, **kwargs):
    """layers: list of dict(name, rgb, x0, y0, factor, kind). Returns ({name: bake data}, report)."""
    names = [l['name'] for l in layers]
    if len(set(names)) != len(names) or not layers:
        raise ValueError('layers need distinct names')
    if layers[0]['kind'] != 'observed_native' or any(l['kind'] == 'observed_native' for l in layers[1:]):
        raise ValueError('the first layer must be the single observed_native reference')
    baked, rows = {}, {}
    for l in layers:
        if l['kind'] not in ('observed_native', 'derived_interpolated', 'derived_sr'):
            raise ValueError(f"unknown layer kind {l['kind']}")
        data, rep = bake(vertices, faces, corner_uv, face_allowed, l['rgb'], depth, core, K,
                         layer_to_native=layer_frame(l['x0'], l['y0'], l['factor']), native_hw=native_hw, **kwargs)
        baked[l['name']] = data
        rows[l['name']] = dict(kind=l['kind'], factor=l['factor'], layer_size_hw=list(l['rgb'].shape[:2]), texels_supported=rep['observed'],
                               unknown=rep['unknown'], ambiguous=rep['ambiguous'], rejected=rep['rejected'])
    ref = baked[names[0]]
    for n in names[1:]:
        rows[n]['vs_native'] = compare(ref, baked[n])
    report = dict(schema=SCHEMA, status='diagnostic_only', layers=rows, atlas_size_hw=list(ref['rgb'].shape[:2]),
                  merged=False, completion=False, padding=False, uv0_modified=False,
                  note='Derived atlases are not observations; status 1 means supported by that layer. No fill, no padding, no completion.',
                  **{f: False for f in FLAGS})
    return baked, report


def bake_run(run_dir, mesh, depth, core, K, native_hw, out, **kwargs):
    """Bake every region of a run_plan output folder (run_report.json + PNGs) into new atlas files under `out`."""
    run_dir, out = Path(run_dir).resolve(), Path(out).resolve()
    repo = Path(__file__).resolve().parents[2]
    if out == repo or repo in out.parents or out == run_dir or run_dir in out.parents:
        raise ValueError('output must be a new folder outside the repository and the run folder')
    report = json.loads((run_dir / 'run_report.json').read_text(encoding='utf-8'))
    if report.get('schema') != 'sharp2.run_report/1':
        raise ValueError('not a run report')
    out.mkdir(parents=True, exist_ok=False)
    summary = {}
    for name, entry in report['regions'].items():
        c = entry['crop']
        layers = [dict(name='native', rgb=rc.read_rgb(run_dir / f'{name}_native.png'), x0=c['x0'], y0=c['y0'], factor=1, kind='observed_native')]
        for stem, info in entry['layers'].items():
            layers.append(dict(name=stem, rgb=rc.read_rgb(run_dir / f'{name}_{stem}.png'), x0=c['x0'], y0=c['y0'], factor=entry['factor'], kind=info['kind']))
        baked, rep = bake_layers(mesh['vertices'], mesh['faces'], mesh['corner_uv'], mesh['face_allowed'], depth, core, K, native_hw, layers, **kwargs)
        for lname, data in baked.items():
            rc.write_png(out / f'{name}__{lname}.png', data['rgb'])
            np.savez_compressed(out / f'{name}__{lname}_support.npz', **{k: v for k, v in data.items() if k != 'rgb'})
        summary[name] = rep
    result = dict(schema=SCHEMA, run_report_schema=report['schema'], source_sha256=report['source_sha256'], regions=summary,
                  executes_inference=False, **{f: False for f in FLAGS})
    (out / 'regional_uv_report.json').write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding='utf-8')
    return result
