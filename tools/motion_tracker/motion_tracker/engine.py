"""Video tracking engine: points, regions, camera motion. No UI, no ML."""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

import cv2
import numpy as np

from . import body, cadence

PROJECT_SCHEMA = "gs.motion_project.v1"
ROLES = ("reference", "point", "region")
CAMERAS = ("auto", "fixe", "mobile")
LK = dict(winSize=(31, 31), maxLevel=3)


@dataclass
class Track:
    name: str
    role: str = "point"
    seeds: dict = field(default_factory=dict)  # frame -> [x, y], or polygon for a region
    snap_dark: bool = False  # re-centre on a dark mark (mole, tattoo, sticker)


@dataclass
class Clip:
    """A named part of the video: [first, last) frames, and who and what it shows."""
    name: str
    first: int
    last: int
    subject: str = ""  # code name, never a real one
    detail: str = ""

    def __post_init__(self):
        self.name, self.subject, self.detail = self.name.strip(), self.subject.strip(), self.detail.strip()
        if not self.name:
            raise ValueError("Donnez un nom à l'extrait")
        if not 0 <= self.first < self.last:
            raise ValueError("La fin de l'extrait doit suivre son début")
        if not re.fullmatch(r"[\w-]{0,40}", self.subject):
            raise ValueError("Sujet : un nom de code sans espace (lettres, chiffres, tirets), par exemple S01")


@dataclass
class Project:
    video: str
    tracks: list = field(default_factory=list)
    segments: list = field(default_factory=list)  # [first, last) frame ranges to analyse
    mm_per_px: float = 0.0
    scale_source: str = "absente"  # "mesuree", "estimee" or "absente"
    frame: str = "pose"  # axes: "pose" (or image), or "marques" built from three reference marks
    fps: float = 0.0  # real capture rate when the file says otherwise; 0 keeps the file's
    clips: list = field(default_factory=list)
    camera: str = "auto"  # "fixe" (tripod), "mobile" (hand-held), or "auto": looked for in the background

    def save(self, path):
        data = dict(asdict(self), schema=PROJECT_SCHEMA)
        Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    @classmethod
    def load(cls, path):
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if data.pop("schema", None) != PROJECT_SCHEMA:
            raise ValueError("Unsupported project schema")
        data["tracks"] = [Track(**{**t, "seeds": {int(k): v for k, v in t["seeds"].items()}})
                          for t in data["tracks"]]
        data["clips"] = [Clip(**c) for c in data.get("clips", [])]
        project = cls(**data)
        if len({c.name for c in project.clips}) != len(project.clips):
            raise ValueError("Deux extraits portent le même nom")
        for track in project.tracks:
            if track.role not in ROLES:
                raise ValueError(f"Unknown role: {track.role}")
        if project.frame not in ("pose", "marques"):
            raise ValueError(f"Unknown frame: {project.frame}")
        if project.camera not in CAMERAS:
            raise ValueError(f"Unknown camera: {project.camera}")
        return project

    def part(self, first, last):
        """The same project limited to [first, last), with frame numbers starting at 0."""
        tracks = [replace(t, seeds={k - first: v for k, v in t.seeds.items() if first <= k < last}) for t in self.tracks]
        missing = [t.name for t in tracks if not t.seeds]
        if missing:
            raise ValueError("Repères à placer dans cet extrait : " + ", ".join(missing))
        segments = [[max(a, first) - first, min(b, last) - first] for a, b in self.segments if a < last and b > first]
        return replace(self, tracks=tracks, segments=segments, clips=[])


def file_name(text):
    return re.sub(r"[^\w-]+", "_", text)[:60]


def video_info(path):
    """Number of frames announced by the file, and frame rate, without decoding it."""
    capture = cv2.VideoCapture(str(path))
    capture.set(cv2.CAP_PROP_ORIENTATION_AUTO, 1)  # phone videos: some OpenCV builds leave them lying down
    if not capture.isOpened():
        raise ValueError(f"Cannot open video: {path}")
    count, fps = int(capture.get(cv2.CAP_PROP_FRAME_COUNT)), float(capture.get(cv2.CAP_PROP_FPS))
    capture.release()
    if count <= 0 or not fps > 0:
        raise ValueError("Video has no frames or no frame rate")
    return count, fps


