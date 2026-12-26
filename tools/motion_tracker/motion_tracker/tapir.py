"""Optional point tracker: BootsTAPIR (google-deepmind/tapnet, Apache-2.0).

Needs torch, the tapnet package and the PyTorch checkpoint; none is in this repo.
"""
import cv2
import numpy as np

CHUNK, CROP = 48, 384


def load(checkpoint):
    import torch
    from tapnet.torch import tapir_model

    model = tapir_model.TAPIR(pyramid_level=1)
    model.load_state_dict(torch.load(str(checkpoint), map_location="cpu", weights_only=True))
    device = "cuda" if torch.cuda.is_available() else "cpu"
    return model.to(device).eval(), device


def track(loaded, frames, seeds, crop=True):
    """Same contract as engine.track_point; error is 1 - visibility probability.

    With `crop`, only a window around the first seed is analysed (stabilised frames).
    """
    import torch

    model, device = loaded
    n = len(frames)
    height, width = frames[0].shape
    first = np.asarray(seeds[min(seeds)], dtype=np.float64)
    x0, y0, w, h = 0, 0, width, height
    if crop:
        w, h = min(CROP, width), min(CROP, height)
        x0 = int(np.clip(first[0] - w / 2, 0, width - w))
        y0 = int(np.clip(first[1] - h / 2, 0, height - h))
    size = CROP
    scale = np.array((size / w, size / h))

    def prepare(k):
        return cv2.resize(frames[k][y0:y0 + h, x0:x0 + w], (size, size), interpolation=cv2.INTER_LINEAR)

    position, error = np.full((n, 2), np.nan), np.full(n, np.nan)
    ordered = sorted((int(k), v) for k, v in seeds.items())
    for start in range(0, n, CHUNK):
        chunk = list(range(start, min(start + CHUNK, n)))
        seed, xy = min(ordered, key=lambda s: abs(s[0] - (start + len(chunk) // 2)))
        video = np.stack([prepare(seed)] + [prepare(k) for k in chunk])
        video = torch.from_numpy(np.repeat(video[None, ..., None], 3, axis=-1)).float().to(device) / 127.5 - 1
        x, y = (np.asarray(xy) - (x0, y0)) * scale
        query = torch.tensor([[[0.0, y, x]]], dtype=torch.float32, device=device)
        with torch.inference_mode():
            out = model(video, query)
        tracks = out["tracks"][0, 0, 1:].cpu().numpy()
        visible = ((1 - torch.sigmoid(out["occlusion"])) * (1 - torch.sigmoid(out["expected_dist"])))[0, 0, 1:]
        visible = visible.cpu().numpy()
        for i, k in enumerate(chunk):
            error[k] = 1 - visible[i]
            if visible[i] > .5:
                position[k] = tracks[i] / scale + (x0, y0)
    return position, error
