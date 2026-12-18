"""Traced native crops and model-free upscale baselines (CPU, no inference).

A crop adds no pixels: upscaling it only redistributes or invents detail. This
module records the exact crop transform (pixel centres integer, same convention
as camera_contract.resize_crop), degrades a REAL HD crop by a known factor,
re-enlarges it with plain interpolation and measures the error against the true
crop. That is the recovery baseline any later SR model must beat. Source photos
are read only; derived crops are outputs, never observations.
"""
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np

METHODS = dict(nearest=cv2.INTER_NEAREST, bilinear=cv2.INTER_LINEAR,
               bicubic=cv2.INTER_CUBIC, lanczos=cv2.INTER_LANCZOS4)
SCHEMA = 'sharp2.region_crops/1'


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def read_rgb(path):
    data = cv2.imread(str(path), cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION)
    if data is None:
        raise ValueError('unreadable image')
    return cv2.cvtColor(data, cv2.COLOR_BGR2RGB)


def crop(image, x0, y0, w, h):
    H, W = image.shape[:2]
    if min(w, h) < 1 or x0 < 0 or y0 < 0 or x0 + w > W or y0 + h > H:
        raise ValueError('crop outside image')
    return image[y0:y0 + h, x0:x0 + w]


def transform(x0, y0, scale=1.):
    """x' = s*(x-x0+.5)-.5 and its inverse; returned as 3x3 matrices."""
    if not np.isfinite([x0, y0, scale]).all() or scale <= 0:
        raise ValueError('invalid transform')
    forward = np.array([[scale, 0, scale * (.5 - x0) - .5], [0, scale, scale * (.5 - y0) - .5], [0, 0, 1.]])
    return forward, np.linalg.inv(forward)


