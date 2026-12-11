"""Read-only SAPIENS camera audit in the exact RGB reference grid.
No automatic focal selection, geometric transformation or publication.
Uses the existing robust held-out tile projection fit, not a guessed scale-to-focal formula.
"""
import argparse
import json
from pathlib import Path
import numpy as np
from PIL import Image
from camera_contract import intrinsics
from metric_integrity import digest
from pointmap_validation import reprojection_report
from source_adapters import sapiens_input_contract


def audit(raw, image, focal_px):
    raw,image=map(Path,(raw,image))
    raw_sha,image_sha=digest(raw),digest(image)
    with Image.open(image) as im: shape=(im.height,im.width)
    K=intrinsics(focal_px,shape)
    with np.load(raw,allow_pickle=False) as d:
        if str(d['image_sha256'].item())!=image_sha:raise ValueError('Pointmap RGB digest mismatch')
        _,contract=sapiens_input_contract(d)
        if contract['adapter']!='sapiens2_transformers_v5.25_contract':raise ValueError('Explicit native SAPIENS contract required')
        # A global scale cancels in X/Z and Y/Z, so do not divide twice.
        report=reprojection_report(d['points'],d['alpha'],shape,d['rgb_to_map'],d['axes'],K)
    if digest(raw)!=raw_sha or digest(image)!=image_sha:raise ValueError('Input changed during audit')
    return dict(schema='sharp2.pointmap_camera_audit/1',reference_K=K.tolist(),raw_sha256=raw_sha,image_sha256=image_sha,
                source_contract=contract,reprojection=report,auto_applied=False,metric_validated=False,
                independent_view_validated=False,geometry_published=False,
                role='implicit projection of predicted XYZ only; not independent camera ground truth')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('raw',type=Path);p.add_argument('image',type=Path);p.add_argument('--focal-px',required=True,type=float);a=p.parse_args()
    print(json.dumps(audit(a.raw,a.image,a.focal_px),indent=2,allow_nan=False))

if __name__=='__main__':main()
