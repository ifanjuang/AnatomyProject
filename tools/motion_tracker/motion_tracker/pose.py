"""Optional body pose with MediaPipe. The model file is downloaded by the user."""
from pathlib import Path

import cv2
import numpy as np


def detect(video, model_path, fps, first=0, last=None):
    """33 landmarks per frame: image pixels and estimated metric coordinates; [first, last) only."""
    import mediapipe as mp
    from mediapipe.tasks import python as tasks
    from mediapipe.tasks.python import vision

    model = Path(model_path).read_bytes()  # a buffer also works with accented Windows paths
    options = vision.PoseLandmarkerOptions(base_options=tasks.BaseOptions(model_asset_buffer=model),
                                           running_mode=vision.RunningMode.VIDEO)
    landmarker = vision.PoseLandmarker.create_from_options(options)
    capture = cv2.VideoCapture(str(video))
    capture.set(cv2.CAP_PROP_ORIENTATION_AUTO, 1)  # phone videos: some OpenCV builds leave them lying down
    image_points, world = [], []
    for _ in range(first):
        if not capture.grab():
            break
    k = 0
    while last is None or k < last - first:
        ok, frame = capture.read()
        if not ok:
            break
        rgb = np.ascontiguousarray(frame[:, :, ::-1])
        found = landmarker.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), int(k * 1000 / fps))
        k += 1
        if found.pose_landmarks:
            height, width = frame.shape[:2]
            image_points.append([[round(p.x * width, 2), round(p.y * height, 2)] for p in found.pose_landmarks[0]])
            world.append([[round(p.x, 4), round(p.y, 4), round(p.z, 4)] for p in found.pose_world_landmarks[0]])
        else:
            image_points.append(None)
            world.append(None)
    landmarker.close()
    return dict(provider="MediaPipe Pose Landmarker", landmarks_px=image_points, landmarks_world_m=world,
                note="Profondeur estimée par le modèle, non mesurée.")


def estimated_scale(pose):
    """mm per pixel from the model's trunk length (shoulders to hips); an estimate."""
    ratios = []
    for pixels, world in zip(pose["landmarks_px"], pose["landmarks_world_m"]):
        if pixels is None or world is None:
            continue
        p, w = np.array(pixels), np.array(world)
        trunk_px = np.linalg.norm((p[11] + p[12] - p[23] - p[24]) / 2)
        if trunk_px > 1:
            ratio = 1000 * np.linalg.norm((w[11] + w[12] - w[23] - w[24]) / 2) / trunk_px
            if np.isfinite(ratio) and ratio > 0:
                ratios.append(ratio)
    if not ratios:
        raise ValueError("Échelle inconnue. Cadrez épaules et hanches ou utilisez une règle.")
    return float(np.median(ratios))
