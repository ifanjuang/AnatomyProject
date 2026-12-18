"""Execute a resolved run plan: traced native crops, enlargement layers, optional detail blend.

Dry run by default (nothing is written). `--execute` writes the outputs of CPU methods; methods that
need a worker (DAT/HAT, Kandinsky) additionally need `--allow-gpu`, because model inference is
never started implicitly. Workers run in their own environments as subprocesses; the repository
holds no weights. Every layer is derived (`derived_interpolated` or `derived_sr`), never an
observation; the source photo is only read. Reports contain hashes, method names, transforms and
metrics, never paths or photo names.
"""
import argparse
import json
import os
import re
import subprocess
import time
from pathlib import Path

import cv2

import region_crops as rc
import run_manifest

ROOT = Path(__file__).resolve().parent
KAND = re.compile(r'kandinsky_imagesr_2_creativity([0-8])')
SCHEMA = 'sharp2.run_report/1'


def load_workers(path):
    data = json.loads(Path(path).read_text(encoding='utf-8'), object_pairs_hook=run_manifest._pairs)
    for key, fields in (('dat', ('python', 'models_dir')), ('kandinsky', ('python', 'model_dir'))):
        if key in data:
            for f in fields:
                if not isinstance(data[key].get(f), str) or not data[key][f]:
                    raise ValueError(f'workers: {key}.{f} must be a non-empty string')
    unknown = set(data) - {'dat', 'kandinsky'}
    if unknown:
        raise ValueError('workers: unknown section ' + ','.join(sorted(unknown)))
    return data


def _job_items(regions, factor):
    return [dict(name=r['name'], factor=factor) for r in regions]


def _run_worker(kind, method, level, workers, jobdir, regions, factor, out_dir, env):
    """Run one worker job; returns the output directory holding <region>.png files."""
    if kind not in workers:
        raise ValueError(f'workers config has no "{kind}" section')
    cfg = workers[kind]
    script = Path(cfg.get('script') or ROOT / 'workers' / ('dat_worker.py' if kind == 'dat' else 'kandinsky_worker.py'))
    job = dict(in_dir=str(jobdir / 'native'), out_dir=str(out_dir), items=_job_items(regions, factor))
    if kind == 'dat':
        job['model_path'] = str(Path(cfg['models_dir']) / f'{method}.pth')
    else:
        job.update(model_dir=cfg['model_dir'], level=level)
    jobfile = jobdir / f'job_{kind}_{method}.json'
    jobfile.write_text(json.dumps(job, indent=1), encoding='utf-8')
    log = (jobdir / f'log_{kind}_{method}.txt').open('w', encoding='utf-8')
    subprocess.run([cfg['python'], '-I', str(script), str(jobfile)], check=True, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=3600)
    return out_dir


def _layer(native_by_name, regions, method, role, factor, workers, jobdir, allow_gpu, env):
    """Return {region name: enlarged RGB} for one method, or raise if a worker is needed but not allowed."""
    if role == 'baseline':
        return {r['name']: rc.upscale(native_by_name[r['name']], factor, method) for r in regions}
    kind, level = ('kandinsky', int(KAND.fullmatch(method).group(1))) if role == 'generative_sr' else ('dat', None)
    if not allow_gpu:
        raise PermissionError(f'{method} needs a worker (model inference): pass --allow-gpu to start it')
    sub = jobdir / f'sr_{method}_x{factor}'
    _run_worker(kind, method, level, workers, jobdir, regions, factor, sub, env)
    return {r['name']: rc.read_rgb(sub / f"{r['name']}.png") for r in regions}


