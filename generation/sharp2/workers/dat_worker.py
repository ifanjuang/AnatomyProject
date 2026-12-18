"""Runs inside the DAT/HAT worker environment (torch + spandrel); never imported by the main environment.

Usage: python -I dat_worker.py JOB.json
Job: {"model_path": ..., "in_dir": ..., "out_dir": ..., "items": [{"name": str, "factor": 2|4}]}
The model is a x4 network loaded through spandrel (state dict only). For factor 2 the x4 output is
reduced by a 2x2 box average (equivalent to area interpolation). Weights stay outside the repository.
"""
import json
import re
import sys
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from spandrel import ImageModelDescriptor, ModelLoader

job = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
model = ModelLoader().load_from_file(job['model_path'])
assert isinstance(model, ImageModelDescriptor) and model.scale == 4, 'expected a x4 image model'
model.cuda().eval()
out = Path(job['out_dir']); out.mkdir(parents=True, exist_ok=True)
for item in job['items']:
    assert re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,31}', item['name']) and item['factor'] in (2, 4)
    rgb = np.asarray(Image.open(Path(job['in_dir']) / f"{item['name']}.png").convert('RGB'), dtype=np.float32) / 255.
    x = torch.from_numpy(rgb).permute(2, 0, 1)[None].cuda()
    with torch.inference_mode():
        y = model(x)
    img = (y[0].clamp(0, 1).permute(1, 2, 0).float().cpu().numpy() * 255.0 + 0.5).astype(np.uint8)
    if item['factor'] == 2:
        h, w = img.shape[:2]
        img = ((img.reshape(h // 2, 2, w // 2, 2, 3).astype(np.uint32).sum((1, 3)) + 2) // 4).astype(np.uint8)
    Image.fromarray(img).save(out / f"{item['name']}.png")
    print(item['name'], img.shape, flush=True)
