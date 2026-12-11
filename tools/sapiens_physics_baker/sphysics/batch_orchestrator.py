from __future__ import annotations

import json
import sys
import time
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .cache import marker_valid, sha256_file
from .events import emit
from .job import Job
from .orchestrator import Baker, Task
from .process_runner import run_isolated


DENSE_TASKS = {
    "sapiens.segmentation": "segmentation",
    "sapiens.matting": "matting",
    "sapiens.pointmap": "pointmap",
    "sapiens.normal": "normal",
}


@dataclass
class PreparedItem:
    item_id: str
    source_kind: str
    job: Job
    baker: Baker
    tasks: list[Task]


@dataclass
class PreparedVideo:
    item_id: str
    input_path: Path
    output_dir: Path
    frame_manifest_path: Path
    frames: list[PreparedItem]
    source_manifest: dict[str, Any]


class BatchBaker:
    def __init__(self, batch_job, *, dry_run: bool = False) -> None:
        self.batch_job = batch_job
        self.dry_run = dry_run
        self.batch_root = batch_job.output_root / ".humanasset_batch"

        workers = Path(__file__).with_name("workers")
        self.sapiens_batch_worker = workers / "sapiens_dense_batch.py"
        self.depth_pro2_batch_worker = workers / "depth_pro2_batch.py"
        self.ml_sharp_batch_worker = workers / "ml_sharp_batch.py"
        self.marigold_batch_worker = workers / "marigold_v2_batch.py"
        self.video_extract_worker = workers / "video_extract.py"
        self.depth_pro2_video_worker = workers / "depth_pro2_video.py"

    def _prepare_images(self) -> list[PreparedItem]:
        prepared: list[PreparedItem] = []
        for item in self.batch_job.items:
            if item.source_kind != "image":
                continue

            job = Job(path=self.batch_job.path, raw=item.raw_job)
            baker = Baker(job, dry_run=self.dry_run)
            prepared.append(
                PreparedItem(
                    item_id=item.item_id,
                    source_kind="image",
                    job=job,
                    baker=baker,
                    tasks=baker.build_tasks(),
                )
            )
        return prepared

    @staticmethod
    def _task_group_key(task: Task) -> str:
        payload = {
            "name": task.name,
            "signature": task.signature,
            "cwd": task.cwd,
            "env": task.env,
            "python": task.argv[0] if task.argv else None,
        }
        return json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )

    @staticmethod
    def _arg_value(argv: list[str], flag: str) -> str | None:
        try:
            index = argv.index(flag)
        except ValueError:
            return None
        if index + 1 >= len(argv):
            return None
        return argv[index + 1]

    def _video_runtime(
        self,
        raw_job: dict[str, Any],
    ) -> tuple[str, str | None, dict[str, str]]:
        video_cfg = dict(raw_job.get("video") or {})
        runtime = dict(video_cfg.get("runtime") or {})
        if not runtime:
            runtime = dict(
                (raw_job.get("depth_pro2") or {}).get("runtime") or {}
            )
        python = str(runtime.get("python") or sys.executable)
        cwd = str(runtime.get("cwd")) if runtime.get("cwd") else None
        env = {
            str(k): str(v)
            for k, v in (runtime.get("env") or {}).items()
        }
        return python, cwd, env

    def _extract_video(self, item) -> tuple[Path, dict[str, Any]]:
        video_root = item.output_dir / ".video_source"
        manifest_path = video_root / "video_manifest.json"
        source_sha = sha256_file(item.input_path)

        if manifest_path.is_file():
            try:
                existing = json.loads(
                    manifest_path.read_text(encoding="utf-8")
                )
                frames = list(existing.get("frames") or [])
                if (
                    existing.get("source", {}).get("sha256") == source_sha
                    and frames
                    and all(Path(frame["path"]).is_file() for frame in frames)
                ):
                    emit(
                        "video_extract_cached",
                        item_id=item.item_id,
                        frames=len(frames),
                    )
                    return manifest_path, existing
            except Exception:
                pass

        python, cwd, env = self._video_runtime(item.raw_job)
        argv = [
            python,
            str(self.video_extract_worker),
            "--input",
            str(item.input_path),
            "--output-dir",
            str(video_root),
        ]

        if self.dry_run:
            emit(
                "video_extract_dry_run",
                item_id=item.item_id,
                argv=argv,
            )
            return manifest_path, {}

        emit(
            "video_extract_start",
            item_id=item.item_id,
            input=str(item.input_path),
        )
        result = run_isolated(
            task=f"video.extract.{item.item_id}",
            argv=argv,
            cwd=cwd,
            env=env,
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"Video extraction failed for {item.input_path} "
                f"with code {result.returncode}"
            )
        if not manifest_path.is_file():
            raise RuntimeError(
                f"Video extractor did not write {manifest_path}"
            )

        manifest = json.loads(
            manifest_path.read_text(encoding="utf-8")
        )
        return manifest_path, manifest

    def _prepare_videos(self) -> list[PreparedVideo]:
        prepared: list[PreparedVideo] = []

        for item in self.batch_job.items:
            if item.source_kind != "video":
                continue

            user_height = (
                (item.raw_job.get("scale") or {}).get("user_height_m")
            )
            if user_height is not None:
                raise ValueError(
                    "Known-height calibration is intentionally disabled for "
                    "video V1. Video has no Physics and body scale must be "
                    "solved once per clip, never independently per frame."
                )

            if self.dry_run:
                python, _, _ = self._video_runtime(item.raw_job)
                emit(
                    "video_plan",
                    item_id=item.item_id,
                    input=str(item.input_path),
                    extractor=[
                        python,
                        str(self.video_extract_worker),
                    ],
                    physics_enabled=False,
                )
                continue

            manifest_path, manifest = self._extract_video(item)
            frame_entries = list(manifest.get("frames") or [])
            if not frame_entries:
                raise RuntimeError(
                    f"Video extraction produced no frames for {item.input_path}"
                )

            frame_items: list[PreparedItem] = []
            for frame in frame_entries:
                raw = json.loads(json.dumps(item.raw_job))

                physics = dict(raw.get("physics") or {})
                physics["enabled"] = False
                raw["physics"] = physics

                structural = dict(raw.get("structural_body") or {})
                structural["enabled"] = False
                raw["structural_body"] = structural

                frame_index = int(frame["index"])
                raw["image"] = str(Path(frame["path"]).resolve())
                raw["output_dir"] = str(
                    item.output_dir
                    / "frames"
                    / f"{frame_index:06d}"
                )

                job = Job(path=self.batch_job.path, raw=raw)
                baker = Baker(job, dry_run=False)
                frame_items.append(
                    PreparedItem(
                        item_id=(
                            f"{item.item_id}-f{frame_index:06d}"
                        ),
                        source_kind="video_frame",
                        job=job,
                        baker=baker,
                        tasks=baker.build_tasks(),
                    )
                )

            prepared.append(
                PreparedVideo(
                    item_id=item.item_id,
                    input_path=item.input_path,
                    output_dir=item.output_dir,
                    frame_manifest_path=manifest_path,
                    frames=frame_items,
                    source_manifest=manifest,
                )
            )

        return prepared

    def _provider_groups(
        self,
        items: list[PreparedItem],
        task_name: str,
    ) -> list[list[tuple[PreparedItem, Task]]]:
        grouped: dict[
            str,
            list[tuple[PreparedItem, Task]],
        ] = defaultdict(list)

        for item in items:
            for task in item.tasks:
                if task.name == task_name:
                    grouped[self._task_group_key(task)].append(
                        (item, task)
                    )
        return list(grouped.values())

    def _pending_group(
        self,
        group: list[tuple[PreparedItem, Task]],
    ) -> list[tuple[PreparedItem, Task]]:
        pending: list[tuple[PreparedItem, Task]] = []
        for item, task in group:
            task_dir = item.baker._task_dir(task)
            marker = task_dir / "task_done.json"
            if marker_valid(marker, task.outputs):
                emit(
                    "batch_task_cached",
                    item_id=item.item_id,
                    task=task.name,
                )
            else:
                pending.append((item, task))
        return pending

    def _mark_prefilled(
        self,
        pairs: list[tuple[PreparedItem, Task]],
        duration: float,
        *,
        temporal_video: bool = False,
    ) -> None:
        for item, task in pairs:
            task_dir = item.baker._task_dir(task)
            missing = [
                rel
                for rel in task.outputs
                if not (task_dir / rel).is_file()
            ]
            if missing:
                raise RuntimeError(
                    f"Batch provider {task.name} did not create "
                    f"{missing} for {item.item_id}"
                )

            marker = {
                "status": "complete",
                "task": task.name,
                "cache_key": item.baker._task_key(task),
                "duration_s": duration,
                "signature": task.signature,
                "outputs": task.outputs,
                "batch_prefilled": True,
                "temporal_video": temporal_video,
            }
            (task_dir / "task_done.json").write_text(
                json.dumps(
                    marker,
                    indent=2,
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

    def _prefill_sapiens_dense(
        self,
        items: list[PreparedItem],
    ) -> None:
        grouped: dict[
            str,
            list[tuple[PreparedItem, Task]],
        ] = defaultdict(list)

        for item in items:
            for task in item.tasks:
                if task.name in DENSE_TASKS:
                    grouped[self._task_group_key(task)].append(
                        (item, task)
                    )

        self.batch_root.mkdir(parents=True, exist_ok=True)

        for group_index, group in enumerate(grouped.values()):
            pending = self._pending_group(group)
            if not pending:
                continue

            first_item, first_task = group[0]
            config = self._arg_value(first_task.argv, "--config")
            checkpoint = self._arg_value(
                first_task.argv,
                "--checkpoint",
            )
            device = (
                self._arg_value(first_task.argv, "--device")
                or first_item.job.device
            )
            repo = self._arg_value(
                first_task.argv,
                "--sapiens-repo",
            )
            python = first_task.argv[0]
            dense_task = DENSE_TASKS[first_task.name]

            if not config or not checkpoint:
                raise RuntimeError(
                    "Could not derive Sapiens batch arguments for "
                    f"{first_task.name}"
                )

            batch_json = (
                self.batch_root
                / f"dense_{group_index:03d}_{dense_task}.json"
            )
            batch_json.write_text(
                json.dumps(
                    {
                        "schema":
                            "humanasset.sapiens_dense_batch.v1",
                        "task": dense_task,
                        "items": [
                            {
                                "id": item.item_id,
                                "input":
                                    str(item.job.image.resolve()),
                                "output_dir":
                                    str(
                                        item.baker._task_dir(task)
                                    ),
                            }
                            for item, task in pending
                        ],
                    },
                    indent=2,
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            argv = [
                python,
                str(self.sapiens_batch_worker),
                "--task",
                dense_task,
                "--config",
                config,
                "--checkpoint",
                checkpoint,
                "--batch-json",
                str(batch_json),
                "--device",
                device,
            ]
            if repo:
                argv += ["--sapiens-repo", repo]

            emit(
                "batch_provider_start",
                task=first_task.name,
                items=len(pending),
                dry_run=self.dry_run,
            )

            if self.dry_run:
                emit(
                    "batch_provider_dry_run",
                    task=first_task.name,
                    argv=argv,
                )
                continue

            started = time.time()
            result = run_isolated(
                task=f"batch.{first_task.name}",
                argv=argv,
                cwd=first_task.cwd,
                env=first_task.env,
            )
            if result.returncode != 0:
                raise RuntimeError(
                    f"Batch provider {first_task.name} "
                    f"failed with code {result.returncode}"
                )

            duration = time.time() - started
            self._mark_prefilled(pending, duration)
            emit(
                "batch_provider_complete",
                task=first_task.name,
                items=len(pending),
                duration_s=duration,
            )

    def _prefill_ml_sharp(
        self,
        items: list[PreparedItem],
    ) -> None:
        self.batch_root.mkdir(parents=True, exist_ok=True)

        groups = self._provider_groups(
            items,
            "geometry.ml_sharp",
        )
        for group_index, group in enumerate(groups):
            pending = self._pending_group(group)
            if not pending:
                continue

            first_item, first_task = group[0]
            python = first_task.argv[0]
            device = (
                self._arg_value(first_task.argv, "--device")
                or first_item.job.device
            )
            checkpoint = self._arg_value(
                first_task.argv,
                "--checkpoint",
            )

            batch_json = (
                self.batch_root
                / f"ml_sharp_{group_index:03d}.json"
            )
            batch_json.write_text(
                json.dumps(
                    {
                        "schema":
                            "humanasset.ml_sharp_batch.v1",
                        "items": [
                            {
                                "id": item.item_id,
                                "input":
                                    str(item.job.image.resolve()),
                                "output_dir":
                                    str(
                                        item.baker._task_dir(task)
                                    ),
                            }
                            for item, task in pending
                        ],
                    },
                    indent=2,
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            argv = [
                python,
                str(self.ml_sharp_batch_worker),
                "--batch-json",
                str(batch_json),
                "--device",
                device,
            ]
            if checkpoint:
                argv += ["--checkpoint", checkpoint]

            emit(
                "batch_provider_start",
                task="geometry.ml_sharp",
                items=len(pending),
                dry_run=self.dry_run,
            )

            if self.dry_run:
                emit(
                    "batch_provider_dry_run",
                    task="geometry.ml_sharp",
                    argv=argv,
                )
                continue

            started = time.time()
            result = run_isolated(
                task="batch.geometry.ml_sharp",
                argv=argv,
                cwd=first_task.cwd,
                env=first_task.env,
            )
            if result.returncode != 0:
                raise RuntimeError(
                    "Batch provider geometry.ml_sharp failed "
                    f"with code {result.returncode}"
                )

            duration = time.time() - started
            self._mark_prefilled(pending, duration)
            emit(
                "batch_provider_complete",
                task="geometry.ml_sharp",
                items=len(pending),
                duration_s=duration,
            )

    def _prefill_depth_pro2_images(
        self,
        items: list[PreparedItem],
    ) -> None:
        self.batch_root.mkdir(parents=True, exist_ok=True)

        groups = self._provider_groups(
            items,
            "geometry.depth_pro2",
        )
        for group_index, group in enumerate(groups):
            pending = self._pending_group(group)
            if not pending:
                continue

            first_item, first_task = group[0]
            python = first_task.argv[0]
            model = (
                self._arg_value(first_task.argv, "--model")
                or "depthpro2-h"
            )
            device = (
                self._arg_value(first_task.argv, "--device")
                or first_item.job.device
            )
            precision = (
                self._arg_value(first_task.argv, "--precision")
                or "auto"
            )

            batch_json = (
                self.batch_root
                / f"depthpro2_{group_index:03d}.json"
            )
            batch_json.write_text(
                json.dumps(
                    {
                        "schema":
                            "humanasset.depth_pro2_batch.v1",
                        "items": [
                            {
                                "id": item.item_id,
                                "input":
                                    str(item.job.image.resolve()),
                                "output_dir":
                                    str(
                                        item.baker._task_dir(task)
                                    ),
                                "focal_length_px": (
                                    float(focal)
                                    if (
                                        focal := self._arg_value(
                                            task.argv,
                                            "--focal-length-px",
                                        )
                                    )
                                    is not None
                                    else None
                                ),
                            }
                            for item, task in pending
                        ],
                    },
                    indent=2,
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            argv = [
                python,
                str(self.depth_pro2_batch_worker),
                "--batch-json",
                str(batch_json),
                "--model",
                model,
                "--device",
                device,
                "--precision",
                precision,
            ]

            emit(
                "batch_provider_start",
                task="geometry.depth_pro2",
                items=len(pending),
                dry_run=self.dry_run,
            )

            if self.dry_run:
                emit(
                    "batch_provider_dry_run",
                    task="geometry.depth_pro2",
                    argv=argv,
                )
                continue

            started = time.time()
            result = run_isolated(
                task="batch.geometry.depth_pro2",
                argv=argv,
                cwd=first_task.cwd,
                env=first_task.env,
            )
            if result.returncode != 0:
                raise RuntimeError(
                    "Batch provider geometry.depth_pro2 "
                    f"failed with code {result.returncode}"
                )

            duration = time.time() - started
            self._mark_prefilled(pending, duration)
            emit(
                "batch_provider_complete",
                task="geometry.depth_pro2",
                items=len(pending),
                duration_s=duration,
            )

    def _prefill_marigold(
        self,
        items: list[PreparedItem],
    ) -> None:
        self.batch_root.mkdir(parents=True, exist_ok=True)

        for task_name in (
            "marigold.depth",
            "marigold.normal",
            "marigold.albedo",
        ):
            groups = self._provider_groups(items, task_name)
            for group_index, group in enumerate(groups):
                pending = self._pending_group(group)
                if not pending:
                    continue

                first_item, first_task = group[0]
                python = first_task.argv[0]
                repo = self._arg_value(first_task.argv, "--repo")
                modality = self._arg_value(first_task.argv, "--modality")
                max_side = self._arg_value(first_task.argv, "--max-side") or "1024"
                seed = self._arg_value(first_task.argv, "--seed") or "2025"
                checkpoint = self._arg_value(first_task.argv, "--checkpoint")

                if not repo or not modality:
                    raise RuntimeError(
                        f"Could not derive Marigold batch args for {task_name}"
                    )

                batch_json = (
                    self.batch_root
                    / f"marigold_{modality}_{group_index:03d}.json"
                )
                batch_json.write_text(
                    json.dumps(
                        {
                            "schema": "humanasset.marigold_batch.v1",
                            "items": [
                                {
                                    "id": item.item_id,
                                    "input": str(item.job.image.resolve()),
                                    "output_dir": str(item.baker._task_dir(task)),
                                }
                                for item, task in pending
                            ],
                        },
                        indent=2,
                        ensure_ascii=False,
                    ),
                    encoding="utf-8",
                )

                argv = [
                    python,
                    str(self.marigold_batch_worker),
                    "--repo",
                    repo,
                    "--modality",
                    modality,
                    "--batch-json",
                    str(batch_json),
                    "--max-side",
                    max_side,
                    "--seed",
                    seed,
                ]
                if checkpoint:
                    argv += ["--checkpoint", checkpoint]

                emit(
                    "batch_provider_start",
                    task=task_name,
                    items=len(pending),
                    dry_run=self.dry_run,
                )

                if self.dry_run:
                    emit(
                        "batch_provider_dry_run",
                        task=task_name,
                        argv=argv,
                    )
                    continue

                started = time.time()
                result = run_isolated(
                    task=f"batch.{task_name}",
                    argv=argv,
                    cwd=first_task.cwd,
                    env=first_task.env,
                )
                if result.returncode != 0:
                    raise RuntimeError(
                        f"Batch provider {task_name} failed with code "
                        f"{result.returncode}"
                    )

                duration = time.time() - started
                self._mark_prefilled(pending, duration)
                emit(
                    "batch_provider_complete",
                    task=task_name,
                    items=len(pending),
                    duration_s=duration,
                )

    def _prefill_depth_pro2_video(
        self,
        clip: PreparedVideo,
    ) -> None:
        pairs: list[tuple[PreparedItem, Task]] = []

        for frame in clip.frames:
            for task in frame.tasks:
                if task.name == "geometry.depth_pro2":
                    pairs.append((frame, task))
                    break

        if not pairs:
            return

        if not self._pending_group(pairs):
            emit(
                "video_depthpro2_cached",
                item_id=clip.item_id,
                frames=len(pairs),
            )
            return

        # A temporal clip is an atomic cache unit. If any frame is stale,
        # recompute the full clip so window/focal provenance is consistent.
        first_item, first_task = pairs[0]
        python = first_task.argv[0]
        model = (
            self._arg_value(first_task.argv, "--model")
            or "depthpro2-h"
        )
        device = (
            self._arg_value(first_task.argv, "--device")
            or first_item.job.device
        )
        precision = (
            self._arg_value(first_task.argv, "--precision")
            or "auto"
        )
        focal = self._arg_value(
            first_task.argv,
            "--focal-length-px",
        )

        video_cfg = dict(first_item.job.raw.get("video") or {})
        dp_cfg = dict(first_item.job.depth_pro2)

        mode = str(
            video_cfg.get(
                "depth_mode",
                dp_cfg.get("video_mode", "buffered"),
            )
        )
        window = int(
            video_cfg.get(
                "depth_window",
                dp_cfg.get("video_window", 16),
            )
        )
        overlap = int(
            video_cfg.get(
                "depth_overlap",
                dp_cfg.get("video_overlap", 4),
            )
        )

        output_map = (
            clip.output_dir
            / ".video_source"
            / "depth_pro2_output_map.json"
        )
        output_map.write_text(
            json.dumps(
                {
                    "schema":
                        "humanasset.depth_pro2_video_output_map.v1",
                    "items": [
                        {
                            "id": frame.item_id,
                            "output_dir":
                                str(
                                    frame.baker._task_dir(task)
                                ),
                        }
                        for frame, task in pairs
                    ],
                },
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

        argv = [
            python,
            str(self.depth_pro2_video_worker),
            "--frame-manifest",
            str(clip.frame_manifest_path),
            "--output-map",
            str(output_map),
            "--model",
            model,
            "--device",
            device,
            "--precision",
            precision,
            "--mode",
            mode,
            "--window",
            str(window),
            "--overlap",
            str(overlap),
        ]
        if focal is not None:
            argv += ["--focal-length-px", focal]

        emit(
            "batch_provider_start",
            task="geometry.depth_pro2.video",
            item_id=clip.item_id,
            items=len(pairs),
            mode=mode,
            window=window,
            overlap=overlap,
            dry_run=self.dry_run,
        )

        if self.dry_run:
            emit(
                "batch_provider_dry_run",
                task="geometry.depth_pro2.video",
                argv=argv,
            )
            return

        started = time.time()
        result = run_isolated(
            task=f"video.geometry.depth_pro2.{clip.item_id}",
            argv=argv,
            cwd=first_task.cwd,
            env=first_task.env,
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"Depth Pro 2 video failed for {clip.input_path} "
                f"with code {result.returncode}"
            )

        duration = time.time() - started
        self._mark_prefilled(
            pairs,
            duration,
            temporal_video=True,
        )
        emit(
            "batch_provider_complete",
            task="geometry.depth_pro2.video",
            item_id=clip.item_id,
            items=len(pairs),
            duration_s=duration,
        )

    def _write_video_result(
        self,
        clip: PreparedVideo,
        frame_results: list[dict[str, Any]],
    ) -> dict[str, Any]:
        clip.output_dir.mkdir(parents=True, exist_ok=True)

        depth_temporal = any(
            task.name == "geometry.depth_pro2"
            for frame in clip.frames
            for task in frame.tasks
        )

        manifest = {
            "schema": "humanasset.video_appearance.v1",
            "source": clip.source_manifest.get("source"),
            "frame_count": len(frame_results),
            "fps": clip.source_manifest.get("fps"),
            "average_rate":
                clip.source_manifest.get("average_rate"),
            "time_base": clip.source_manifest.get("time_base"),
            "frame_size_hw":
                clip.source_manifest.get("frame_size_hw"),
            "application_crop": False,
            "physics_enabled": False,
            "known_height_calibration": False,
            "depth_pro2_temporal": depth_temporal,
            "frames": frame_results,
            "created_unix": time.time(),
        }

        path = clip.output_dir / "video_appearance_manifest.json"
        path.write_text(
            json.dumps(
                manifest,
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

        return {
            "item_id": clip.item_id,
            "input": str(clip.input_path),
            "output_dir": str(clip.output_dir),
            "video_manifest": str(path),
            "frame_count": len(frame_results),
            "status": "complete",
        }

    def run(self) -> dict[str, Any]:
        image_items = self._prepare_images()
        video_clips = self._prepare_videos()

        video_frames = [
            frame
            for clip in video_clips
            for frame in clip.frames
        ]
        all_items = image_items + video_frames

        emit(
            "batch_start",
            total_sources=len(self.batch_job.items),
            image_items=len(image_items),
            video_items=len(video_clips),
            video_frames=len(video_frames),
            dry_run=self.dry_run,
        )

        for clip in video_clips:
            self._prefill_depth_pro2_video(clip)

        self._prefill_sapiens_dense(all_items)
        self._prefill_ml_sharp(all_items)
        self._prefill_depth_pro2_images(all_items)
        self._prefill_marigold(all_items)

        results: list[dict[str, Any]] = []
        failures: list[dict[str, Any]] = []

        for index, item in enumerate(image_items):
            emit(
                "batch_item_pipeline_start",
                item_id=item.item_id,
                index=index,
                total=len(image_items),
                input=str(item.job.image),
            )
            try:
                manifest = item.baker.run()
                results.append(
                    {
                        "item_id": item.item_id,
                        "input": str(item.job.image),
                        "output_dir": str(item.job.output_dir),
                        "appearance_asset":
                            manifest.get("appearance_asset"),
                        "physics_asset":
                            manifest.get("physics_asset"),
                        "status": "complete",
                    }
                )
                emit(
                    "batch_item_result",
                    item_id=item.item_id,
                    status="complete",
                    output_dir=str(item.job.output_dir),
                    appearance_asset=manifest.get("appearance_asset"),
                    physics_asset=manifest.get("physics_asset"),
                )
            except Exception as exc:
                failures.append(
                    {
                        "item_id": item.item_id,
                        "input": str(item.job.image),
                        "error": str(exc),
                    }
                )
                emit(
                    "batch_item_failed",
                    item_id=item.item_id,
                    error=str(exc),
                )

        for clip in video_clips:
            frame_results: list[dict[str, Any]] = []
            clip_failed = False

            for frame in clip.frames:
                try:
                    manifest = frame.baker.run()
                    frame_index = int(
                        frame.item_id.rsplit("-f", 1)[-1]
                    )
                    source_frame = (
                        clip.source_manifest["frames"][
                            frame_index
                        ]
                    )
                    frame_results.append(
                        {
                            "index": frame_index,
                            "time_seconds":
                                source_frame.get(
                                    "source_time_seconds"
                                ),
                            "source_frame":
                                source_frame.get("path"),
                            "appearance_asset":
                                manifest.get(
                                    "appearance_asset"
                                ),
                            "manifest":
                                str(
                                    frame.job.output_dir
                                    / "manifest.json"
                                ),
                        }
                    )
                except Exception as exc:
                    clip_failed = True
                    failures.append(
                        {
                            "item_id": frame.item_id,
                            "input": str(frame.job.image),
                            "clip": clip.item_id,
                            "error": str(exc),
                        }
                    )
                    emit(
                        "batch_item_failed",
                        item_id=frame.item_id,
                        error=str(exc),
                    )

            if clip_failed:
                results.append(
                    {
                        "item_id": clip.item_id,
                        "input": str(clip.input_path),
                        "output_dir":
                            str(clip.output_dir),
                        "status": "partial",
                        "completed_frames":
                            len(frame_results),
                        "total_frames":
                            len(clip.frames),
                    }
                )
            else:
                video_result = self._write_video_result(
                    clip,
                    frame_results,
                )
                results.append(video_result)
                emit(
                    "batch_item_result",
                    item_id=clip.item_id,
                    status="complete",
                    output_dir=str(clip.output_dir),
                    video_manifest=video_result.get("video_manifest"),
                )

        summary = {
            "schema": "humanasset.batch_result.v1",
            "created_unix": time.time(),
            "items": results,
            "failures": failures,
            "total_sources": len(self.batch_job.items),
            "completed": sum(
                1
                for item in results
                if item.get("status") == "complete"
            ),
            "failed": len(failures),
        }

        self.batch_job.output_root.mkdir(
            parents=True,
            exist_ok=True,
        )
        summary_path = (
            self.batch_job.output_root
            / "batch_manifest.json"
        )
        summary_path.write_text(
            json.dumps(
                summary,
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        emit(
            "batch_complete",
            manifest=str(summary_path),
            completed=summary["completed"],
            failed=len(failures),
        )
        return summary
