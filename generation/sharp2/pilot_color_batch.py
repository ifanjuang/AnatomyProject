"""Run independent Direct GS color-only comparisons and collect accepted previews."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw

from compare_direct_photo import load_still
from inspect_uv0 import verify_seals
from metric_artifacts import atomic_manifest
from metric_integrity import digest
from ply_audit import read_vertices
from refine_direct import RGB_FIELDS
from render_metrics import measure


def verify_color_only(source, candidate):
    before, info_a = read_vertices(source, mmap=False)
    after, info_b = read_vertices(candidate, mmap=False)
    if (before.dtype != after.dtype or before.shape != after.shape or info_a != info_b
            or any(before[key].tobytes() != after[key].tobytes()
                   for key in before.dtype.names if key not in RGB_FIELDS)):
        raise ValueError('color-only candidate changed an immutable PLY attribute')


def run_worker(script, args, log):
    with log.open('w', encoding='utf-8') as stream:
        command = [sys.executable, '-s', '-u', str(Path(__file__).with_name(script)), *map(str, args)]
        code = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT).returncode
    if code:
        raise RuntimeError(f'{script} exited with code {code}. See {log.name}.')


def compare_case(photo, case, *, reuse, depth_mp, color_mp, budget, steps):
    if reuse is not None:
        seals = {}
        load_still(reuse, 'surface', seals)
        signature = json.loads((reuse / 'cache' / 'depth_manifest.json').read_text(encoding='utf-8'))['signature']
        image_stat = photo.stat()
        if (len(signature['source']) != 1 or Path(signature['source'][0][0]).resolve() != photo
                or signature['source'][0][1:] != [image_stat.st_size, image_stat.st_mtime_ns]
                or signature['max_mp'] != depth_mp or signature['model'] != 'l'):
            raise ValueError('reused surface must match the first photo and depth settings')
        verify_seals(seals)
        job = case / 'surface'
        job.mkdir()
        for name in ('cache', 'PLY', 'metric_artifacts'):
            shutil.copytree(reuse / name, job / name)
        for name in ('animation.json', 'metric_local.json'):
            shutil.copy2(reuse / name, job / name)
        verify_seals({job / path.relative_to(reuse): sha for path, sha in seals.items()})
    else:
        tree = case / 'surface'
        run_worker('engine.py', [photo, '--output', tree, '--quality', 'direct', '--sampling', 'surface',
                                 '--model', 'l', '--max-mp', depth_mp, '--point-budget', budget,
                                 '--formats', 'PLY,NPZ'], case / 'engine.log')
        job, = (path.parent for path in tree.glob('*/animation.json'))
    source = job / 'PLY' / '000000.ply'
    original = digest(source)
    run_worker('refine_surface.py', [job, '--mode', 'color', '--max-mp', color_mp, '--steps', steps],
               case / 'color.log')
    pointer = json.loads((job / 'hd_refinement.json').read_text(encoding='utf-8'))
    report_path = Path(pointer['report']).resolve(strict=True)
    report = json.loads(report_path.read_text(encoding='utf-8'))
    candidate = report.get('output')
    if report['mode'] != 'color' or report['geometry_changed'] or digest(source) != original:
        raise ValueError('original surface or color-only contract changed')
    if candidate is not None:
        verify_color_only(source, candidate)
    folder = report_path.parent
    def read_image(name, mode):
        with Image.open(folder / name) as image:
            return np.array(image.convert(mode), dtype=np.float32) / 255
    target = read_image('target.png', 'RGB')
    mask = (read_image('foreground.png', 'L') > .5) & (read_image('before_alpha.png', 'L') >= .95)
    scores = {}
    if mask.any():
        for name in ('before', 'after'):
            scores[name] = measure(read_image(name + '.png', 'RGB'), read_image(name + '_alpha.png', 'L'), target, mask)
    return dict(status=report['status'], decision=report['transaction']['status'],
                report=str(report_path), preview_dir=str(folder), source_ply=str(source),
                candidate_ply=candidate, source_sha256=original, measured_pixels=int(mask.sum()), scores=scores)


def write_preview(cases, output):
    w, h = 320, 420
    row_h = h + 26
    sheet = Image.new('RGB', (w * 3, row_h * len(cases)), '#181818')
    labels = ImageDraw.Draw(sheet)
    for i, case in enumerate(cases):
        after = 'Couleur validee' if case.get('candidate_ply') else 'Surface retenue'
        for j, (name, label) in enumerate((('target', 'Photo'), ('before', 'Surface'), ('after', after))):
            x, y = j * w, i * row_h
            labels.text((x + 8, y + 6), f"{case['case']} | {label}", fill='white')
            if 'preview_dir' not in case:
                labels.text((x + 8, y + 32), case['status'], fill='#ffcc77')
                continue
            with Image.open(Path(case['preview_dir']) / (name + '.png')) as original:
                image = original.convert('RGB')
                image.thumbnail((w, h), Image.Resampling.LANCZOS)
                sheet.paste(image, (x + (w - image.width) // 2, y + 26))
    sheet.save(output)


def run(photos, output, *, reuse=None, depth_mp=2., color_mp=3., budget=750000, steps=12):
    photos = [Path(path).resolve(strict=True) for path in photos]
    output = Path(output).resolve()
    hashes = [digest(path) for path in photos]
    if not photos or len(set(hashes)) != len(photos):
        raise ValueError('provide distinct input photos')
    reuse = Path(reuse).resolve(strict=True) if reuse else None
    if output.is_relative_to(Path(__file__).resolve().parents[2]) or (reuse is not None and output.is_relative_to(reuse)):
        raise ValueError('choose a new output directory outside the repository and existing job')
    output.mkdir(parents=True, exist_ok=False)
    result = dict(schema='sharp2.color_photo_batch/1', geometry_published=False,
                  independent_view_validated=False, mode='color', depth_max_mp=depth_mp,
                  color_max_mp=color_mp, point_budget=budget, steps=steps, cases=[])
    for i, (photo, sha) in enumerate(zip(photos, hashes), 1):
        label = f'Photo {i:02d}'
        case = output / f'photo-{i:02d}'
        case.mkdir()
        print(f'{label}: {photo.name}', flush=True)
        try:
            entry = compare_case(photo, case, reuse=reuse if i == 1 else None,
                                 depth_mp=depth_mp, color_mp=color_mp, budget=budget, steps=steps)
            if digest(photo) != sha:
                raise ValueError('source photo changed during the test')
        except (OSError, RuntimeError, ValueError, KeyError) as error:
            entry = dict(status='failed', error=str(error))
        result['cases'].append(dict(case=label, photo=str(photo), source_photo_sha256=sha, **entry))
        atomic_manifest(output / 'report.json', result)
    preview = output / 'preview.png'
    write_preview(result['cases'], preview)
    result.update(preview=preview.name, preview_sha256=digest(preview),
                  failed=sum(case['status'] == 'failed' for case in result['cases']))
    atomic_manifest(output / 'report.json', result)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('photos', nargs='+')
    parser.add_argument('--output', required=True)
    parser.add_argument('--reuse-surface')
    parser.add_argument('--depth-mp', type=float, default=2.)
    parser.add_argument('--color-mp', type=float, default=3.)
    parser.add_argument('--point-budget', type=int, default=750000)
    parser.add_argument('--steps', type=int, default=12)
    args = parser.parse_args()
    result = run(args.photos, args.output, reuse=args.reuse_surface, depth_mp=args.depth_mp,
                 color_mp=args.color_mp, budget=args.point_budget, steps=args.steps)
    print(Path(args.output) / 'preview.png')
    sys.exit(bool(result['failed']))