def load_video(path, max_frames=6000, first=0, last=None, with_times=False):
    """Frames [first, last) in grayscale (default: all), the frame rate and, on request, the instant of each frame (s)."""
    capture = cv2.VideoCapture(str(path))
    capture.set(cv2.CAP_PROP_ORIENTATION_AUTO, 1)  # phone videos: some OpenCV builds leave them lying down
    if not capture.isOpened():
        raise ValueError(f"Cannot open video: {path}")
    fps = float(capture.get(cv2.CAP_PROP_FPS))
    for _ in range(first):  # counted from the start: seeking is not exact with every codec
        if not capture.grab():
            break
    frames, times = [], []
    while last is None or len(frames) < last - first:
        ok, image = capture.read()
        if not ok:
            break
        frames.append(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY))
        times.append(capture.get(cv2.CAP_PROP_POS_MSEC) / 1000)
        if len(frames) > max_frames:
            raise ValueError(f"Plus de {max_frames} images : choisissez un extrait plus court")
    if not frames or not fps > 0:
        raise ValueError("Video has no frames or no frame rate")
    return (frames, fps, np.array(times)) if with_times else (frames, fps)


def _dark_centre(image, point, radius=6):
    """Sub-pixel centre of the darkest small blob near `point`, or None."""
    x, y = int(round(point[0])), int(round(point[1]))
    r = radius + 8
    if not (r <= x < image.shape[1] - r and r <= y < image.shape[0] - r):
        return None
    patch = image[y - r:y + r + 1, x - r:x + r + 1].astype(np.float32)
    response = cv2.GaussianBlur(patch, (0, 0), 6) - cv2.GaussianBlur(patch, (0, 0), 1.8)
    window = response[8:-8, 8:-8]
    yy, xx = np.mgrid[-radius:radius + 1, -radius:radius + 1]
    weighted = window * np.exp(-(xx ** 2 + yy ** 2) / (2 * (radius * .7) ** 2))
    j, i = np.unravel_index(weighted.argmax(), weighted.shape)
    if window[j, i] <= 3:
        return None

    def vertex(a, b, c):
        d = a - 2 * b + c
        return 0.0 if d == 0 else float(np.clip(.5 * (a - c) / d, -.5, .5))

    j8, i8 = j + 8, i + 8
    return (x - radius + i + vertex(*response[j8, i8 - 1:i8 + 2]),
            y - radius + j + vertex(*response[j8 - 1:j8 + 2, i8]))


def _step(previous, image, points):
    """Lucas-Kanade with a forward-backward check; returns points and errors (px)."""
    source = np.float32(points).reshape(-1, 1, 2)
    target, status, _ = cv2.calcOpticalFlowPyrLK(previous, image, source, None, **LK)
    back, status_back, _ = cv2.calcOpticalFlowPyrLK(image, previous, target, None, **LK)
    error = np.linalg.norm((back - source).reshape(-1, 2), axis=1)
    error[(status.ravel() == 0) | (status_back.ravel() == 0)] = np.inf
    return target.reshape(-1, 2).astype(np.float64), error


