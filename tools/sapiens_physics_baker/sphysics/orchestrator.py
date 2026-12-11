from __future__ import annotations

import json
import os
import shlex
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import ASSET_SCHEMA, __version__
from .cache import cache_key, lightweight_path_fingerprint, marker_valid, sha256_file
from .events import emit
from .job import Job
from .process_runner import run_isolated


@dataclass
class Task:
    name: str
    argv: list[str]
    cwd: str | None
    env: dict[str, str]
    outputs: list[str]
    signature: dict[str, Any]


_DENSE_OUTPUTS: dict[str, list[str]] = {
    "segmentation": ["segmentation.npz", "segmentation_labels.npy", "segmentation_meta.json"],
    "matting": ["matting.npz", "matting_meta.json"],
    "pointmap": ["pointmap.npz", "pointmap_meta.json"],
    "normal": ["normal.npz", "normal_meta.json"],
}


class Baker:
    def __init__(self, job: Job, *, dry_run: bool = False) -> None:
        self.job = job
        self.dry_run = dry_run
        self.source_sha = sha256_file(job.image.resolve())
        self.root = job.output_dir.resolve()
        self.cache_root = self.root / "cache"

        workers = Path(__file__).with_name("workers")
        self.dense_worker_script = workers / "sapiens_dense.py"
        self.pose_worker_script = workers / "sapiens_pose.py"
        self.sam3d_worker_script = workers / "sam3d_body.py"
        self.mhr_refine_worker_script = workers / "mhr_refine.py"
        self.surface_fusion_worker_script = workers / "surface_fusion.py"
        self.geometry_alignment_worker_script = workers / "geometry_alignment.py"
        self.physics_proxy_worker_script = workers / "physics_proxy.py"
        self.marigold_worker_script = workers / "marigold_v2.py"
        self.depth_pro2_worker_script = workers / "depth_pro2.py"
        self.ml_sharp_worker_script = workers / "ml_sharp.py"
        self.observed_geometry_worker_script = workers / "observed_geometry.py"
        self.scale_lock_worker_script = workers / "scale_lock.py"
        self.render_priors_worker_script = workers / "render_priors.py"
        self.appearance_pack_worker_script = workers / "appearance_pack.py"
        self.runtime_pack_worker_script = workers / "runtime_pack.py"

        self.manifest: dict[str, Any] = {
            "schema": ASSET_SCHEMA,
            "baker_version": __version__,
            "created_unix": time.time(),
            "source": {
                "path": str(job.image.resolve()),
                "sha256": self.source_sha,
            },
            "analysis_space": {
                "convention": (
                    "Provider outputs retain native/source mappings. Derived observed surfaces are "
                    "fused in source-normalized coordinates; raw tensor indices are never assumed aligned."
                ),
            },
            "tasks": {},
        }

    def build_tasks(self) -> list[Task]:
        dense = self._build_sapiens_dense_tasks()
        by_name = {task.name: task for task in dense}
        seg = by_name.get("sapiens.segmentation")
        matting = by_name.get("sapiens.matting")
        pointmap = by_name.get("sapiens.pointmap")
        normal = by_name.get("sapiens.normal")

        sharp_tasks = self._build_ml_sharp_task()
        sharp = sharp_tasks[0] if sharp_tasks else None

        depth_pro2_tasks = self._build_depth_pro2_task()
        depth_pro2 = depth_pro2_tasks[0] if depth_pro2_tasks else None

        observed_tasks = self._build_observed_geometry_task(pointmap, depth_pro2, seg)
        observed = observed_tasks[0] if observed_tasks else None

        fusion_tasks = self._build_surface_fusion_task(seg, matting, observed, normal)
        fusion = fusion_tasks[0] if fusion_tasks else None

        render_prior_tasks = self._build_render_priors_task(seg)
        render_priors = render_prior_tasks[0] if render_prior_tasks else None

        if self.job.physics_enabled and fusion is None:
            raise ValueError(
                "Physics requires an observed XYZ surface. With ml-sharp, enable Depth Pro 2 "
                "or geometry.sapiens_pointmap_auxiliary."
            )

        pose_tasks = self._build_sapiens_pose_task(seg) if self.job.pose_needed else []
        pose = pose_tasks[0] if pose_tasks else None

        structural_tasks: list[Task] = []
        sam = None
        refine = None
        alignment = None
        if self.job.structural_enabled:
            sam_tasks = self._build_sam3d_task(seg)
            sam = sam_tasks[0] if sam_tasks else None
            refine_tasks = self._build_mhr_refine_task(pose, sam)
            refine = refine_tasks[0] if refine_tasks else None
            alignment_tasks = self._build_geometry_alignment_task(pose, fusion, refine)
            alignment = alignment_tasks[0] if alignment_tasks else None
            structural_tasks.extend(sam_tasks)
            structural_tasks.extend(refine_tasks)
            structural_tasks.extend(alignment_tasks)

        scale_tasks = self._build_scale_lock_task(
            fusion=fusion,
            pose=pose,
            refine=refine,
            alignment=alignment,
            sharp=sharp,
            depth_pro2=depth_pro2,
            observed=observed,
        )
        scale_lock = scale_tasks[0] if scale_tasks else None

        sapiens_albedo_tasks = self._build_sapiens_albedo_task()
        sapiens_albedo = sapiens_albedo_tasks[0] if sapiens_albedo_tasks else None
        albedo_provider = self._resolve_albedo_provider(sapiens_albedo)

        genesis9_roughness_tasks = self._build_genesis9_roughness_task()
        genesis9_roughness = (
            genesis9_roughness_tasks[0] if genesis9_roughness_tasks else None
        )
        roughness_provider = self._resolve_roughness_provider(
            genesis9_roughness
        )

        marigold_tasks: list[Task] = []
        marigold_by_name: dict[str, Task] = {}
        for modality in ("depth", "normal", "albedo"):
            if modality == "albedo" and albedo_provider != "marigold":
                continue
            built = self._build_marigold_task(
                modality,
                force_enabled=(modality == "albedo" and albedo_provider == "marigold"),
            )
            marigold_tasks.extend(built)
            for task in built:
                marigold_by_name[task.name] = task

        appearance_tasks = self._build_appearance_pack_task(
            fusion,
            sharp,
            observed,
            depth_pro2,
            scale_lock,
            render_priors,
            sapiens_albedo,
            albedo_provider,
            genesis9_roughness,
            roughness_provider,
            marigold_by_name.get("marigold.depth"),
            marigold_by_name.get("marigold.normal"),
            marigold_by_name.get("marigold.albedo"),
        )
        appearance = appearance_tasks[0] if appearance_tasks else None

        tasks: list[Task] = []
        tasks.extend(dense)
        tasks.extend(sharp_tasks)
        tasks.extend(depth_pro2_tasks)
        tasks.extend(observed_tasks)
        tasks.extend(fusion_tasks)
        tasks.extend(render_prior_tasks)
        tasks.extend(pose_tasks)
        tasks.extend(structural_tasks)
        tasks.extend(scale_tasks)
        tasks.extend(sapiens_albedo_tasks)
        tasks.extend(genesis9_roughness_tasks)
        tasks.extend(marigold_tasks)
        tasks.extend(appearance_tasks)

        if not self.job.physics_enabled:
            return tasks

        physics_tasks = self._build_physics_proxy_task(
            fusion,
            refine,
            alignment,
            scale_lock,
        )
        physics = physics_tasks[0] if physics_tasks else None

        runtime_tasks = self._build_runtime_pack_task(
            fusion,
            alignment,
            physics,
            appearance,
            scale_lock,
        )

        tasks.extend(physics_tasks)
        tasks.extend(runtime_tasks)
        return tasks

    def _build_sapiens_dense_tasks(self) -> list[Task]:
        cfg = self.job.sapiens
        if not cfg or cfg.get("enabled", True) is False:
            return []

        runtime = cfg.get("runtime") or {}
        python = str(runtime.get("python") or sys.executable)
        cwd = runtime.get("cwd")
        repo = cfg.get("repo")
        tasks_cfg = cfg.get("tasks") or {}

        result: list[Task] = []
        geometry_engine = self.job.geometry_engine
        pointmap_auxiliary = bool(self.job.geometry.get("sapiens_pointmap_auxiliary", False))
        for name in ("segmentation", "matting", "pointmap", "normal"):
            if name == "pointmap" and geometry_engine != "sapiens" and not pointmap_auxiliary:
                continue
            spec = tasks_cfg.get(name) or {}
            if not spec or spec.get("enabled", True) is False:
                continue

            config = spec.get("config")
            checkpoint = spec.get("checkpoint")
            if not config or not checkpoint:
                raise ValueError(f"sapiens.tasks.{name} requires config and checkpoint")

            argv = [
                python,
                str(self.dense_worker_script),
                "--task", name,
                "--config", str(config),
                "--checkpoint", str(checkpoint),
                "--input", str(self.job.image.resolve()),
                "--output-dir", "__TASK_OUTPUT__",
                "--device", self.job.device,
            ]
            if repo:
                argv += ["--sapiens-repo", str(repo)]

            result.append(Task(
                name=f"sapiens.{name}",
                argv=argv,
                cwd=str(cwd) if cwd else None,
                env={str(k): str(v) for k, v in (runtime.get("env") or {}).items()},
                outputs=_DENSE_OUTPUTS[name],
                signature={
                    "provider": "sapiens2",
                    "worker": "sapiens_dense.v1",
                    "task": name,
                    "config": lightweight_path_fingerprint(config),
                    "checkpoint": lightweight_path_fingerprint(checkpoint),
                    "device": self.job.device,
                    "storage": "native_unpadded",
                },
            ))
        return result

    def _build_sapiens_albedo_task(self) -> list[Task]:
        """
        Sapiens2 paper documents albedo estimation, but the public Model Zoo
        currently exposes no albedo checkpoint/head. Until Meta publishes the
        official inference contract, only an explicitly configured external
        provider is accepted here. We intentionally do not guess the head API.
        """
        appearance = self.job.appearance
        albedo_cfg = dict(appearance.get("albedo") or {})
        provider = str(albedo_cfg.get("provider", "auto")).strip().lower()
        if provider not in {"auto", "sapiens", "marigold", "none"}:
            raise ValueError(f"Unsupported appearance.albedo.provider: {provider!r}")
        if provider in {"marigold", "none"}:
            return []

        sapiens_cfg = self.job.sapiens
        spec = dict((sapiens_cfg.get("tasks") or {}).get("albedo") or {})
        if not spec:
            if provider == "sapiens":
                raise ValueError(
                    "appearance.albedo.provider='sapiens' requires an explicit "
                    "sapiens.tasks.albedo provider. No public Sapiens2 albedo "
                    "checkpoint/head is currently in the official Model Zoo."
                )
            return []

        command = spec.get("command")
        if not command:
            if provider == "sapiens":
                raise ValueError(
                    "Sapiens2 Albedo is paper-documented but not yet released "
                    "in the public Model Zoo. Configure sapiens.tasks.albedo.command "
                    "only when an official/verified provider is available."
                )
            return []

        task = self._build_external_task("sapiens.albedo", spec)
        if task:
            # Standardize the contract expected by Appearance packing.
            task[0].outputs = ["albedo.npy", "albedo_meta.json"]
            task[0].signature["task"] = "albedo"
            task[0].signature["provider"] = "sapiens2"
            task[0].signature["contract"] = "diffuse_rgb_0_1"
        return task

    def _resolve_albedo_provider(self, sapiens_albedo: Task | None) -> str:
        appearance = self.job.appearance
        albedo_cfg = dict(appearance.get("albedo") or {})
        requested = str(albedo_cfg.get("provider", "auto")).strip().lower()

        if requested == "none":
            return "none"
        if requested == "sapiens":
            if sapiens_albedo is None:
                raise ValueError(
                    "Sapiens2 Albedo was explicitly requested but no verified "
                    "Sapiens2 albedo task is configured."
                )
            return "sapiens"
        if requested == "marigold":
            return "marigold"

        # Auto: prefer a verified Sapiens2 provider, otherwise Marigold.
        return "sapiens" if sapiens_albedo is not None else "marigold"

    def _build_genesis9_roughness_task(self) -> list[Task]:
        """
        Optional verified Genesis 9 roughness-transfer provider.

        The provider contract is intentionally external until the canonical
        Genesis9->MHR bridge is implemented in-tree. It must output a linear
        roughness raster in [0,1] aligned through source-normalized UV, plus
        provenance metadata. Auto mode falls back to the Sapiens semantic prior.
        """
        appearance = self.job.appearance
        roughness_cfg = dict(appearance.get("roughness") or {})
        provider = str(roughness_cfg.get("provider", "auto")).strip().lower()
        if provider not in {"auto", "genesis9", "semantic", "none"}:
            raise ValueError(
                f"Unsupported appearance.roughness.provider: {provider!r}"
            )
        if provider in {"semantic", "none"}:
            return []

        spec = dict(roughness_cfg.get("genesis9") or {})
        command = spec.get("command")
        if not command:
            if provider == "genesis9":
                raise ValueError(
                    "appearance.roughness.provider='genesis9' requires a "
                    "verified Genesis 9 roughness-transfer command. Auto mode "
                    "uses the Sapiens semantic fallback when none is configured."
                )
            return []

        task = self._build_external_task("genesis9.roughness", spec)
        if task:
            task[0].outputs = ["roughness.npy", "roughness_meta.json"]
            task[0].signature["provider"] = "genesis9"
            task[0].signature["contract"] = (
                "linear_roughness_0_1_source_uv_after_genesis9_to_mhr_transfer"
            )
        return task

    def _resolve_roughness_provider(
        self,
        genesis9_roughness: Task | None,
    ) -> str:
        appearance = self.job.appearance
        roughness_cfg = dict(appearance.get("roughness") or {})
        requested = str(
            roughness_cfg.get("provider", "auto")
        ).strip().lower()

        if requested == "none":
            return "none"
        if requested == "semantic":
            return "semantic"
        if requested == "genesis9":
            if genesis9_roughness is None:
                raise ValueError(
                    "Genesis 9 Roughness was explicitly requested but no "
                    "verified transfer provider is configured."
                )
            return "genesis9"

        return "genesis9" if genesis9_roughness is not None else "semantic"

    def _build_ml_sharp_task(self) -> list[Task]:
        if self.job.geometry_engine != "ml_sharp":
            return []
        spec = self.job.ml_sharp
        if spec.get("enabled", True) is False:
            return []

        runtime = spec.get("runtime") or {}
        python = str(runtime.get("python") or sys.executable)
        checkpoint = spec.get("checkpoint")
        argv = [
            python,
            str(self.ml_sharp_worker_script),
            "--input", str(self.job.image.resolve()),
            "--output-dir", "__TASK_OUTPUT__",
            "--device", str(spec.get("device") or self.job.device),
        ]
        if checkpoint:
            argv += ["--checkpoint", str(checkpoint)]

        return [Task(
            name="geometry.ml_sharp",
            argv=argv,
            cwd=str(runtime.get("cwd")) if runtime.get("cwd") else None,
            env={str(k): str(v) for k, v in (runtime.get("env") or {}).items()},
            outputs=["gaussians.ply", "geometry_meta.json"],
            signature={
                "provider": "apple-aiml-research/ml-sharp",
                "worker": "ml_sharp.v1",
                "checkpoint": (
                    lightweight_path_fingerprint(checkpoint)
                    if checkpoint
                    else "official_default"
                ),
                "device": str(spec.get("device") or self.job.device),
                "native_representation": "3d_gaussian_splats",
            },
        )]

    def _build_depth_pro2_task(self) -> list[Task]:
        spec = self.job.depth_pro2
        if not spec or spec.get("enabled", False) is False:
            return []

        runtime = spec.get("runtime") or {}
        python = str(runtime.get("python") or sys.executable)
        model = str(spec.get("model", "depthpro2-h"))
        precision = str(spec.get("precision", "auto"))
        argv = [
            python,
            str(self.depth_pro2_worker_script),
            "--input", str(self.job.image.resolve()),
            "--output-dir", "__TASK_OUTPUT__",
            "--model", model,
            "--device", str(spec.get("device") or self.job.device),
            "--precision", precision,
        ]
        if spec.get("focal_length_px") is not None:
            argv += ["--focal-length-px", str(float(spec["focal_length_px"]))]

        return [Task(
            name="geometry.depth_pro2",
            argv=argv,
            cwd=str(runtime.get("cwd")) if runtime.get("cwd") else None,
            env={str(k): str(v) for k, v in (runtime.get("env") or {}).items()},
            outputs=["depth_pro2.npz", "depth_pro2_meta.json"],
            signature={
                "provider": "apple-aiml-research/ml-depth-pro-2",
                "worker": "depth_pro2.v1",
                "model": model,
                "precision": precision,
                "device": str(spec.get("device") or self.job.device),
                "focal_length_px": spec.get("focal_length_px"),
                "native_resolution": True,
            },
        )]

    def _build_observed_geometry_task(
        self,
        pointmap: Task | None,
        depth_pro2: Task | None,
        seg: Task | None,
    ) -> list[Task]:
        engine = self.job.geometry_engine
        if pointmap is None and depth_pro2 is None:
            if engine == "ml_sharp":
                emit(
                    "task_unavailable",
                    task="geometry.observed",
                    reason=(
                        "ml-sharp keeps native GS for rendering; an XYZ structural surface "
                        "requires Depth Pro 2 or sapiens_pointmap_auxiliary"
                    ),
                )
                return []
            emit(
                "task_unavailable",
                task="geometry.observed",
                reason="requires Sapiens Pointmap and/or Depth Pro 2",
            )
            return []

        spec = self.job.geometry
        runtime = spec.get("runtime") or self.job.sapiens.get("runtime") or {}
        python = str(runtime.get("python") or sys.executable)
        argv = [
            python,
            str(self.observed_geometry_worker_script),
            "--engine", engine,
            "--source-image", str(self.job.image.resolve()),
            "--output-dir", "__TASK_OUTPUT__",
            "--dp2-macro-weight", str(float(spec.get("dp2_macro_weight", 0.65))),
            "--sapiens-detail-strength", str(float(spec.get("sapiens_detail_strength", 0.35))),
            "--detail-sigma-px", str(float(spec.get("detail_sigma_px", 3.0))),
        ]
        dependencies: dict[str, str] = {}

        if pointmap is not None:
            argv += [
                "--sapiens-pointmap", str(self._task_dir(pointmap) / "pointmap.npz"),
                "--sapiens-pointmap-meta", str(self._task_dir(pointmap) / "pointmap_meta.json"),
            ]
            dependencies["sapiens_pointmap"] = self._task_key(pointmap)
        if depth_pro2 is not None:
            argv += [
                "--depth-pro2", str(self._task_dir(depth_pro2) / "depth_pro2.npz"),
                "--depth-pro2-meta", str(self._task_dir(depth_pro2) / "depth_pro2_meta.json"),
            ]
            dependencies["depth_pro2"] = self._task_key(depth_pro2)
        if seg is not None:
            argv += ["--labels", str(self._task_dir(seg) / "segmentation_labels.npy")]
            dependencies["segmentation"] = self._task_key(seg)

        return [Task(
            name="geometry.observed",
            argv=argv,
            cwd=str(runtime.get("cwd")) if runtime.get("cwd") else None,
            env={str(k): str(v) for k, v in (runtime.get("env") or {}).items()},
            outputs=["observed_geometry.npz", "observed_geometry_meta.json"],
            signature={
                "provider": "human_asset_baker",
                "worker": "observed_geometry.v1",
                "engine": engine,
                "dependencies": dependencies,
                "settings": {
                    "dp2_macro_weight": float(spec.get("dp2_macro_weight", 0.65)),
                    "sapiens_detail_strength": float(spec.get("sapiens_detail_strength", 0.35)),
                    "detail_sigma_px": float(spec.get("detail_sigma_px", 3.0)),
                },
            },
        )]

    def _build_sapiens_pose_task(self, seg: Task | None) -> list[Task]:
        cfg = self.job.sapiens
        spec = cfg.get("pose") or {}
        if not spec or spec.get("enabled", False) is False:
            return []
        if spec.get("command"):
            return self._build_external_task("sapiens.pose", spec)

        config = spec.get("config")
        checkpoint = spec.get("checkpoint")
        if not config or not checkpoint:
            raise ValueError("sapiens.pose requires config and checkpoint")

        runtime = spec.get("runtime") or cfg.get("runtime") or {}
        python = str(runtime.get("python") or sys.executable)
        repo = cfg.get("repo")

        argv = [
            python,
            str(self.pose_worker_script),
            "--config", str(config),
            "--checkpoint", str(checkpoint),
            "--input", str(self.job.image.resolve()),
            "--output-dir", "__TASK_OUTPUT__",
            "--device", self.job.device,
        ]

        seg_key = None
        if seg is not None:
            argv += ["--mask-labels", str(self._task_dir(seg) / "segmentation_labels.npy")]
            seg_key = self._task_key(seg)
        if repo:
            argv += ["--sapiens-repo", str(repo)]

        return [Task(
            name="sapiens.pose",
            argv=argv,
            cwd=str(runtime.get("cwd")) if runtime.get("cwd") else None,
            env={str(k): str(v) for k, v in (runtime.get("env") or {}).items()},
            outputs=["pose308.json", "pose_mhr70.json"],
            signature={
                "provider": "sapiens2",
                "worker": "sapiens_pose.v1",
                "config": lightweight_path_fingerprint(config),
                "checkpoint": lightweight_path_fingerprint(checkpoint),
                "segmentation_cache_key": seg_key,
                "mhr70_rule": "goliath308[:70]",
            },
        )]

    def _build_surface_fusion_task(
        self,
        seg: Task | None,
        matting: Task | None,
        observed: Task | None,
        normal: Task | None,
    ) -> list[Task]:
        spec = self.job.raw.get("surface_fusion") or {}
        if spec.get("enabled", True) is False:
            return []
        if observed is None or seg is None:
            emit(
                "task_unavailable",
                task="fusion.surface",
                reason="requires geometry.observed and sapiens.segmentation",
            )
            return []

        runtime = spec.get("runtime") or self.job.sapiens.get("runtime") or {}
        python = str(runtime.get("python") or sys.executable)

        argv = [
            python,
            str(self.surface_fusion_worker_script),
            "--pointmap", str(self._task_dir(observed) / "observed_geometry.npz"),
            "--pointmap-meta", str(self._task_dir(observed) / "observed_geometry_meta.json"),
            "--segmentation", str(self._task_dir(seg) / "segmentation.npz"),
            "--labels", str(self._task_dir(seg) / "segmentation_labels.npy"),
            "--output-dir", "__TASK_OUTPUT__",
            "--foreground-prob-threshold", str(float(spec.get("foreground_prob_threshold", 0.20))),
            "--alpha-threshold", str(float(spec.get("alpha_threshold", 0.05))),
            "--semantic-cut-confidence", str(float(spec.get("semantic_cut_confidence", 0.70))),
            "--edge-multiplier", str(float(spec.get("edge_multiplier", 8.0))),
            "--normal-cut-degrees", str(float(spec.get("normal_cut_degrees", 80.0))),
        ]

        dependencies: dict[str, str] = {
            "observed_geometry": self._task_key(observed),
            "segmentation": self._task_key(seg),
        }
        if normal is not None:
            argv += ["--normal", str(self._task_dir(normal) / "normal.npz")]
            dependencies["normal"] = self._task_key(normal)
        if matting is not None:
            argv += ["--matting", str(self._task_dir(matting) / "matting.npz")]
            dependencies["matting"] = self._task_key(matting)

        return [Task(
            name="fusion.surface",
            argv=argv,
            cwd=str(runtime.get("cwd")) if runtime.get("cwd") else None,
            env={str(k): str(v) for k, v in (runtime.get("env") or {}).items()},
            outputs=["surface_mesh.npz", "surface_mesh_meta.json"],
            signature={
                "provider": "sphysics",
                "worker": "surface_fusion.v1",
                "dependencies": dependencies,
                "settings": {
                    "foreground_prob_threshold": float(spec.get("foreground_prob_threshold", 0.20)),
                    "alpha_threshold": float(spec.get("alpha_threshold", 0.05)),
                    "semantic_cut_confidence": float(spec.get("semantic_cut_confidence", 0.70)),
                    "edge_multiplier": float(spec.get("edge_multiplier", 8.0)),
                    "normal_cut_degrees": float(spec.get("normal_cut_degrees", 80.0)),
                },
            },
        )]

    def _build_sam3d_task(self, seg: Task | None) -> list[Task]:
        spec = self.job.sam3d_body
        if not spec or spec.get("enabled", False) is False:
            return []
        if spec.get("command"):
            return self._build_external_task("sam3d_body.initial_mhr", spec)

        repo = spec.get("repo")
        checkpoint = spec.get("checkpoint")
        mhr_path = spec.get("mhr_path")
        runtime = spec.get("runtime") or {}
        python = runtime.get("python")
        if not all([repo, checkpoint, mhr_path, python]):
            raise ValueError(
                "sam3d_body requires repo, checkpoint, mhr_path and runtime.python"
            )

        argv = [
            str(python),
            str(self.sam3d_worker_script),
            "--repo", str(repo),
            "--checkpoint", str(checkpoint),
            "--mhr-path", str(mhr_path),
            "--input", str(self.job.image.resolve()),
            "--output-dir", "__TASK_OUTPUT__",
            "--device", self.job.device,
            "--inference-type", str(spec.get("inference_type", "full")),
        ]

        seg_key = None
        if seg is not None:
            argv += ["--mask-labels", str(self._task_dir(seg) / "segmentation_labels.npy")]
            seg_key = self._task_key(seg)
        if spec.get("fov_name"):
            argv += ["--fov-name", str(spec["fov_name"])]
        if spec.get("fov_path"):
            argv += ["--fov-path", str(spec["fov_path"])]

        return [Task(
            name="sam3d_body.initial_mhr",
            argv=argv,
            cwd=str(runtime.get("cwd") or repo),
            env={str(k): str(v) for k, v in (runtime.get("env") or {}).items()},
            outputs=["mhr_init.npz", "mhr_init.json"],
            signature={
                "provider": "sam3d_body",
                "worker": "sam3d_body.v2",
                "checkpoint": lightweight_path_fingerprint(checkpoint),
                "mhr_path": lightweight_path_fingerprint(mhr_path),
                "segmentation_cache_key": seg_key,
                "inference_type": spec.get("inference_type", "full"),
                "fov_name": spec.get("fov_name"),
                "fov_path": lightweight_path_fingerprint(spec.get("fov_path")),
            },
        )]

    def _build_mhr_refine_task(
        self,
        pose: Task | None,
        sam: Task | None,
    ) -> list[Task]:
        spec = self.job.raw.get("mhr_refine") or {}
        if not spec or spec.get("enabled", False) is False:
            return []
        if spec.get("command"):
            return self._build_external_task("mhr.refine", spec)
        if pose is None or sam is None:
            raise ValueError(
                "Built-in mhr_refine requires sapiens.pose and sam3d_body.initial_mhr"
            )

        runtime = spec.get("runtime") or self.job.sam3d_body.get("runtime") or {}
        python = runtime.get("python")
        mhr_model = spec.get("mhr_model") or self.job.sam3d_body.get("mhr_path")
        if not python or not mhr_model:
            raise ValueError(
                "mhr_refine requires runtime.python and an MHR TorchScript model"
            )

        argv = [
            str(python),
            str(self.mhr_refine_worker_script),
            "--mhr-model", str(mhr_model),
            "--mhr-init", str(self._task_dir(sam) / "mhr_init.npz"),
            "--pose-mhr70", str(self._task_dir(pose) / "pose_mhr70.json"),
            "--output-dir", "__TASK_OUTPUT__",
            "--device", self.job.device,
            "--steps", str(int(spec.get("steps", 80))),
            "--lr", str(float(spec.get("lr", 0.02))),
            "--score-threshold", str(float(spec.get("score_threshold", 0.25))),
        ]
        if spec.get("optimize_identity", False):
            argv.append("--optimize-identity")

        return [Task(
            name="mhr.refine",
            argv=argv,
            cwd=str(runtime.get("cwd")) if runtime.get("cwd") else None,
            env={str(k): str(v) for k, v in (runtime.get("env") or {}).items()},
            outputs=["mhr_final.npz", "mhr_final.json"],
            signature={
                "provider": "mhr",
                "worker": "mhr_refine.v1",
                "mhr_model": lightweight_path_fingerprint(mhr_model),
                "sam3d_cache_key": self._task_key(sam),
                "pose_cache_key": self._task_key(pose),
                "steps": int(spec.get("steps", 80)),
                "lr": float(spec.get("lr", 0.02)),
                "score_threshold": float(spec.get("score_threshold", 0.25)),
                "optimize_identity": bool(spec.get("optimize_identity", False)),
            },
        )]

    def _build_geometry_alignment_task(
        self,
        pose: Task | None,
        fusion: Task | None,
        refine: Task | None,
    ) -> list[Task]:
        spec = self.job.raw.get("geometry_alignment") or {}
        if spec.get("enabled", True) is False:
            return []
        if pose is None or fusion is None or refine is None:
            emit(
                "task_unavailable",
                task="fusion.geometry_alignment",
                reason="requires sapiens.pose, fusion.surface and mhr.refine",
            )
            return []

        runtime = spec.get("runtime") or self.job.sapiens.get("runtime") or {}
        python = str(runtime.get("python") or sys.executable)

        argv = [
            python,
            str(self.geometry_alignment_worker_script),
            "--surface", str(self._task_dir(fusion) / "surface_mesh.npz"),
            "--surface-meta", str(self._task_dir(fusion) / "surface_mesh_meta.json"),
            "--mhr-final", str(self._task_dir(refine) / "mhr_final.npz"),
            "--pose-mhr70", str(self._task_dir(pose) / "pose_mhr70.json"),
            "--output-dir", "__TASK_OUTPUT__",
            "--pose-score-threshold", str(float(spec.get("pose_score_threshold", 0.20))),
            "--sample-radius", str(int(spec.get("sample_radius", 3))),
            "--irls-iters", str(int(spec.get("irls_iters", 8))),
        ]

        return [Task(
            name="fusion.geometry_alignment",
            argv=argv,
            cwd=str(runtime.get("cwd")) if runtime.get("cwd") else None,
            env={str(k): str(v) for k, v in (runtime.get("env") or {}).items()},
            outputs=["geometry_alignment.npz", "geometry_alignment.json"],
            signature={
                "provider": "sphysics",
                "worker": "geometry_alignment.v1",
                "surface_cache_key": self._task_key(fusion),
                "mhr_refine_cache_key": self._task_key(refine),
                "pose_cache_key": self._task_key(pose),
                "settings": {
                    "pose_score_threshold": float(spec.get("pose_score_threshold", 0.20)),
                    "sample_radius": int(spec.get("sample_radius", 3)),
                    "irls_iters": int(spec.get("irls_iters", 8)),
                },
            },
        )]

    def _build_physics_proxy_task(
        self,
        fusion: Task | None,
        refine: Task | None,
        alignment: Task | None,
        scale_lock: Task | None,
    ) -> list[Task]:
        spec = self.job.raw.get("physics_proxy") or {}
        if spec.get("enabled", True) is False:
            return []
        if fusion is None or refine is None or alignment is None or scale_lock is None:
            emit(
                "task_unavailable",
                task="physics.proxy",
                reason="requires fusion.surface, mhr.refine, fusion.geometry_alignment and scale.lock",
            )
            return []

        assets_dir = spec.get("mhr_assets_dir")
        if not assets_dir:
            emit(
                "task_unavailable",
                task="physics.proxy",
                reason="physics_proxy.mhr_assets_dir is not configured",
            )
            return []

        runtime = spec.get("runtime") or self.job.sam3d_body.get("runtime") or {}
        python = str(runtime.get("python") or sys.executable)
        lod = int(spec.get("lod", 4))

        argv = [
            python,
            str(self.physics_proxy_worker_script),
            "--mhr-assets-dir", str(assets_dir),
            "--mhr-final", str(self._task_dir(refine) / "mhr_final.npz"),
            "--alignment", str(self._task_dir(alignment) / "geometry_alignment.npz"),
            "--surface", str(self._task_dir(fusion) / "surface_mesh.npz"),
            "--surface-meta", str(self._task_dir(fusion) / "surface_mesh_meta.json"),
            "--scale-lock", str(self._task_dir(scale_lock) / "scale_lock.json"),
            "--output-dir", "__TASK_OUTPUT__",
            "--lod", str(lod),
            "--device", str(spec.get("device", "cpu")),
            "--controller-cell-px", str(int(spec.get("controller_cell_px", 12))),
            "--max-observed-controllers", str(int(spec.get("max_observed_controllers", 8000))),
            "--uv-cost-weight", str(float(spec.get("uv_cost_weight", 0.25))),
        ]
        mechanical_profile = spec.get("mechanical_profile")
        if mechanical_profile:
            argv += ["--mechanical-profile", str(mechanical_profile)]

        return [Task(
            name="physics.proxy",
            argv=argv,
            cwd=str(runtime.get("cwd")) if runtime.get("cwd") else None,
            env={str(k): str(v) for k, v in (runtime.get("env") or {}).items()},
            outputs=["physics_proxy.npz", "physics_proxy.json"],
            signature={
                "provider": "sphysics",
                "worker": "physics_proxy.v1",
                "mhr_assets_dir": lightweight_path_fingerprint(assets_dir),
                "mechanical_profile": (
                    lightweight_path_fingerprint(mechanical_profile)
                    if mechanical_profile
                    else "mhr_rig_priors"
                ),
                "mhr_refine_cache_key": self._task_key(refine),
                "alignment_cache_key": self._task_key(alignment),
                "surface_cache_key": self._task_key(fusion),
                "scale_cache_key": self._task_key(scale_lock),
                "settings": {
                    "lod": lod,
                    "device": str(spec.get("device", "cpu")),
                    "controller_cell_px": int(spec.get("controller_cell_px", 12)),
                    "max_observed_controllers": int(spec.get("max_observed_controllers", 8000)),
                    "uv_cost_weight": float(spec.get("uv_cost_weight", 0.25)),
                    "correspondence": "projected_mhr_zbuffer_then_fallback",
                },
            },
        )]

    def _build_scale_lock_task(
        self,
        *,
        fusion: Task | None,
        pose: Task | None,
        refine: Task | None,
        alignment: Task | None,
        sharp: Task | None,
        depth_pro2: Task | None,
        observed: Task | None,
    ) -> list[Task]:
        spec = self.job.scale
        if spec.get("enabled", True) is False:
            return []

        runtime = spec.get("runtime") or self.job.sapiens.get("runtime") or {}
        python = str(runtime.get("python") or sys.executable)
        argv = [
            python,
            str(self.scale_lock_worker_script),
            "--geometry-engine", self.job.geometry_engine,
            "--output-dir", "__TASK_OUTPUT__",
            "--warn-relative-disagreement",
            str(float(spec.get("warn_relative_disagreement", 0.05))),
        ]
        dependencies: dict[str, str] = {}

        if bool(spec.get("allow_anthropometric_fallback", True)):
            argv.append("--allow-anthropometric-fallback")
        if self.job.physics_enabled:
            argv.append("--require-resolved")
        if self.job.user_height_m is not None:
            argv += ["--user-height-m", str(self.job.user_height_m)]

        if fusion is not None:
            argv += [
                "--surface", str(self._task_dir(fusion) / "surface_mesh.npz"),
                "--surface-meta", str(self._task_dir(fusion) / "surface_mesh_meta.json"),
            ]
            dependencies["surface"] = self._task_key(fusion)
        if pose is not None:
            argv += [
                "--pose-mhr70", str(self._task_dir(pose) / "pose_mhr70.json"),
            ]
            dependencies["pose"] = self._task_key(pose)
        if refine is not None:
            argv += [
                "--mhr-final", str(self._task_dir(refine) / "mhr_final.npz"),
                "--mhr-final-meta", str(self._task_dir(refine) / "mhr_final.json"),
            ]
            dependencies["mhr_refine"] = self._task_key(refine)
        if alignment is not None:
            argv += [
                "--alignment", str(self._task_dir(alignment) / "geometry_alignment.npz"),
                "--alignment-meta", str(self._task_dir(alignment) / "geometry_alignment.json"),
            ]
            dependencies["alignment"] = self._task_key(alignment)
        if sharp is not None:
            argv += [
                "--ml-sharp-meta", str(self._task_dir(sharp) / "geometry_meta.json"),
            ]
            dependencies["ml_sharp"] = self._task_key(sharp)
        if depth_pro2 is not None:
            argv += [
                "--depth-pro2-meta", str(self._task_dir(depth_pro2) / "depth_pro2_meta.json"),
            ]
            dependencies["depth_pro2"] = self._task_key(depth_pro2)
        if observed is not None:
            argv += [
                "--observed-geometry-meta",
                str(self._task_dir(observed) / "observed_geometry_meta.json"),
            ]
            dependencies["observed_geometry"] = self._task_key(observed)

        return [Task(
            name="scale.lock",
            argv=argv,
            cwd=str(runtime.get("cwd")) if runtime.get("cwd") else None,
            env={str(k): str(v) for k, v in (runtime.get("env") or {}).items()},
            outputs=["scale_lock.json"],
            signature={
                "provider": "human_asset_baker",
                "worker": "scale_lock.v1",
                "geometry_engine": self.job.geometry_engine,
                "dependencies": dependencies,
                "settings": {
                    "user_height_m": self.job.user_height_m,
                    "warn_relative_disagreement": float(
                        spec.get("warn_relative_disagreement", 0.05)
                    ),
                    "allow_anthropometric_fallback": bool(
                        spec.get("allow_anthropometric_fallback", True)
                    ),
                    "require_resolved": self.job.physics_enabled,
                },
            },
        )]

    def _build_render_priors_task(
        self,
        segmentation: Task | None,
    ) -> list[Task]:
        spec = self.job.raw.get("render_priors") or {}
        if spec.get("enabled", True) is False:
            return []
        if segmentation is None:
            emit(
                "task_unavailable",
                task="render.priors",
                reason="requires Sapiens segmentation probabilities",
            )
            return []

        runtime = spec.get("runtime") or self.job.sapiens.get("runtime") or {}
        python = str(runtime.get("python") or sys.executable)
        skin_specular = float(spec.get("skin_specular_ue", 0.35))
        dielectric_specular = float(spec.get("dielectric_specular_ue", 0.50))

        argv = [
            python,
            str(self.render_priors_worker_script),
            "--segmentation",
            str(self._task_dir(segmentation) / "segmentation.npz"),
            "--segmentation-meta",
            str(self._task_dir(segmentation) / "segmentation_meta.json"),
            "--output-dir",
            "__TASK_OUTPUT__",
            "--skin-specular-ue",
            str(skin_specular),
            "--dielectric-specular-ue",
            str(dielectric_specular),
        ]

        return [Task(
            name="render.priors",
            argv=argv,
            cwd=str(runtime.get("cwd")) if runtime.get("cwd") else None,
            env={str(k): str(v) for k, v in (runtime.get("env") or {}).items()},
            outputs=["render_priors.npz", "render_priors_meta.json"],
            signature={
                "provider": "human_asset_baker",
                "worker": "render_priors.v1",
                "segmentation_cache_key": self._task_key(segmentation),
                "settings": {
                    "skin_specular_ue": skin_specular,
                    "dielectric_specular_ue": dielectric_specular,
                    "sss_source": "sapiens_skin_probability",
                },
            },
        )]

    def _build_marigold_task(
        self,
        modality: str,
        *,
        force_enabled: bool = False,
    ) -> list[Task]:
        cfg = self.job.marigold
        spec = cfg.get(modality) or {}
        if not spec:
            return []
        if not force_enabled and spec.get("enabled", False) is False:
            return []
        if spec.get("command"):
            return self._build_external_task(f"marigold.{modality}", spec)

        repo = spec.get("repo") or cfg.get("repo")
        runtime = spec.get("runtime") or cfg.get("runtime") or {}
        python = runtime.get("python")
        if not repo or not python:
            emit(
                "task_unavailable",
                task=f"marigold.{modality}",
                reason="requires marigold.repo and runtime.python, or an explicit command",
            )
            return []

        max_side = int(spec.get("max_side", cfg.get("max_side", 1024)))
        seed = int(spec.get("seed", cfg.get("seed", 2025)))
        checkpoint = spec.get("checkpoint")
        official_modality = "normals" if modality == "normal" else modality

        argv = [
            str(python),
            str(self.marigold_worker_script),
            "--repo", str(repo),
            "--modality", official_modality,
            "--input", str(self.job.image.resolve()),
            "--output-dir", "__TASK_OUTPUT__",
            "--max-side", str(max_side),
            "--seed", str(seed),
        ]
        if checkpoint:
            argv += ["--checkpoint", str(checkpoint)]

        output_name = {
            "depth": "depth.npy",
            "normal": "normal.npy",
            "albedo": "albedo.npy",
        }[modality]

        return [Task(
            name=f"marigold.{modality}",
            argv=argv,
            cwd=str(runtime.get("cwd") or repo),
            env={str(k): str(v) for k, v in (runtime.get("env") or {}).items()},
            outputs=[output_name, "meta.json"],
            signature={
                "provider": "marigold-v2",
                "worker": "marigold_v2.v1",
                "repo": lightweight_path_fingerprint(repo),
                "checkpoint": (
                    lightweight_path_fingerprint(checkpoint)
                    if checkpoint
                    else "official_default_for_modality"
                ),
                "modality": modality,
                "max_side": max_side,
                "seed": seed,
                "runtime_env": {
                    k: v
                    for k, v in (runtime.get("env") or {}).items()
                    if k in {"DEPTH_ASSETS_DIR", "CUDA_VISIBLE_DEVICES"}
                },
            },
        )]

    def _build_appearance_pack_task(
        self,
        fusion: Task | None,
        sharp: Task | None,
        observed: Task | None,
        depth_pro2: Task | None,
        scale_lock: Task | None,
        render_priors: Task | None,
        sapiens_albedo: Task | None,
        albedo_provider: str,
        genesis9_roughness: Task | None,
        roughness_provider: str,
        marigold_depth: Task | None,
        marigold_normal: Task | None,
        marigold_albedo: Task | None,
    ) -> list[Task]:
        spec = self.job.raw.get("appearance_pack") or {}
        if spec.get("enabled", True) is False:
            return []
        if fusion is None and sharp is None:
            emit(
                "task_unavailable",
                task="appearance.pack",
                reason="requires a fused observed surface or native ml-sharp geometry",
            )
            return []

        runtime = spec.get("runtime") or self.job.sapiens.get("runtime") or {}
        python = str(runtime.get("python") or sys.executable)

        argv = [
            python,
            str(self.appearance_pack_worker_script),
            "--geometry-engine", self.job.geometry_engine,
            "--source-image", str(self.job.image.resolve()),
            "--source-sha256", self.source_sha,
            "--output-dir", "__TASK_OUTPUT__",
        ]
        dependencies: dict[str, str] = {}

        if scale_lock is not None:
            argv += [
                "--scale-lock", str(self._task_dir(scale_lock) / "scale_lock.json"),
            ]
            dependencies["scale"] = self._task_key(scale_lock)

        if fusion is not None:
            argv += [
                "--surface", str(self._task_dir(fusion) / "surface_mesh.npz"),
                "--surface-meta", str(self._task_dir(fusion) / "surface_mesh_meta.json"),
            ]
            dependencies["surface"] = self._task_key(fusion)

        if sharp is not None:
            argv += [
                "--native-geometry", str(self._task_dir(sharp) / "gaussians.ply"),
                "--native-geometry-meta", str(self._task_dir(sharp) / "geometry_meta.json"),
            ]
            dependencies["native_geometry"] = self._task_key(sharp)

        if observed is not None:
            argv += [
                "--observed-geometry-meta",
                str(self._task_dir(observed) / "observed_geometry_meta.json"),
            ]
            dependencies["observed_geometry"] = self._task_key(observed)

        if depth_pro2 is not None:
            dependencies["depth_pro2"] = self._task_key(depth_pro2)

        if render_priors is not None:
            argv += [
                "--render-priors",
                str(self._task_dir(render_priors) / "render_priors.npz"),
                "--render-priors-meta",
                str(self._task_dir(render_priors) / "render_priors_meta.json"),
            ]
            dependencies["render_priors"] = self._task_key(render_priors)

        argv += [
            "--albedo-provider", albedo_provider,
            "--roughness-provider", roughness_provider,
        ]

        if genesis9_roughness is not None:
            argv += [
                "--genesis9-roughness",
                str(self._task_dir(genesis9_roughness) / "roughness.npy"),
                "--genesis9-roughness-meta",
                str(
                    self._task_dir(genesis9_roughness)
                    / "roughness_meta.json"
                ),
            ]
            dependencies["genesis9_roughness"] = self._task_key(
                genesis9_roughness
            )

        if sapiens_albedo is not None:
            argv += [
                "--sapiens-albedo",
                str(self._task_dir(sapiens_albedo) / "albedo.npy"),
                "--sapiens-albedo-meta",
                str(self._task_dir(sapiens_albedo) / "albedo_meta.json"),
            ]
            dependencies["sapiens_albedo"] = self._task_key(sapiens_albedo)

        for modality, task, filename in (
            ("depth", marigold_depth, "depth.npy"),
            ("normal", marigold_normal, "normal.npy"),
            ("albedo", marigold_albedo, "albedo.npy"),
        ):
            if task is None:
                continue
            argv += [
                f"--marigold-{modality}", str(self._task_dir(task) / filename),
                f"--marigold-{modality}-meta", str(self._task_dir(task) / "meta.json"),
            ]
            dependencies[f"marigold_{modality}"] = self._task_key(task)

        return [Task(
            name="appearance.pack",
            argv=argv,
            cwd=str(runtime.get("cwd")) if runtime.get("cwd") else None,
            env={str(k): str(v) for k, v in (runtime.get("env") or {}).items()},
            outputs=["asset.sapp", "appearance_manifest.json"],
            signature={
                "provider": "human_asset_baker",
                "worker": "appearance_pack.v5",
                "geometry_engine": self.job.geometry_engine,
                "dependencies": dependencies,
                "albedo_provider": albedo_provider,
                "roughness_provider": roughness_provider,
            },
        )]

    def _build_runtime_pack_task(
        self,
        fusion: Task | None,
        alignment: Task | None,
        physics: Task | None,
        appearance: Task | None,
        scale_lock: Task | None,
    ) -> list[Task]:
        spec = self.job.raw.get("runtime_pack") or {}
        if spec.get("enabled", True) is False:
            return []
        if (
            fusion is None
            or alignment is None
            or physics is None
            or appearance is None
            or scale_lock is None
        ):
            emit(
                "task_unavailable",
                task="runtime.pack",
                reason="requires appearance.pack, scale.lock, fusion.surface, fusion.geometry_alignment and physics.proxy",
            )
            return []

        runtime = spec.get("runtime") or self.job.sapiens.get("runtime") or {}
        python = str(runtime.get("python") or sys.executable)

        argv = [
            python,
            str(self.runtime_pack_worker_script),
            "--physics", str(self._task_dir(physics) / "physics_proxy.npz"),
            "--physics-meta", str(self._task_dir(physics) / "physics_proxy.json"),
            "--surface", str(self._task_dir(fusion) / "surface_mesh.npz"),
            "--surface-meta", str(self._task_dir(fusion) / "surface_mesh_meta.json"),
            "--alignment", str(self._task_dir(alignment) / "geometry_alignment.npz"),
            "--alignment-meta", str(self._task_dir(alignment) / "geometry_alignment.json"),
            "--source-image", str(self.job.image.resolve()),
            "--source-sha256", self.source_sha,
            "--appearance-asset", str(self._task_dir(appearance) / "asset.sapp"),
            "--scale-lock", str(self._task_dir(scale_lock) / "scale_lock.json"),
            "--output-dir", "__TASK_OUTPUT__",
        ]
        if spec.get("include_surface_semantics", True) is False:
            argv.append("--no-surface-semantics")

        return [Task(
            name="runtime.pack",
            argv=argv,
            cwd=str(runtime.get("cwd")) if runtime.get("cwd") else None,
            env={str(k): str(v) for k, v in (runtime.get("env") or {}).items()},
            outputs=["asset.sphys", "runtime_manifest.json"],
            signature={
                "provider": "sphysics",
                "worker": "runtime_pack.v1",
                "surface_cache_key": self._task_key(fusion),
                "alignment_cache_key": self._task_key(alignment),
                "physics_cache_key": self._task_key(physics),
                "appearance_cache_key": self._task_key(appearance),
                "scale_cache_key": self._task_key(scale_lock),
                "include_surface_semantics": bool(spec.get("include_surface_semantics", True)),
            },
        )]

    def _build_external_task(self, name: str, spec: Any) -> list[Task]:
        if not spec or spec.get("enabled", False) is False:
            return []

        command = spec.get("command")
        if not command:
            emit(
                "task_unavailable",
                task=name,
                reason="enabled but no command configured",
            )
            return []

        if isinstance(command, str):
            command = shlex.split(command, posix=os.name != "nt")

        argv = [str(x) for x in command]
        outputs = [str(x) for x in spec.get("outputs", ["result.json"])]
        return [Task(
            name=name,
            argv=argv,
            cwd=str(spec.get("cwd")) if spec.get("cwd") else None,
            env={str(k): str(v) for k, v in (spec.get("env") or {}).items()},
            outputs=outputs,
            signature={
                "provider": name.split(".", 1)[0],
                "command": argv,
                "model": spec.get("model"),
                "version": spec.get("version"),
                "settings": spec.get("settings") or {},
            },
        )]

    def _task_key(self, task: Task) -> str:
        return cache_key(self.source_sha, task.name, task.signature)

    def _task_dir(self, task: Task) -> Path:
        return self.cache_root / _safe_name(task.name) / self._task_key(task)

    def run(self) -> dict[str, Any]:
        self.root.mkdir(parents=True, exist_ok=True)
        self.cache_root.mkdir(parents=True, exist_ok=True)
        tasks = self.build_tasks()

        emit(
            "job_start",
            image=str(self.job.image),
            task_count=len(tasks),
            dry_run=self.dry_run,
            physics_enabled=self.job.physics_enabled,
        )

        appearance_task: Task | None = None
        physics_pack_task: Task | None = None

        for index, task in enumerate(tasks):
            emit("task_plan", task=task.name, index=index, total=len(tasks))
            self._run_task(task)
            if task.name == "appearance.pack":
                appearance_task = task
            elif task.name == "runtime.pack":
                physics_pack_task = task

        if appearance_task is not None:
            appearance_path = self._task_dir(appearance_task) / "asset.sapp"
            if self.dry_run or appearance_path.is_file():
                self.manifest["appearance_asset"] = str(appearance_path)

        if physics_pack_task is not None:
            physics_path = self._task_dir(physics_pack_task) / "asset.sphys"
            if self.dry_run or physics_path.is_file():
                self.manifest["physics_asset"] = str(physics_path)

        # Transitional alias for existing UE bridge code.
        self.manifest["runtime_asset"] = (
            self.manifest.get("physics_asset")
            or self.manifest.get("appearance_asset")
        )

        manifest_path = self.root / "manifest.json"
        manifest_path.write_text(
            json.dumps(self.manifest, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        emit(
            "job_complete",
            manifest=str(manifest_path),
            appearance_asset=self.manifest.get("appearance_asset"),
            physics_asset=self.manifest.get("physics_asset"),
            runtime_asset=self.manifest.get("runtime_asset"),
        )
        return self.manifest

    def _run_task(self, task: Task) -> None:
        key = self._task_key(task)
        task_dir = self._task_dir(task)
        marker = task_dir / "task_done.json"

        record: dict[str, Any] = {
            "cache_key": key,
            "signature": task.signature,
            "output_dir": str(task_dir),
            "outputs": task.outputs,
        }
        self.manifest["tasks"][task.name] = record

        if marker_valid(marker, task.outputs):
            record["status"] = "cached"
            emit("task_cached", task=task.name, cache_key=key)
            return

        argv = [
            (
                _expand_token(
                    token,
                    image=self.job.image.resolve(),
                    output=task_dir,
                    device=self.job.device,
                )
                if token != "__TASK_OUTPUT__"
                else str(task_dir)
            )
            for token in task.argv
        ]

        if self.dry_run:
            record["status"] = "dry_run"
            record["argv"] = argv
            emit("task_dry_run", task=task.name, argv=argv)
            return

        task_dir.mkdir(parents=True, exist_ok=True)
        started = time.time()
        result = run_isolated(
            task=task.name,
            argv=argv,
            cwd=task.cwd,
            env=task.env,
        )

        if result.returncode != 0:
            record["status"] = "failed"
            record["returncode"] = result.returncode
            emit("job_failed", task=task.name, returncode=result.returncode)
            raise RuntimeError(
                f"Task {task.name} failed with code {result.returncode}"
            )

        missing = [
            rel
            for rel in task.outputs
            if not (task_dir / rel).is_file()
        ]
        if missing:
            record["status"] = "failed"
            record["missing_outputs"] = missing
            raise RuntimeError(
                f"Task {task.name} completed but outputs are missing: {missing}"
            )

        marker_payload = {
            "status": "complete",
            "task": task.name,
            "cache_key": key,
            "duration_s": time.time() - started,
            "signature": task.signature,
            "outputs": task.outputs,
        }
        marker.write_text(
            json.dumps(marker_payload, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        record["status"] = "complete"
        record["duration_s"] = marker_payload["duration_s"]
        emit(
            "task_complete",
            task=task.name,
            cache_key=key,
            duration_s=record["duration_s"],
        )


def _safe_name(name: str) -> str:
    return "".join(
        char if char.isalnum() or char in "._-" else "_"
        for char in name
    )


def _expand_token(
    token: str,
    *,
    image: Path,
    output: Path,
    device: str,
) -> str:
    return (
        token
        .replace("{image}", str(image))
        .replace("{output}", str(output))
        .replace("{device}", device)
    )
