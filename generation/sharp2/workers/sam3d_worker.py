"""SAM-3D-Body worker: run inside ITS OWN environment, offline, one job file.

Job JSON: {"src_dir", "checkpoint", "mhr", "image", "out_dir", "runs": [{"name", "bbox": [x0,y0,x1,y1],
"focal_px": number or null}]}. The image is read EXIF-oriented as RGB (the frame is recorded in the output).
`focal_px` null keeps the model's default camera (focal = image diagonal); a number builds a pinhole K with
the principal point at the image centre. The focal length is a camera HYPOTHESIS, never a measurement.
Writes <name>.npz per run and summary.json (no paths, no photo name). Does not touch the input image.
"""
import json
import os
import sys
import warnings
from pathlib import Path

os.environ['HF_HUB_OFFLINE'] = '1'
os.environ['MOMENTUM_ENABLED'] = '1'      # defined -> TorchScript MHR (no pymomentum)
warnings.simplefilter('ignore')

import numpy as np
import torch
from PIL import Image, ImageOps


def main(job_path):
    job = json.loads(Path(job_path).read_text(encoding='utf-8'))
    sys.path.insert(0, job['src_dir'])
    from sam_3d_body import load_sam_3d_body, SAM3DBodyEstimator
    im = ImageOps.exif_transpose(Image.open(job['image']).convert('RGB'))
    img = np.asarray(im)
    H, W = img.shape[:2]
    model, cfg = load_sam_3d_body(job['checkpoint'], device=torch.device('cuda'), mhr_path=job['mhr'])
    est = SAM3DBodyEstimator(sam_3d_body_model=model, model_cfg=cfg, human_detector=None, human_segmentor=None, fov_estimator=None)
    out = Path(job['out_dir']); out.mkdir(parents=True, exist_ok=True)
    summary = dict(frame_hw=[H, W], runs={})
    for run in job['runs']:
        f = run.get('focal_px')
        k = None if f is None else torch.tensor([[[f, 0, (W - 1) / 2], [0, f, (H - 1) / 2], [0, 0, 1.]]], dtype=torch.float32)
        res = est.process_one_image(img, bboxes=np.asarray(run['bbox'], dtype=np.float32), cam_int=k)
        if not res:
            summary['runs'][run['name']] = dict(persons=0)
            continue
        r = res[0]
        keep = {n: np.asarray(r[n]) for n in ('bbox', 'focal_length', 'pred_keypoints_3d', 'pred_keypoints_2d', 'pred_vertices', 'pred_cam_t',
                                              'global_rot', 'body_pose_params', 'hand_pose_params', 'scale_params', 'shape_params',
                                              'expr_params', 'mhr_model_params')}
        np.savez_compressed(out / f"{run['name']}.npz", **keep)
        summary['runs'][run['name']] = dict(persons=len(res), focal_in=f, focal_out=float(np.ravel(r['focal_length'])[0]),
                                            vertices=list(keep['pred_vertices'].shape), cam_t=[float(x) for x in np.ravel(r['pred_cam_t'])])
    (out / 'summary.json').write_text(json.dumps(summary, indent=1), encoding='utf-8')
    print(json.dumps(summary))


if __name__ == '__main__':
    main(sys.argv[1])
