"""LichtFeld GS snapshot handoff with warm/cold rollback.

The active Gaussian snapshot is visible. The immediately previous snapshot can
remain hidden in the scene for instant A/B comparison. Older snapshots are kept
on disk and removed from the scene to avoid accumulating GPU residency.

No inference model is owned here. Sharp2 inference runs in isolated worker
processes; this module is only called after those workers have exited.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Any
import re


@dataclass
class Snapshot:
    index: int
    stage: str
    path: Path
    node_name: str
    loaded: bool = False
    visible: bool = False


def _slug(value: str) -> str:
    value = re.sub(r"[^A-Za-z0-9._-]+", "-", str(value).strip()).strip("-")
    return value or "stage"


def _set_visible(node: Any, visible: bool) -> None:
    """Use the public dynamic property contract exposed by LichtFeld."""
    setter = getattr(node, "set", None)
    if callable(setter):
        setter("visible", bool(visible))
    else:
        setattr(node, "visible", bool(visible))


class SnapshotStack:
    """Disk-backed GS history with a bounded number of hidden warm snapshots."""

    def __init__(self, base_name: str, warm_hidden_limit: int = 1):
        if warm_hidden_limit < 0:
            raise ValueError("warm_hidden_limit must be >= 0")
        self.base_name = _slug(base_name)
        self.warm_hidden_limit = int(warm_hidden_limit)
        self.records: list[Snapshot] = []
        self.active_index: int | None = None

    @property
    def active(self) -> Snapshot | None:
        if self.active_index is None:
            return None
        if not (0 <= self.active_index < len(self.records)):
            return None
        return self.records[self.active_index]

    def can_revert(self) -> bool:
        return self.active_index is not None and self.active_index > 0

    def _new_record(self, path: Path, stage: str) -> Snapshot:
        idx = len(self.records)
        node_name = f"{self.base_name}__{idx + 1:02d}-{_slug(stage)}"
        return Snapshot(index=idx, stage=str(stage), path=Path(path).resolve(), node_name=node_name)

    def _remove_loaded(self, scene: Any, record: Snapshot) -> None:
        if not record.loaded:
            return
        node = scene.get_node(record.node_name)
        if node is not None:
            scene.remove_node(record.node_name)
        record.loaded = False
        record.visible = False

    def _hide(self, scene: Any, record: Snapshot | None) -> None:
        if record is None or not record.loaded:
            return
        node = scene.get_node(record.node_name)
        if node is not None:
            _set_visible(node, False)
        record.visible = False

    def _show(self, scene: Any, record: Snapshot) -> None:
        node = scene.get_node(record.node_name)
        if node is None:
            raise RuntimeError(f"Snapshot node missing: {record.node_name}")
        _set_visible(node, True)
        record.loaded = True
        record.visible = True

    def _compact(self, scene: Any) -> None:
        """Keep active + N most recent hidden snapshots resident; cold-store older ones."""
        if self.active_index is None:
            return
        warm_hidden: list[int] = []
        # Prefer the nearest previous snapshots, then nearest forward snapshots.
        for idx in range(self.active_index - 1, -1, -1):
            if len(warm_hidden) >= self.warm_hidden_limit:
                break
            if self.records[idx].loaded:
                warm_hidden.append(idx)
        if len(warm_hidden) < self.warm_hidden_limit:
            for idx in range(self.active_index + 1, len(self.records)):
                if len(warm_hidden) >= self.warm_hidden_limit:
                    break
                if self.records[idx].loaded:
                    warm_hidden.append(idx)
        keep = {self.active_index, *warm_hidden}
        for idx, record in enumerate(self.records):
            if record.loaded and idx not in keep:
                self._remove_loaded(scene, record)

    def _load_record(self, scene: Any, record: Snapshot, load_splat: Callable[[Path], Any]) -> None:
        if record.loaded and scene.get_node(record.node_name) is not None:
            return
        if not record.path.is_file() or record.path.stat().st_size <= 0:
            raise FileNotFoundError(record.path)

        payload = load_splat(record.path)
        temp = record.node_name + "__loading"
        # Clean a stale temp node from a prior interrupted import.
        if scene.get_node(temp) is not None:
            scene.remove_node(temp)
        try:
            scene.add_splat(
                name=temp,
                means=payload.means_raw,
                sh0=payload.sh0_raw,
                shN=payload.shN_raw,
                scaling=payload.scaling_raw,
                rotation=payload.rotation_raw,
                opacity=payload.opacity_raw,
                sh_degree=payload.active_sh_degree,
                scene_scale=payload.scene_scale,
            )
            temp_node = scene.get_node(temp)
            if temp_node is None:
                raise RuntimeError("LichtFeld did not expose the imported temporary node")
            # Keep the new payload hidden until the old active snapshot is hidden.
            _set_visible(temp_node, False)
            renamed = scene.rename_node(temp, record.node_name)
            if renamed is False:
                raise RuntimeError(f"Could not rename snapshot node to {record.node_name}")
            record.loaded = True
            record.visible = False
        except Exception:
            if scene.get_node(temp) is not None:
                scene.remove_node(temp)
            raise

    def commit(
        self,
        scene: Any,
        path: Path,
        stage: str,
        load_splat: Callable[[Path], Any],
    ) -> Snapshot:
        """Load a new result, then atomically switch visibility and compact history.

        The previous active snapshot is not hidden until the new node has loaded
        successfully. Therefore a failed import leaves the viewport unchanged.
        """
        record = self._new_record(Path(path), stage)
        self._load_record(scene, record, load_splat)
        # Enforce one visible Sharp2 snapshot even if a user temporarily exposed
        # an older snapshot for A/B inspection.
        for existing in self.records:
            self._hide(scene, existing)
        self.records.append(record)
        self.active_index = record.index
        self._show(scene, record)
        self._compact(scene)
        return record

    def activate(
        self,
        scene: Any,
        index: int,
        load_splat: Callable[[Path], Any],
    ) -> Snapshot:
        if not (0 <= index < len(self.records)):
            raise IndexError(index)
        target = self.records[index]
        self._load_record(scene, target, load_splat)
        for existing in self.records:
            if existing is not target:
                self._hide(scene, existing)
        self.active_index = index
        self._show(scene, target)
        self._compact(scene)
        return target

    def revert(self, scene: Any, load_splat: Callable[[Path], Any]) -> Snapshot:
        if not self.can_revert():
            raise RuntimeError("No previous GS snapshot")
        assert self.active_index is not None
        return self.activate(scene, self.active_index - 1, load_splat)

    def describe(self) -> dict:
        return {
            "active_index": self.active_index,
            "warm_hidden_limit": self.warm_hidden_limit,
            "records": [
                {
                    "index": r.index,
                    "stage": r.stage,
                    "path": str(r.path),
                    "node_name": r.node_name,
                    "loaded": r.loaded,
                    "visible": r.visible,
                }
                for r in self.records
            ],
        }
