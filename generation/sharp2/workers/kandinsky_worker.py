"""Runs inside the Kandinsky ImageSR worker environment; never imported by the main environment.

Usage: python -I kandinsky_worker.py JOB.json
Job: {"model_dir": ..., "level": 0..8, "in_dir": ..., "out_dir": ..., "items": [{"name": str, "factor": 1|2|4}]}
Offline, seed 0, bfloat16, model loaded once. Output is generative: it invents detail.
"""
import json
import os
import re
import sys
from pathlib import Path

os.environ['HF_HUB_OFFLINE'] = '1'
import torch
from kandinsky_image_sr import KandinskyImageSRPipeline

job = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
assert 0 <= job['level'] <= 8
pipe = KandinskyImageSRPipeline.from_pretrained(job['model_dir'], dtype=torch.bfloat16).to('cuda')
out = Path(job['out_dir']); out.mkdir(parents=True, exist_ok=True)
for item in job['items']:
    assert re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,31}', item['name']) and item['factor'] in (1, 2, 4)
    torch.manual_seed(0)
    with torch.inference_mode():
        image = pipe(str(Path(job['in_dir']) / f"{item['name']}.png"), upscale_factor=item['factor'], creativity=job['level']).images[0]
    image.save(out / f"{item['name']}.png")
    print(item['name'], image.size, flush=True)