def track_point(frames, seeds, snap_dark=False, max_error=1.5):
    """Positions (n, 2) with NaN where lost, and the forward-backward error.

    Each seed is a manual correction: every frame takes the result started from
    the nearest seed, and nothing is guessed after the point is lost.
    """
    n = len(frames)
    position, error = np.full((n, 2), np.nan), np.full(n, np.nan)
    distance = np.full(n, np.inf)
    for seed, xy in sorted(seeds.items()):
        seed = int(seed)
        if not 0 <= seed < n:
            raise ValueError("Seed outside the video")
        start = np.asarray(xy, dtype=np.float64)
        if snap_dark:
            start = np.asarray(_dark_centre(frames[seed], start) or start)
        position[seed], error[seed], distance[seed] = start, 0.0, 0
        for order in (range(seed + 1, n), range(seed - 1, -1, -1)):
            current, previous = start, seed
            for k in order:
                if abs(k - seed) > distance[k]:
                    break
                moved, fb = _step(frames[previous], frames[k], current[None])
                if not fb[0] <= max_error:
                    break
                current = moved[0]
                if snap_dark:
                    centre = _dark_centre(frames[k], current)
                    if centre is not None and np.hypot(*(np.subtract(centre, current))) < 4:
                        current = np.asarray(centre)
                position[k], error[k], distance[k] = current, fb[0], abs(k - seed)
                previous = k
    return position, error


def track_region(frames, seeds, max_error=1.5):
    """Centroid and apparent area ratio of a polygon drawn on one frame.

    The area is the 2D projected area relative to the drawing frame, not a volume.
    """
    n = len(frames)
    seed, polygon = sorted(seeds.items())[0]
    seed, polygon = int(seed), np.asarray(polygon, dtype=np.float32)
    if polygon.ndim != 2 or len(polygon) < 3:
        raise ValueError("A region needs at least three corners")
    mask = np.zeros(frames[seed].shape, np.uint8)
    cv2.fillPoly(mask, [np.rint(polygon).astype(np.int32)], 255)
    features = cv2.goodFeaturesToTrack(frames[seed], 80, .005, 5, mask=mask)
    if features is None or len(features) < 8:
        raise ValueError("Not enough texture in this region")
    features = features.reshape(-1, 2).astype(np.float64)
    centre0 = polygon.mean(axis=0).astype(np.float64)
    position, area = np.full((n, 2), np.nan), np.full(n, np.nan)
    position[seed], area[seed] = centre0, 1.0
    for order in (range(seed + 1, n), range(seed - 1, -1, -1)):
        start, current, alive, previous = features.copy(), features.copy(), np.ones(len(features), bool), seed
        centre, scale = centre0.copy(), 1.0
        for k in order:
            moved, fb = _step(frames[previous], frames[k], current[alive])
            keep = fb <= max_error
            index = np.flatnonzero(alive)
            current[index] = moved
            alive[index[~keep]] = False
            if alive.sum() < 6:
                break
            matrix, _ = cv2.estimateAffine2D(np.float32(start[alive]), np.float32(current[alive]),
                                             ransacReprojThreshold=2.0)
            if matrix is None:
                break
            position[k] = matrix[:, :2] @ centre0 + matrix[:, 2]
            area[k] = abs(np.linalg.det(matrix[:, :2]))
            previous = k
    return position, area


def stabilised(frames, transforms):
    """Frames warped into the frame of one body segment (computed on demand)."""
    return [cv2.warpAffine(f, m[:2], (body.CANVAS_W, body.CANVAS_H), flags=cv2.INTER_LINEAR,
                           borderMode=cv2.BORDER_REPLICATE) for f, m in zip(frames, transforms)]


def _back(transforms, positions):
    out = np.full_like(positions, np.nan)
    for k in np.flatnonzero(np.isfinite(positions[:, 0])):
        out[k] = body.apply(np.linalg.inv(transforms[k]), positions[k])
    return out


def camera_motion(frames, subject_boxes):
    """Cumulative camera transform (n, 3, 3) from features outside the subject, and the frames where it was lost."""
    total, out, lost = np.eye(3), [np.eye(3)], []
    for k in range(1, len(frames)):
        mask = np.full(frames[k].shape, 255, np.uint8)
        x0, y0, x1, y1 = subject_boxes[k - 1]
        mask[max(int(y0), 0):int(y1), max(int(x0), 0):int(x1)] = 0
        features, found = cv2.goodFeaturesToTrack(frames[k - 1], 400, .01, 7, mask=mask), False
        if features is not None and len(features) >= 12:
            moved, fb = _step(frames[k - 1], frames[k], features.reshape(-1, 2))
            keep = fb <= 1.0
            if keep.sum() >= 12:
                matrix, _ = cv2.estimateAffinePartial2D(features.reshape(-1, 2)[keep].astype(np.float32),
                                                        moved[keep].astype(np.float32), ransacReprojThreshold=2.0)
                if matrix is not None:
                    total, found = np.vstack((matrix, (0, 0, 1))) @ total, True
        if not found:
            lost.append(k)
        out.append(total)
    return np.array(out), lost


