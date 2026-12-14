"""Mark what a single source photo does not support in a turned Direct GS view.

Per pixel: `hole` (not enough coverage), `grazing` (covered mostly by splats the
photo only saw at a grazing angle) or `supported`. This is a diagnostic of the
source view's support: `supported` does not mean geometrically correct.
"""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.spatial.transform import Rotation
import torch

from camera_contract import resize_crop
from compare_direct_photo import load_gaussians, load_still
from dataset_transaction import staged_dataset
from enhanced_ply import to_linear, to_srgb
from inspect_uv0 import verify_seals
from metric_artifacts import atomic_manifest
from perspective_audit import camera

SUPPORTED, GRAZING, HOLE = 0, 1, 2
COLORS = {GRAZING: (255, 170, 0), HOLE: (255, 0, 200)}


def grazing_splats(means, quats, min_cosine=.25):
    """True where the splat normal is nearly perpendicular to the source ray.

    The source camera is the origin. A cosine of .25 is a surface seen at more
    than 75.5 degrees: one photo pixel spans at least four times its width.
    """
    if not 0 < min_cosine < 1:
        raise ValueError('min cosine must be between 0 and 1')
    normal = Rotation.from_quat(np.asarray(quats)[:, [1, 2, 3, 0]]).as_matrix()[:, :, 2]
    ray = np.asarray(means, dtype=float)
    ray = ray / np.linalg.norm(ray, axis=1, keepdims=True)
    return np.abs(np.einsum('ni,ni->n', normal, ray)) < min_cosine


def classify(alpha, grazing_alpha, min_alpha=.9, max_grazing=.5):
    """Label each pixel from total alpha and the alpha owed to grazing splats."""
    alpha, grazing_alpha = np.asarray(alpha), np.asarray(grazing_alpha)
    labels = np.full(alpha.shape, SUPPORTED, dtype=np.uint8)
    labels[grazing_alpha > max_grazing * alpha] = GRAZING
    labels[alpha < min_alpha] = HOLE
    return labels


def mark_views(gaussians, grazing, K, hw, folder, angles, backend, *, device='cpu', pivot=None):
    """Render each yaw, write the image, the label map and the overlay."""
    t = lambda a: torch.as_tensor(np.asarray(a), dtype=torch.float32, device=device)
    means, quats, scales, opacities = (t(gaussians[key]) for key in ('means', 'quats', 'scales', 'opacities'))
    rgb = t(to_linear(gaussians['srgb']))
    flag = t(np.repeat(np.asarray(grazing, dtype=np.float32)[:, None], 3, axis=1))
    height, width = hw
    k = np.array(K, dtype=float)
    k[:2, 2] += .5
    if pivot is None:
        pivot = [0, 0, float(np.median(gaussians['means'][:, 2]))]
    rows = []
    for angle in angles:
        view = camera(t(pivot), angle, 0)
        points, rotations, extrinsic = means, quats, view
        if device == 'cpu':
            # The CPU reference raster accepts identity extrinsics only.
            points = means @ view[:3, :3].T + view[:3, 3]
            turned = Rotation.from_matrix(view[:3, :3].numpy()) * Rotation.from_quat(
                np.asarray(gaussians['quats'])[:, [1, 2, 3, 0]])
            rotations, extrinsic = t(turned.as_quat()[:, [3, 0, 1, 2]]), torch.eye(4)
        options = dict(render_mode='RGB', near_plane=1e-6, rasterize_mode='classic')
        if device != 'cpu':
            options['packed'] = True
        images = []
        for color in (rgb, flag):
            image, alpha, _ = backend(points, rotations, scales, opacities, color, extrinsic[None], t(k)[None],
                                      width, height, **options)
            images.append(image[0, ..., :3].cpu().numpy())
        alpha = alpha[0, ..., 0].cpu().numpy().clip(0, 1)
        labels = classify(alpha, images[1][..., 0])
        picture = np.rint(to_srgb(images[0].clip(0, 1)) * 255).astype(np.uint8)
        overlay = picture.copy()
        for label, color in COLORS.items():
            overlay[labels == label] = np.rint(.35 * picture[labels == label] + .65 * np.array(color))
        tag = f'yaw_{angle:+03d}'
        Image.fromarray(picture).save(folder / f'{tag}_rgb.png')
        Image.fromarray(labels).save(folder / f'{tag}_labels.png')
        Image.fromarray(overlay).save(folder / f'{tag}_overlay.png')
        rows.append(dict(yaw=angle, pixels=int(labels.size),
                         supported=int((labels == SUPPORTED).sum()),
                         grazing=int((labels == GRAZING).sum()),
                         hole=int((labels == HOLE).sum())))
    return rows


def run(job, destination, angles=(0, -15, 15), min_cosine=.25):
    from raster_backend import RasterBackend
    job = Path(job).resolve(strict=True)
    out = Path(destination).absolute()
    if any(out.resolve().is_relative_to(p) for p in (job, Path(__file__).resolve().parents[2])):
        raise ValueError('choose a new output directory outside the job and repository')
    seals = {}
    row, ply, _ = load_still(job, 'surface', seals)
    verify_seals(seals)
    gaussians = load_gaussians(ply)
    gh, gw = row['processed_hw']
    K = resize_crop(np.asarray(row['intrinsics']), 1., 1.)
    grazing = grazing_splats(gaussians['means'], gaussians['quats'], min_cosine)
    with staged_dataset(out) as stage:
        stage.mkdir()
        views = mark_views(gaussians, grazing, K, (gh, gw), stage, angles, RasterBackend(), device='cuda')
        verify_seals(seals)
        report = dict(schema='sharp2.observation_mask/1', splats=len(grazing), grazing_splats=int(grazing.sum()),
                      min_cosine=min_cosine, min_alpha=.9, max_grazing_share=.5,
                      labels=dict(supported=SUPPORTED, grazing=GRAZING, hole=HOLE),
                      note='out-of-frame borders count as holes; supported does not mean correct', views=views,
                      independent_view_validated=False, geometry_published=False)
        atomic_manifest(stage / 'report.json', report)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('job', help='Direct GS still job with surface sampling')
    parser.add_argument('--output', required=True, help='new folder outside the job and repository')
    parser.add_argument('--angles', type=int, nargs='+', default=[0, -15, 15])
    parser.add_argument('--min-cosine', type=float, default=.25)
    args = parser.parse_args()
    print(json.dumps(run(args.job, args.output, args.angles, args.min_cosine)['views']))
