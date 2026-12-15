"""Validate a run manifest and resolve it into a plan; CPU only, no model is imported or run.

The manifest lists choices (outputs, UV, zoom, extra photos, enlargement). Each choice is
looked up in method-status.json: qualified -> run, experimental/unverified -> test only when
`allow_experimental` is true, rejected -> set aside with its documented reason.
The manifest never contains paths or photo names; photos are referenced by SHA-256 only.
"""
import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUTPUTS = ('gs', 'mesh', 'metahuman')
UVS = ('mhr', 'metahuman')
STATUSES = ('qualified', 'experimental', 'unverified', 'rejected')
FLAGS = ('metric_validated', 'independent_view_validated', 'geometry_published', 'F_ready')
SCHEMA = 'sharp2.run_manifest/1'


def _pairs(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f'duplicate key: {key}')
        out[key] = value
    return out


def load_status(root=ROOT):
    data = json.loads((Path(root) / 'method-status.json').read_text(encoding='utf-8'), object_pairs_hook=_pairs)
    if data.get('schema_version') != 1:
        raise ValueError('unsupported method status schema')
    for group in ('enlargement', 'outputs', 'uv', 'detail_blend'):
        for name, row in data[group].items():
            if row['status'] not in STATUSES or not row.get('reason'):
                raise ValueError(f'invalid status entry: {group}/{name}')
    if data.get('default_enlargement') not in data['enlargement']:
        raise ValueError('unknown default enlargement')
    if set(data['outputs']) != set(OUTPUTS) or set(data['uv']) != set(UVS):
        raise ValueError('outputs or uv do not match the supported set')
    for name, row in data['enlargement'].items():
        if row['role'] in ('generative_sr', 'generative_detail') and row['status'] == 'qualified':
            raise ValueError('a generative method can never be qualified')
    for name, row in data['detail_blend'].items():
        known = data['enlargement']
        if any(m not in known for m in row['base'] + row['detail']) or not 0 < row['default_strength'] <= row['max_strength'] <= 1:
            raise ValueError(f'invalid detail blend: {name}')
    return data


def _item(kind, name, row, allow_experimental):
    status = row['status']
    if status == 'qualified':
        action = 'run'
    elif status == 'rejected':
        action = 'set_aside'
    elif allow_experimental:
        action = 'test'
    else:
        action = 'skipped_needs_opt_in'
    return dict(kind=kind, name=name, status=status, action=action, reason=row['reason'])


def _require(cond, message):
    if not cond:
        raise ValueError(message)