def camera_check(frames, boxes, samples=20):
    """Does the background move? Frames spread over the video, each compared directly with the first.

    Nothing accumulates, so tracking noise does not look like a slow drift.
    """
    height, width = frames[0].shape
    corners = np.array(((0, 0), (width, 0), (0, height), (width, height)), float)
    moved, unseen = 0.0, 0
    chosen = np.unique(np.linspace(1, len(frames) - 1, min(samples, max(len(frames) - 1, 1))).astype(int)) if len(frames) > 1 else []
    for k in chosen:
        mask = np.full((height, width), 255, np.uint8)
        for x0, y0, x1, y1 in (boxes[0], boxes[k]):
            mask[max(int(y0), 0):max(int(y1), 0), max(int(x0), 0):max(int(x1), 0)] = 0
        features, matrix = cv2.goodFeaturesToTrack(frames[0], 400, .01, 7, mask=mask), None
        if features is not None and len(features) >= 12:
            there, fb = _step(frames[0], frames[k], features.reshape(-1, 2))
            keep = fb <= 1.0
            if keep.sum() >= max(12, .3 * len(keep)):
                matrix, _ = cv2.estimateAffinePartial2D(features.reshape(-1, 2)[keep].astype(np.float32),
                                                        there[keep].astype(np.float32), ransacReprojThreshold=2.0)
        if matrix is None:
            unseen += 1
        else:
            moved = max(moved, float(np.linalg.norm(corners @ matrix[:, :2].T + matrix[:, 2] - corners, axis=1).max()))
    seen = len(chosen) - unseen
    return dict(deplacement_max_px=round(moved, 2), images_comparees=len(chosen), images_sans_decor=unseen,
                fixe=None if seen < max(1, .5 * len(chosen)) else bool(unseen == 0 and moved <= max(1.0, .001 * width)))


def subject_boxes(positions, shape, margin=.2):
    """Full-height column around the tracked points: the legs and head of a standing
    person are not background. The previous column is kept when all points are lost."""
    height, width = shape
    boxes, last = [], (0, 0, 0, 0)
    stack = np.stack(positions)
    for k in range(stack.shape[1]):
        points = stack[:, k][np.isfinite(stack[:, k, 0])]
        if len(points):
            left, right = points[:, 0].min(), points[:, 0].max()
            pad = max(margin * width, .6 * (right - left))
            last = (left - pad, 0, right + pad, height)
        boxes.append(last)
    return boxes


def marks_frame(positions):
    """Origin and downward axis from three marks: the first, and the middle of the other two.

    The same axis is used whether the first mark is above (sternum) or below (sacrum) the pair.
    """
    origin, base = positions[0], (positions[1] + positions[2]) / 2
    axis = base - origin
    length = np.linalg.norm(axis, axis=1, keepdims=True)
    good = np.isfinite(length[:, 0]) & (length[:, 0] > 1)
    if not good.any():
        raise ValueError("Three distinct reference marks are needed")
    down = np.full_like(axis, np.nan)
    down[good] = axis[good] / length[good]
    if np.median(down[good, 1]) < 0:
        down = -down
    return origin, down


