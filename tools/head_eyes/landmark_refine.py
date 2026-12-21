"""Refine face landmarks on tight, upright crops and keep the median.

A detector run on a whole photo can drift by several percent of the eye distance.
Agreement between crops also gives a dispersion that the caller can use as a gate.
"""

import cv2
import numpy as np

EYE_OUTER = (33, 263)  # MediaPipe ids: subject's right and left outer eye corners


def refine_landmarks(image, initial, detect, *, eyes=EYE_OUTER, zooms=(1.35, 1.6, 2.0, 2.6),
                     angles=(-12, 0, 12), size=1024, passes=2, min_hits=5):
    """Return ``(landmarks, report)``.

    ``detect(crop)`` returns an ``(n, 2)`` array in crop pixels, or ``None``.
    When too few crops agree, the initial landmarks are returned unchanged.
    """
    initial = np.asarray(initial, float)
    current = initial
    for _ in range(passes):
        centre = (current.min(0) + current.max(0)) / 2
        span = np.ptp(current, axis=0).max()
        axis = current[eyes[1]] - current[eyes[0]]
        distance = np.linalg.norm(axis)
        roll = np.degrees(np.arctan2(axis[1], axis[0]))
        hits = []
        for zoom in zooms:
            for angle in angles:
                matrix = cv2.getRotationMatrix2D(tuple(map(float, centre)), roll + angle, size / (span * zoom))
                matrix[:, 2] += size / 2 - centre
                found = detect(cv2.warpAffine(image, matrix, (size, size), flags=cv2.INTER_AREA))
                if found is None:
                    continue
                found = (np.asarray(found, float) - matrix[:, 2]) @ np.linalg.inv(matrix[:, :2]).T
                if np.linalg.norm(found.mean(0) - current.mean(0)) < 0.4 * distance:
                    hits.append(found)
        if len(hits) < min_hits:
            return initial, {"refined": False, "hits": len(hits)}
        current = np.median(hits, axis=0)

    def spread(points):
        return float(100 * np.linalg.norm(points - current, axis=1).mean() / distance)

    return current, {"refined": True, "hits": len(hits), "shift_pct": spread(initial),
                     "dispersion_pct": float(np.median([spread(h) for h in hits]))}