def resolve(manifest, status=None, root=ROOT):
    status = status or load_status(root)
    _require(manifest.get('schema') == SCHEMA, 'unsupported manifest schema')
    _require(re.fullmatch(r'[a-z0-9][a-z0-9-]{0,63}', str(manifest.get('run_id', ''))), 'invalid run_id')
    flags = manifest.get('flags', {})
    _require(set(flags) <= set(FLAGS) and all(flags.get(f, False) is False for f in FLAGS),
             'qualification flags must stay false in a manifest')
    outputs = manifest.get('outputs')
    _require(isinstance(outputs, list) and outputs and len(set(outputs)) == len(outputs) and set(outputs) <= set(OUTPUTS),
             'outputs must be a non-empty subset of ' + ','.join(OUTPUTS))
    uv = manifest.get('uv')
    _require(uv in UVS, 'uv must be one of ' + ','.join(UVS))
    allow = manifest.get('allow_experimental', False)
    _require(type(allow) is bool, 'allow_experimental must be a boolean')

    zoom = manifest.get('zoom', {'enabled': False})
    _require(type(zoom.get('enabled')) is bool, 'zoom.enabled must be a boolean')
    regions = zoom.get('regions', [])
    if zoom['enabled']:
        _require(isinstance(regions, list) and regions, 'zoom.enabled requires regions')
        names = [r.get('name') for r in regions]
        _require(len(set(names)) == len(names), 'duplicate zoom region name')
        for r in regions:
            _require(re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,31}', str(r.get('name', ''))), 'invalid zoom region name')
            _require(all(type(r.get(k)) is int for k in ('x0', 'y0', 'size')) and r['x0'] >= 0 and r['y0'] >= 0 and r['size'] >= 64,
                     'zoom region needs integer x0, y0 >= 0 and size >= 64')

    extra = manifest.get('extra_photos', {'enabled': False})
    _require(type(extra.get('enabled')) is bool, 'extra_photos.enabled must be a boolean')
    digests = extra.get('sha256', [])
    if extra['enabled']:
        _require(digests and len(set(digests)) == len(digests) and all(re.fullmatch('[0-9a-f]{64}', str(d)) for d in digests),
                 'extra_photos.enabled requires distinct SHA-256 digests, never paths')
    else:
        _require(not digests, 'extra_photos.sha256 given while disabled')

    items = [_item('output', o, status['outputs'][o], allow) for o in outputs]
    items.append(_item('uv', uv, status['uv'][uv], allow))
    notes = []
    if 'metahuman' in outputs and uv == 'mhr':
        notes.append('metahuman output with MHR UV: compatibility with the MetaHuman UV template is not verified here')
    if uv == 'metahuman' and 'metahuman' not in outputs:
        notes.append('metahuman UV without metahuman output: no consumer for this layout is declared')

    enlargement = None
    if zoom['enabled']:
        enl = manifest.get('enlargement', {})
        method = enl.get('method', status['default_enlargement'])
        factor = enl.get('factor', 4)
        _require(method in status['enlargement'] and status['enlargement'][method]['role'] in ('baseline', 'base_regression', 'generative_sr'),
                 'enlargement.method must be a known base method')
        _require(type(factor) is int and factor in (2, 4), 'enlargement.factor must be 2 or 4')
        if factor == 2:
            notes.append('x2 was not measured in the local recovery test; only x4 has evidence')
        items.append(_item('enlargement', method, status['enlargement'][method], allow))
        if status['enlargement'][method]['role'] == 'generative_sr':
            notes.append(f'{method} invents detail (derived_sr, never an observation); measured below Lanczos on PSNR in the local recovery suite')
        detail = enl.get('detail', {'method': None})
        blend = None
        if detail.get('method') is not None:
            blend_row = status['detail_blend']['base_plus_attenuated_generative']
            strength = detail.get('strength', blend_row['default_strength'])
            _require(detail['method'] in blend_row['detail'], 'unknown detail method')
            _require(method in blend_row['base'], 'the detail layer needs a base from the blend list')
            _require(isinstance(strength, (int, float)) and not isinstance(strength, bool) and 0 < strength <= blend_row['max_strength'],
                     f"detail.strength must be in (0, {blend_row['max_strength']}]")
            items.append(_item('detail_blend', 'base_plus_attenuated_generative', blend_row, allow))
            items.append(_item('detail_method', detail['method'], status['enlargement'][detail['method']], allow))
            blend = dict(method=detail['method'], strength=float(strength))
        enlargement = dict(method=method, factor=factor, detail=blend,
                           provenance='derived_interpolated' if status['enlargement'][method]['role'] == 'baseline' and blend is None else 'derived_sr')

    return dict(schema='sharp2.run_plan/1', run_id=manifest['run_id'], outputs=outputs, uv=uv,
                zoom=dict(enabled=zoom['enabled'], regions=regions if zoom['enabled'] else []),
                extra_photos=dict(enabled=extra['enabled'], count=len(digests) if extra['enabled'] else 0),
                enlargement=enlargement, allow_experimental=allow, items=items,
                to_run=[i['name'] for i in items if i['action'] == 'run'],
                to_test=[i['name'] for i in items if i['action'] == 'test'],
                skipped_needs_opt_in=[i['name'] for i in items if i['action'] == 'skipped_needs_opt_in'],
                set_aside=[dict(name=i['name'], reason=i['reason']) for i in items if i['action'] == 'set_aside'],
                notes=notes, executes_inference=False, **{f: False for f in FLAGS})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('manifest', type=Path)
    args = p.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding='utf-8'), object_pairs_hook=_pairs)
    print(json.dumps(resolve(manifest), indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
