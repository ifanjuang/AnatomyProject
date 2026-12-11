"""LichtFeld off-axis light-field quilt helper.

This module is imported inside LichtFeld Studio.  It uses the native
render_lightfield_view_u8 API and parallel cameras; no toe-in rotation is used.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image


def quilt_offsets(view_count: int, baseline_world: float) -> np.ndarray:
    if view_count < 1:
        raise ValueError("view_count must be positive")
    if not math.isfinite(baseline_world) or baseline_world < 0:
        raise ValueError("invalid baseline")
    if view_count == 1:
        return np.array([0.0])
    return np.linspace(-baseline_world / 2.0, baseline_world / 2.0, view_count)


def focus_shift_px(offset_world: float, focus_distance: float, height: int, fov_deg: float) -> float:
    if focus_distance <= 0 or height < 1 or not 1 <= fov_deg <= 120:
        raise ValueError("invalid light-field camera parameters")
    fy = height / (2.0 * math.tan(math.radians(fov_deg) / 2.0))
    return float(fy * offset_world / focus_distance)


def render_quilt(output: str | Path, *, columns: int, rows: int,
                 view_width: int, view_height: int, fov_deg: float,
                 baseline_world: float, focus_distance: float,
                 near_distance: float = 0.0, far_distance: float = 100000.0,
                 panel: str = "main") -> dict:
    import lichtfeld as lf
    if columns < 1 or rows < 1:
        raise ValueError("invalid quilt grid")
    view_count = columns * rows
    if max(view_width, view_height) > 2048:
        raise ValueError("LichtFeld light-field views are limited to 2048x2048")
    if not (0 <= near_distance < far_distance):
        raise ValueError("invalid clipping range")
    info = lf.get_current_view(panel)
    if info is None:
        raise RuntimeError("no active LichtFeld view")
    # Rebuild a stable look-at frame using the current eye/pivot.  Every light-field
    # view uses the same rotation, and the eye is shifted along local camera X.
    eye = np.asarray(info.translation, float)
    target = np.asarray(info.pivot, float)
    forward = target - eye
    fn = float(np.linalg.norm(forward))
    if fn < 1e-9:
        raise ValueError("current camera eye and pivot coincide")
    forward /= fn
    up = np.array([0.0, 1.0, 0.0], float)
    local_x = np.cross(forward, up)
    xn = float(np.linalg.norm(local_x))
    if xn < 1e-9:
        up = np.array([0.0, 0.0, 1.0], float)
        local_x = np.cross(forward, up); xn = float(np.linalg.norm(local_x))
    local_x /= xn
    offsets = quilt_offsets(view_count, float(baseline_world))
    canvas = np.zeros((rows * view_height, columns * view_width, 3), np.uint8)
    for index, b in enumerate(offsets):
        shifted_eye = eye + local_x * float(b)
        r, t = lf.look_at(tuple(shifted_eye), tuple(target + local_x * float(b)))
        shift = focus_shift_px(float(b), float(focus_distance), int(view_height), float(fov_deg))
        image = lf.render_lightfield_view_u8(r, t, int(view_width), int(view_height),
                                             fov=float(fov_deg), shift_x=shift,
                                             near_distance=float(near_distance), far_distance=float(far_distance))
        if image is None:
            raise RuntimeError(f"light-field render failed at view {index}")
        arr = image.numpy() if hasattr(image, "numpy") else np.asarray(image)
        rr, cc = divmod(index, columns)
        canvas[rr * view_height:(rr + 1) * view_height,
               cc * view_width:(cc + 1) * view_width] = np.asarray(arr, np.uint8)
    out = Path(output).resolve(); out.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(canvas, "RGB").save(out)
    return {"output": str(out), "views": view_count, "columns": columns, "rows": rows,
            "view_size": [view_width, view_height], "baseline_world": baseline_world,
            "focus_distance": focus_distance, "fov_deg": fov_deg}