def execute(manifest, source, out_root, workers=None, allow_gpu=False, status=None, root=ROOT):
    """Run the plan and return the report (also written). Raises before writing if the output is unsafe."""
    status = status or run_manifest.load_status(root)
    plan = run_manifest.resolve(manifest, status)
    out_root = rc.check_output(out_root, source)
    run_dir = out_root / f"{plan['run_id']}-{time.strftime('%Y%m%d-%H%M%S')}"
    if not plan['zoom']['enabled']:
        raise ValueError('zoom is disabled: no region to process')
    action = {(i['kind'], i['name']): i['action'] for i in plan['items']}
    enl = plan['enlargement']
    runnable = {'run', 'test'}
    method_ok = action[('enlargement', enl['method'])] in runnable
    detail = enl['detail']
    blend_ok = detail is not None and action[('detail_blend', 'base_plus_attenuated_generative')] in runnable \
        and action[('detail_method', detail['method'])] in runnable
    used = ([enl['method']] if method_ok else []) + ([detail['method']] if blend_ok and method_ok else [])
    rows = status['enlargement']
    needs_worker = [m for m in used if rows[m]['role'] != 'baseline']
    if needs_worker and not allow_gpu:
        raise PermissionError(f"{', '.join(needs_worker)} needs a worker (model inference): pass --allow-gpu to start it")
    image = rc.read_rgb(source)
    h, w = image.shape[:2]
    regions = plan['zoom']['regions']
    for r in regions:
        if r['x0'] + r['size'] > w or r['y0'] + r['size'] > h:
            raise ValueError(f"region {r['name']} is outside the image")
    native = {r['name']: rc.crop(image, r['x0'], r['y0'], r['size'], r['size']) for r in regions}
    run_dir.mkdir(parents=True, exist_ok=False)
    jobdir = run_dir / '_work'; (jobdir / 'native').mkdir(parents=True)
    env = dict(os.environ, TEMP=str(jobdir), TMP=str(jobdir), HF_HUB_OFFLINE='1')
    for name, crop in native.items():
        rc.write_png(jobdir / 'native' / f'{name}.png', crop)
        rc.write_png(run_dir / f'{name}_native.png', crop)
    factor = enl['factor']
    layers, notes = {}, list(plan['notes'])
    if method_ok:
        layers['base'] = _layer(native, regions, enl['method'], rows[enl['method']]['role'], factor, workers or {}, jobdir, allow_gpu, env)
    else:
        notes.append(f"enlargement {enl['method']} not run: {action[('enlargement', enl['method'])]}")
    if blend_ok and method_ok:
        layers['detail'] = _layer(native, regions, detail['method'], rows[detail['method']]['role'], factor, workers or {}, jobdir, allow_gpu, env)
    elif detail is not None:
        notes.append('detail blend not run: ' + ('base missing' if not method_ok else 'not allowed by the plan'))
    report_regions = {}
    for r in regions:
        n = r['name']; fwd, inv = rc.transform(r['x0'], r['y0'], factor)
        entry = dict(crop=dict(x0=r['x0'], y0=r['y0'], size=r['size']), factor=factor, kind_native='observed_native',
                     transform=fwd.tolist(), inverse=inv.tolist(), layers={})
        outputs = {}
        if 'base' in layers:
            outputs[f"enlarged_x{factor}_{enl['method']}"] = (layers['base'][n], 'derived_interpolated' if rows[enl['method']]['role'] == 'baseline' else 'derived_sr')
        if 'detail' in layers:
            blended = rc.blend_detail(layers['base'][n], layers['detail'][n], detail['strength'])
            outputs[f"blend_x{factor}"] = (blended, 'derived_sr')
        for stem, (img, kind) in outputs.items():
            if img.shape[:2] != (r['size'] * factor,) * 2:
                raise ValueError(f'{stem}: unexpected output size {img.shape[:2]}')
            rc.write_png(run_dir / f'{n}_{stem}.png', img)
            back = cv2.resize(img, (r['size'], r['size']), interpolation=cv2.INTER_AREA)
            entry['layers'][stem] = dict(kind=kind, size=list(img.shape[:2]), roundtrip=dict(psnr=rc.psnr(native[n], back), ssim=rc.ssim(native[n], back)))
        report_regions[n] = entry
    report = dict(schema=SCHEMA, kind_of_run='derived layers; no observation is modified', plan=plan, source_sha256=rc.sha256(source),
                  regions=report_regions, notes=notes, methods_run=sorted(used), executes_inference=bool(needs_worker),
                  note='roundtrip is necessary, not sufficient; generative layers may redraw real features')
    (run_dir / 'run_report.json').write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding='utf-8')
    return report


def describe(manifest, status=None, root=ROOT):
    """Dry run: the resolved plan plus the steps that --execute would perform. Writes nothing."""
    status = status or run_manifest.load_status(root)
    plan = run_manifest.resolve(manifest, status)
    steps = []
    if plan['zoom']['enabled']:
        steps.append(f"crop {len(plan['zoom']['regions'])} native region(s) (observed_native, traced transform)")
        enl = plan['enlargement']; role = status['enlargement'][enl['method']]['role']
        steps.append(f"enlarge x{enl['factor']} with {enl['method']} ({role}" + (', needs --allow-gpu' if role != 'baseline' else '') + ')')
        if enl['detail']:
            steps.append(f"blend detail from {enl['detail']['method']} at strength {enl['detail']['strength']} (needs --allow-gpu)")
    return dict(plan=plan, steps=steps, writes_nothing=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('manifest', type=Path)
    p.add_argument('--source', type=Path)
    p.add_argument('--out', type=Path)
    p.add_argument('--workers', type=Path)
    p.add_argument('--execute', action='store_true')
    p.add_argument('--allow-gpu', action='store_true')
    a = p.parse_args()
    manifest = json.loads(a.manifest.read_text(encoding='utf-8'), object_pairs_hook=run_manifest._pairs)
    if not a.execute:
        print(json.dumps(describe(manifest), indent=2, ensure_ascii=False)); return
    if not (a.source and a.out):
        p.error('--execute needs --source and --out')
    report = execute(manifest, a.source, a.out, load_workers(a.workers) if a.workers else None, a.allow_gpu)
    print('regions', list(report['regions']), 'executes_inference', report['executes_inference'])


if __name__ == '__main__':
    main()