def degrade(hd, factor, jpeg_quality=None):
    """Known degradation: area downscale by an integer factor, optional JPEG."""
    if int(factor) != factor or factor < 2:
        raise ValueError('factor must be an integer >= 2')
    h, w = hd.shape[:2]
    if h % factor or w % factor:
        raise ValueError('crop size must be a multiple of the factor')
    lr = cv2.resize(hd, (w // factor, h // factor), interpolation=cv2.INTER_AREA)
    if jpeg_quality is not None:
        ok, buf = cv2.imencode('.jpg', cv2.cvtColor(lr, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, int(jpeg_quality)])
        if not ok:
            raise ValueError('jpeg encode failed')
        lr = cv2.cvtColor(cv2.imdecode(buf, cv2.IMREAD_COLOR), cv2.COLOR_BGR2RGB)
    return lr


def upscale(lr, factor, method):
    if method not in METHODS:
        raise ValueError('unknown method')
    h, w = lr.shape[:2]
    return cv2.resize(lr, (w * factor, h * factor), interpolation=METHODS[method])


def psnr(a, b):
    err = np.mean((a.astype(np.float64) - b.astype(np.float64)) ** 2)
    return float('inf') if err == 0 else float(10 * np.log10(255. ** 2 / err))


def ssim(a, b):
    """Mean SSIM on luma, 11x11 Gaussian window sigma 1.5 (Wang et al.)."""
    def luma(x):
        return cv2.cvtColor(x, cv2.COLOR_RGB2GRAY).astype(np.float64)
    x, y = luma(a), luma(b)
    c1, c2 = (.01 * 255) ** 2, (.03 * 255) ** 2
    blur = lambda z: cv2.GaussianBlur(z, (11, 11), 1.5)[5:-5, 5:-5]
    mx, my = blur(x), blur(y)
    sxx, syy, sxy = blur(x * x) - mx * mx, blur(y * y) - my * my, blur(x * y) - mx * my
    s = ((2 * mx * my + c1) * (2 * sxy + c2)) / ((mx * mx + my * my + c1) * (sxx + syy + c2))
    return float(s.mean())


def rank_tiles(image, size, count, stride=None):
    """Deterministic detail ranking: Laplacian variance, skipping flat or clipped tiles."""
    stride = stride or size
    gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
    lap = cv2.Laplacian(gray.astype(np.float32), cv2.CV_32F)
    H, W = gray.shape
    rows = []
    for y in range(0, H - size + 1, stride):
        for x in range(0, W - size + 1, stride):
            g = gray[y:y + size, x:x + size]
            if (g > 250).mean() > .2 or (g < 5).mean() > .2:
                continue
            rows.append((float(lap[y:y + size, x:x + size].var()), x, y))
    rows.sort(key=lambda r: (-r[0], r[2], r[1]))
    return [dict(x0=x, y0=y, size=size, detail=v) for v, x, y in rows[:count]]


def _label(panel, text):
    bar = np.full((28, panel.shape[1], 3), 24, np.uint8)
    cv2.putText(bar, text, (6, 20), cv2.FONT_HERSHEY_SIMPLEX, .55, (235, 235, 235), 1, cv2.LINE_AA)
    return np.vstack([bar, panel])


def comparison_sheet(hd, factor, jpeg_quality=None):
    """Side-by-side PNG panel (RGB): degraded input, four interpolations, true crop."""
    lr = degrade(hd, factor, jpeg_quality)
    panels = [_label(upscale(lr, factor, m), f'{m} x{factor}') for m in METHODS]
    panels.append(_label(hd, 'native (truth)'))
    if hd.shape[1] <= 640:
        return np.hstack(panels)
    # large crops: 3-column grid so the sheet stays viewable; blank filler last
    panels.append(np.zeros_like(panels[0]))
    return np.vstack([np.hstack(panels[:3]), np.hstack(panels[3:])])


def overview(image, tiles, max_side=1600):
    """Whole photo, downscaled, with the chosen crops outlined and numbered."""
    s = max_side / max(image.shape[:2])
    small = cv2.resize(image, None, fx=s, fy=s, interpolation=cv2.INTER_AREA).copy()
    for i, t in enumerate(tiles):
        p0 = (int(t['x0'] * s), int(t['y0'] * s))
        p1 = (int((t['x0'] + t['size']) * s), int((t['y0'] + t['size']) * s))
        cv2.rectangle(small, p0, p1, (255, 60, 60), 2)
        cv2.putText(small, str(i), (p0[0] + 4, p0[1] + 22), cv2.FONT_HERSHEY_SIMPLEX, .7, (255, 255, 0), 2, cv2.LINE_AA)
    return small


def write_png(path, rgb):
    cv2.imwrite(str(path), cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))


def check_output(out, source):
    out, source = Path(out).resolve(), Path(source).resolve()
    repo = Path(__file__).resolve().parents[2]
    if out == source.parent:
        raise ValueError('output must not be the source folder')
    if out == repo or repo in out.parents:
        raise ValueError('output must stay outside the repository')
    return out


def run(source, out, tile=512, count=8, factors=(2, 4), jpeg_quality=None, regions=None):
    """Evaluate interpolation recovery on real crops; return the report (also written)."""
    out = check_output(out, source)
    out.mkdir(parents=True, exist_ok=False)
    image = read_rgb(source)
    picks = regions if regions is not None else rank_tiles(image, tile, count)
    records = []
    for i, r in enumerate(picks):
        hd = crop(image, r['x0'], r['y0'], r['size'], r['size'])
        fwd, inv = transform(r['x0'], r['y0'])
        entry = dict(index=i, x0=r['x0'], y0=r['y0'], size=r['size'], transform=fwd.tolist(),
                     inverse=inv.tolist(), kind='observed_native', results=[])
        for f in factors:
            lr = degrade(hd, f, jpeg_quality)
            for m in METHODS:
                up = upscale(lr, f, m)
                entry['results'].append(dict(factor=f, method=m, kind='derived_interpolated',
                                             psnr=psnr(hd, up), ssim=ssim(hd, up)))
        records.append(entry)
        write_png(out / f'crop{i:02d}_native.png', hd)
        for f in factors:
            write_png(out / f'crop{i:02d}_x{f}_compare.png', comparison_sheet(hd, f, jpeg_quality))
    write_png(out / 'overview.png', overview(image, picks))
    summary = {}
    for f in factors:
        for m in METHODS:
            rows = [x for e in records for x in e['results'] if x['factor'] == f and x['method'] == m]
            if rows:
                summary[f'x{f}/{m}'] = dict(psnr_mean=float(np.mean([x['psnr'] for x in rows])),
                                            ssim_mean=float(np.mean([x['ssim'] for x in rows])), n=len(rows))
    report = dict(schema=SCHEMA, source_sha256=sha256(source), source_size=list(image.shape[1::-1]),
                  tile=tile, factors=list(factors), jpeg_quality=jpeg_quality, crops=records, summary=summary,
                  note='recovery baseline on real HD crops degraded synthetically; not a photographic or anatomical validation')
    (out / 'report.json').write_text(json.dumps(report, indent=1), encoding='utf-8')
    return report


def enlarge(source, out, region, factor=4, method='lanczos'):
    """Real use case: enlarge a native crop (no truth exists). Derived layer, never an observation.

    The only check available without truth is the round trip: area-downscaling the result back
    must reproduce the native crop. Necessary, not sufficient (many detail fields fit).
    """
    out = check_output(out, source)
    out.mkdir(parents=True, exist_ok=False)
    image = read_rgb(source)
    x0, y0, size = region['x0'], region['y0'], region['size']
    native = crop(image, x0, y0, size, size)
    up = upscale(native, factor, method)
    back = cv2.resize(up, (size, size), interpolation=cv2.INTER_AREA)
    fwd, inv = transform(x0, y0, factor)
    write_png(out / 'native.png', native)
    write_png(out / f'enlarged_x{factor}_{method}.png', up)
    report = dict(schema=SCHEMA, source_sha256=sha256(source), crop=dict(x0=x0, y0=y0, size=size),
                  factor=factor, method=method, output_size=[size * factor] * 2, kind='derived_interpolated',
                  transform=fwd.tolist(), inverse=inv.tolist(),
                  roundtrip=dict(psnr=psnr(native, back), ssim=ssim(native, back)),
                  note='no new information; derived layer, not an observation; roundtrip is necessary not sufficient')
    (out / 'report.json').write_text(json.dumps(report, indent=1), encoding='utf-8')
    return report


def blend_detail(base, detail, strength, sigma=3.0):
    """base + strength * high-pass(detail). Same-size RGB uint8 arrays; strength 0 returns base."""
    if base.shape != detail.shape or base.ndim != 3 or base.shape[2] != 3:
        raise ValueError('base and detail must be RGB images of the same size')
    if not 0 <= strength <= 1 or sigma <= 0:
        raise ValueError('strength must be in [0, 1] and sigma positive')
    d = detail.astype(np.float32)
    high = d - cv2.GaussianBlur(d, (0, 0), sigma)
    return np.clip(base.astype(np.float32) + strength * high, 0, 255).round().astype(np.uint8)


def compose_detail(base_path, detail_path, out, base_method, detail_method, strength=None, sigma=3.0, root=None):
    """Compose an externally produced base enlargement and generative detail layer (derived_sr).

    The SR models run in separate workers; this only combines their PNG outputs after checking
    both methods and the strength against method-status.json. The result is a derived layer,
    never an observation, and the report records input hashes, method names and strength only.
    """
    import run_manifest
    status = run_manifest.load_status(root) if root else run_manifest.load_status()
    rows = status['enlargement']
    blend = status['detail_blend']['base_plus_attenuated_generative']
    if base_method not in blend['base'] or detail_method not in blend['detail']:
        raise ValueError('methods are not an allowed base/detail pair')
    for m in (base_method, detail_method):
        if rows[m]['status'] == 'rejected':
            raise ValueError(f'method set aside: {m}')
    strength = blend['default_strength'] if strength is None else strength
    if not 0 < strength <= blend['max_strength']:
        raise ValueError(f"strength must be in (0, {blend['max_strength']}]")
    out = check_output(out, base_path)
    base, detail = read_rgb(base_path), read_rgb(detail_path)
    result = blend_detail(base, detail, strength, sigma)
    out.mkdir(parents=True, exist_ok=False)
    write_png(out / 'blend.png', result)
    report = dict(schema=SCHEMA, kind='derived_sr', base_method=base_method, detail_method=detail_method,
                  strength=float(strength), sigma=float(sigma), size=list(result.shape[:2]),
                  base_sha256=sha256(base_path), detail_sha256=sha256(detail_path),
                  note='derived layer, not an observation; generative detail may redraw real features')
    (out / 'report.json').write_text(json.dumps(report, indent=1), encoding='utf-8')
    return report

if __name__ == '__main__':
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source')
    p.add_argument('--out', required=True)
    p.add_argument('--tile', type=int, default=512)
    p.add_argument('--count', type=int, default=8)
    p.add_argument('--factors', type=int, nargs='+', default=[2, 4])
    p.add_argument('--jpeg-quality', type=int)
    p.add_argument('--region', type=int, nargs=3, action='append', metavar=('X0', 'Y0', 'SIZE'),
                   help='manual square crop in native pixels; repeatable; replaces automatic ranking')
    p.add_argument('--compose', nargs=4, metavar=('BASE_PNG', 'DETAIL_PNG', 'BASE_METHOD', 'DETAIL_METHOD'),
                   help='compose a base enlargement and a generative detail layer (needs --out, optional --strength)')
    p.add_argument('--strength', type=float)
    p.add_argument('--enlarge', type=int, metavar='FACTOR',
                   help='enlarge the single --region by FACTOR with Lanczos (no truth available)')
    a = p.parse_args()
    if not a.compose and not a.source:
        p.error('--source is required')
    if a.compose:
        r = compose_detail(a.compose[0], a.compose[1], a.out, a.compose[2], a.compose[3], a.strength)
        print('blend strength', r['strength'], r['size'])
        raise SystemExit(0)
    if a.enlarge:
        if not a.region or len(a.region) != 1:
            p.error('--enlarge needs exactly one --region')
        x, y, s = a.region[0]
        r = enlarge(a.source, a.out, dict(x0=x, y0=y, size=s), a.enlarge)
        print('roundtrip PSNR %.2f SSIM %.4f' % (r['roundtrip']['psnr'], r['roundtrip']['ssim']), r['output_size'])
        raise SystemExit(0)
    regions =[dict(x0=x, y0=y, size=s) for x, y, s in a.region] if a.region else None
    rep = run(a.source, a.out, a.tile, a.count, tuple(a.factors), a.jpeg_quality, regions)
    for k, v in rep['summary'].items():
        print(k, 'PSNR %.2f SSIM %.4f n=%d' % (v['psnr_mean'], v['ssim_mean'], v['n']))