def run(project, frames=None, fps=None, compensate_camera=None, pose=None, tapir_checkpoint=None, times=None):
    """Track everything in a project. Returns plain arrays in image pixels.

    With a pose, each marker is tracked in the frame of the closest body segment,
    so that translation, lean and distance to the camera are removed beforehand.
    With a TAPIR checkpoint, points are tracked by BootsTAPIR instead of Lucas-Kanade.
    `compensate_camera` overrides the project's camera: True for "mobile", False for "fixe".
    `times` are the instants of the frames in the file: phones often film at an uneven rate.
    """
    if frames is None:
        frames, fps, times = load_video(project.video, with_times=True)
    even = True
    if times is not None and len(times) == len(frames) > 1 and (np.diff(times) > 0).all():
        real, even = cadence.regular(times)
        fps = fps if even else real
    else:
        times = np.arange(len(frames)) / fps
    fps = project.fps or fps
    references = [t.name for t in project.tracks if t.role == "reference"]
    if project.frame == "marques" and len(references) < 3:
        raise ValueError("The three-mark frame needs three reference points")
    names = [t.name for t in project.tracks]
    if len(set(names)) != len(names):
        raise ValueError("Track names must be unique")
    if pose is not None and len(pose["landmarks_px"]) != len(frames):
        raise ValueError("Pose and video have different lengths")
    result = dict(fps=fps, size=[frames[0].shape[1], frames[0].shape[0]], count=len(frames), tracks={},
                  file_times=np.asarray(times), repeated=cadence.repeated(frames))
    if not even:  # slowed-down files keep their shape in time, at the real rate
        result["times"] = (times - times[0]) * (len(times) - 1) / (times[-1] - times[0]) / fps
    if pose is not None:
        result["trunk_down"], result["perspective"] = body.trunk_axis(pose)
    cache = {}
    model = None
    if tapir_checkpoint:
        from . import tapir
        model = tapir.load(tapir_checkpoint)
    for track in project.tracks:
        if not track.seeds:
            raise ValueError(f"{track.name}: no point placed")
        images, seeds, matrices, segment = frames, track.seeds, None, None
        if pose is not None:
            first = min(track.seeds)
            anchor = np.asarray(track.seeds[first], dtype=np.float64).reshape(-1, 2).mean(axis=0)
            segment = body.nearest_segment(pose, int(first), anchor)
            if segment not in cache:
                matrices = body.transforms(pose, segment)
                cache[segment] = (matrices, stabilised(frames, matrices))
            matrices, images = cache[segment]
            seeds = {k: body.apply(matrices[int(k)], v).tolist() for k, v in track.seeds.items()}
        if track.role == "region":
            position, area = track_region(images, seeds)
            entry = dict(role=track.role, area_ratio=area)
        else:
            if model is None:
                position, error = track_point(images, seeds, track.snap_dark)
            else:
                position, error = tapir.track(model, images, {int(k): v for k, v in seeds.items()},
                                              crop=matrices is not None)
            entry = dict(role=track.role, error_px=error)
        entry["position"] = position if matrices is None else _back(matrices, position)
        if segment:
            entry["segment"] = segment
        result["tracks"][track.name] = entry
    if project.frame == "marques":
        result["origin"], result["marks_down"] = marks_frame(
            [result["tracks"][n]["position"] for n in references[:3]])
    mode = project.camera if compensate_camera is None else "mobile" if compensate_camera else "fixe"
    result["camera"] = np.repeat(np.eye(3)[None], len(frames), axis=0)
    if result["tracks"]:
        if pose is not None:
            found = body.landmarks(pose)
            boxes, last = [], (0, 0, 0, 0)
            for points in found:
                if np.isfinite(points).all():
                    low, high = points.min(axis=0), points.max(axis=0)
                    pad = .25 * (high[0] - low[0]) + 20
                    last = (low[0] - pad, 0, high[0] + pad, frames[0].shape[0])
                boxes.append(last)
        else:
            boxes = subject_boxes([t["position"] for t in result["tracks"].values()], frames[0].shape)
        check = camera_check(frames, boxes)
        result["camera_check"] = dict(check, choix=mode)
        # an unseen background proves nothing: "auto" then compensates as well as it can
        if mode == "mobile" or (mode == "auto" and not check["fixe"]):
            result["camera"], result["camera_lost"] = camera_motion(frames, boxes)
    return result
