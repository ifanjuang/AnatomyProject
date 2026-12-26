from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PySide6.QtCore import QProcess, QSettings, QUrl, Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .batch_job import load_batch_job

EVENT_PREFIX = "SPHYSICS_EVENT="


@dataclass
class SourceRow:
    path: Path
    source_kind: str
    recursive: bool = False


def _deep_get(data: dict[str, Any], *keys: str) -> Any:
    current: Any = data
    for key in keys:
        if not isinstance(current, dict):
            return None
        current = current.get(key)
    return current


def _path_status(path_value: Any) -> tuple[bool, str]:
    if not path_value:
        return False, "not configured"
    path = Path(str(path_value)).expanduser()
    return path.exists(), str(path)


class DiagnosticsDialog(QDialog):
    def __init__(
        self,
        config_path: Path,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Provider diagnostics")
        self.resize(820, 560)

        layout = QVBoxLayout(self)
        self.text = QPlainTextEdit(self)
        self.text.setReadOnly(True)
        layout.addWidget(self.text)

        buttons = QHBoxLayout()
        refresh = QPushButton("Refresh", self)
        close = QPushButton("Close", self)
        buttons.addStretch(1)
        buttons.addWidget(refresh)
        buttons.addWidget(close)
        layout.addLayout(buttons)

        refresh.clicked.connect(
            lambda: self.populate(config_path)
        )
        close.clicked.connect(self.accept)
        self.populate(config_path)

    def populate(self, config_path: Path) -> None:
        if not config_path.is_file():
            self.text.setPlainText(
                f"Base config not found:\n{config_path}"
            )
            return

        try:
            data = json.loads(
                config_path.read_text(encoding="utf-8")
            )
        except Exception as exc:
            self.text.setPlainText(
                f"Could not parse config:\n{exc}"
            )
            return

        checks: list[tuple[str, Any]] = [
            ("Sapiens repo", _deep_get(data, "sapiens", "repo")),
            ("Sapiens Python", _deep_get(data, "sapiens", "runtime", "python")),
            ("Sapiens cwd", _deep_get(data, "sapiens", "runtime", "cwd")),
            ("Depth Pro 2 Python", _deep_get(data, "depth_pro2", "runtime", "python")),
            ("Depth Pro 2 cwd", _deep_get(data, "depth_pro2", "runtime", "cwd")),
            ("ml-sharp Python", _deep_get(data, "ml_sharp", "runtime", "python")),
            ("ml-sharp cwd", _deep_get(data, "ml_sharp", "runtime", "cwd")),
            ("ml-sharp checkpoint", _deep_get(data, "ml_sharp", "checkpoint")),
            ("Marigold repo", _deep_get(data, "marigold", "repo")),
            ("Marigold Python", _deep_get(data, "marigold", "runtime", "python")),
            ("SAM 3D Body repo", _deep_get(data, "sam3d_body", "repo")),
            ("SAM 3D Body Python", _deep_get(data, "sam3d_body", "runtime", "python")),
            ("SAM 3D Body checkpoint", _deep_get(data, "sam3d_body", "checkpoint")),
            ("MHR model", _deep_get(data, "sam3d_body", "mhr_path")),
            ("MHR assets", _deep_get(data, "physics_proxy", "mhr_assets_dir")),
        ]

        tasks = _deep_get(data, "sapiens", "tasks") or {}
        for name, spec in tasks.items():
            checks.append((f"Sapiens {name} config", spec.get("config")))
            checks.append((f"Sapiens {name} checkpoint", spec.get("checkpoint")))

        pose = _deep_get(data, "sapiens", "pose") or {}
        checks.append(("Sapiens pose config", pose.get("config")))
        checks.append(("Sapiens pose checkpoint", pose.get("checkpoint")))

        lines = [f"Base config: {config_path}", ""]
        missing = 0
        for label, value in checks:
            ok, rendered = _path_status(value)
            if not ok:
                missing += 1
            state = "OK" if ok else "MISSING"
            lines.append(f"[{state:7}] {label}: {rendered}")

        lines.extend(
            [
                "",
                "Diagnostics only checks paths. It does not import Torch/CUDA or load checkpoints.",
                f"Result: {len(checks) - missing} OK / {missing} missing or unconfigured.",
            ]
        )
        self.text.setPlainText("\n".join(lines))


def motion_section() -> QWidget:
    """The motion tracker (tools/motion_tracker) as a tab; a notice if it cannot load."""
    folder = Path(__file__).resolve().parents[2] / "motion_tracker"
    if folder.is_dir() and str(folder) not in sys.path:
        sys.path.append(str(folder))
    try:
        from motion_tracker.ui import Window
    except ImportError as error:
        notice = QLabel(f"Section Mouvement indisponible : {error}\nInstallez : pip install -e \".[ui,motion]\"")
        notice.setAlignment(Qt.AlignCenter)
        return notice
    section = Window()
    section.setWindowFlags(Qt.Widget)
    return section


class HumanAssetBakerWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Human Asset Baker")
        self.resize(1280, 850)

        self.settings = QSettings("IFJArchitecture", "HumanAssetBaker")
        self.sources: list[SourceRow] = []
        self.item_to_row: dict[str, int] = {}
        self.row_item_total: dict[int, int] = {}
        self.row_item_complete: dict[int, int] = {}
        self.process: QProcess | None = None
        self.pipe_buffer = ""
        self.full_log = ""

        self._build_ui()
        self._restore_settings()
        self._update_controls()

    def _build_ui(self) -> None:
        central = QWidget(self)
        self.tabs = QTabWidget(self)
        self.tabs.addTab(central, "Assets")
        self.tabs.addTab(motion_section(), "Mouvement")
        self.setCentralWidget(self.tabs)
        root = QVBoxLayout(central)

        config_group = QGroupBox("Configuration", self)
        config_layout = QGridLayout(config_group)
        self.config_path = QLineEdit(self)
        self.output_root = QLineEdit(self)
        config_browse = QPushButton("Browse...", self)
        output_browse = QPushButton("Browse...", self)
        diagnostics = QPushButton("Diagnostics", self)

        config_layout.addWidget(QLabel("Base config JSON"), 0, 0)
        config_layout.addWidget(self.config_path, 0, 1)
        config_layout.addWidget(config_browse, 0, 2)
        config_layout.addWidget(diagnostics, 0, 3)
        config_layout.addWidget(QLabel("Output root"), 1, 0)
        config_layout.addWidget(self.output_root, 1, 1)
        config_layout.addWidget(output_browse, 1, 2)
        root.addWidget(config_group)

        source_buttons = QHBoxLayout()
        add_files = QPushButton("Add Files", self)
        add_folder = QPushButton("Add Folder", self)
        add_recursive = QPushButton("Add Folder Recursive", self)
        add_video = QPushButton("Add Video", self)
        remove = QPushButton("Remove", self)
        clear = QPushButton("Clear", self)
        for button in (add_files, add_folder, add_recursive, add_video, remove, clear):
            source_buttons.addWidget(button)
        source_buttons.addStretch(1)
        root.addLayout(source_buttons)

        self.table = QTableWidget(0, 8, self)
        self.table.setHorizontalHeaderLabels(
            ["Input", "Type", "Geometry", "DP2", "Physics", "Status", "Progress", "Output"]
        )
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(7, QHeaderView.ResizeMode.Stretch)
        root.addWidget(self.table, 3)

        settings_row = QHBoxLayout()

        geometry_group = QGroupBox("Geometry & human analysis", self)
        geometry_form = QFormLayout(geometry_group)
        self.geometry_engine = QComboBox(self)
        self.geometry_engine.addItem("Sapiens Pointmap", "sapiens")
        self.geometry_engine.addItem("ml-sharp", "ml_sharp")
        self.depth_pro2 = QCheckBox("Use Depth Pro 2", self)
        self.depth_model = QComboBox(self)
        for label, value in (
            ("S", "depthpro2-s"),
            ("B", "depthpro2-b"),
            ("L", "depthpro2-l"),
            ("H+", "depthpro2-h"),
        ):
            self.depth_model.addItem(label, value)
        self.depth_model.setCurrentIndex(3)

        self.matting = QCheckBox("Matting", self)
        self.matting.setChecked(True)
        self.segmentation = QCheckBox("Segmentation (required)", self)
        self.segmentation.setChecked(True)
        self.segmentation.setEnabled(False)
        self.sapiens_normal = QCheckBox("Sapiens Normal", self)
        self.sapiens_normal.setChecked(True)
        self.aux_pointmap = QCheckBox("Sapiens Pointmap auxiliary for ml-sharp", self)

        geometry_form.addRow("Geometry engine", self.geometry_engine)
        geometry_form.addRow(self.depth_pro2)
        geometry_form.addRow("Depth Pro 2 model", self.depth_model)
        geometry_form.addRow(self.matting)
        geometry_form.addRow(self.segmentation)
        geometry_form.addRow(self.sapiens_normal)
        geometry_form.addRow(self.aux_pointmap)

        scale_group = QGroupBox("Scale & structure", self)
        scale_form = QFormLayout(scale_group)
        self.known_height = QCheckBox("Known person height", self)
        self.height_cm = QDoubleSpinBox(self)
        self.height_cm.setRange(50.0, 280.0)
        self.height_cm.setDecimals(1)
        self.height_cm.setValue(178.0)
        self.height_cm.setSuffix(" cm")
        self.complete_body = QCheckBox("Complete body for structure/Physics", self)
        self.physics = QCheckBox("Enable Physics (still images)", self)
        scale_form.addRow(self.known_height)
        scale_form.addRow("Height", self.height_cm)
        scale_form.addRow(self.complete_body)
        scale_form.addRow(self.physics)
        scale_form.addRow(QLabel("Pose: Auto (scale / structural fit / Physics only)"))

        render_group = QGroupBox("Precomputed render layers", self)
        render_form = QFormLayout(render_group)
        self.photo_unlit = QCheckBox("Keep Photo / Unlit source appearance", self)
        self.photo_unlit.setChecked(True)
        self.photo_unlit.setEnabled(False)
        self.auto_skin_maps = QLabel(
            "SSS + Specular: Auto from Sapiens segmentation",
            self,
        )
        self.marigold_depth = QCheckBox("Marigold Depth", self)
        self.marigold_normal = QCheckBox("Marigold Normal / Ndetail", self)
        self.albedo_provider = QComboBox(self)
        self.albedo_provider.addItem(
            "Auto — Sapiens2 when available, otherwise Marigold",
            "auto",
        )
        self.albedo_provider.addItem("Sapiens2", "sapiens")
        self.albedo_provider.addItem("Marigold V2", "marigold")
        self.albedo_provider.addItem("Off", "none")
        self.roughness_provider = QComboBox(self)
        self.roughness_provider.addItem(
            "Auto — Genesis 9 when available, otherwise semantic",
            "auto",
        )
        self.roughness_provider.addItem("Genesis 9 transferred", "genesis9")
        self.roughness_provider.addItem(
            "Sapiens semantic prior",
            "semantic",
        )
        self.roughness_provider.addItem("Off", "none")
        self.video_window = QSpinBox(self)
        self.video_window.setRange(2, 64)
        self.video_window.setValue(16)
        self.video_overlap = QSpinBox(self)
        self.video_overlap.setRange(0, 63)
        self.video_overlap.setValue(4)
        render_form.addRow(self.photo_unlit)
        render_form.addRow(self.auto_skin_maps)
        render_form.addRow(self.marigold_depth)
        render_form.addRow(self.marigold_normal)
        render_form.addRow("Albedo", self.albedo_provider)
        render_form.addRow("Roughness", self.roughness_provider)
        render_form.addRow("DP2 video window", self.video_window)
        render_form.addRow("DP2 video overlap", self.video_overlap)

        settings_row.addWidget(geometry_group, 1)
        settings_row.addWidget(scale_group, 1)
        settings_row.addWidget(render_group, 1)
        root.addLayout(settings_row)

        action_row = QHBoxLayout()
        self.start_button = QPushButton("Start Queue", self)
        self.cancel_button = QPushButton("Cancel", self)
        self.cancel_button.setEnabled(False)
        self.retry_button = QPushButton("Retry Failed", self)
        self.copy_log_button = QPushButton("Copy Full Log", self)
        self.open_output_button = QPushButton("Open Output", self)
        action_row.addWidget(self.start_button)
        action_row.addWidget(self.cancel_button)
        action_row.addWidget(self.retry_button)
        action_row.addStretch(1)
        action_row.addWidget(self.copy_log_button)
        action_row.addWidget(self.open_output_button)
        root.addLayout(action_row)

        status_row = QHBoxLayout()
        self.status_label = QLabel("Idle", self)
        self.current_label = QLabel("", self)
        self.overall_progress = QProgressBar(self)
        self.overall_progress.setRange(0, 100)
        self.overall_progress.setValue(0)
        status_row.addWidget(self.status_label)
        status_row.addWidget(self.current_label, 1)
        status_row.addWidget(self.overall_progress)
        root.addLayout(status_row)

        self.log = QPlainTextEdit(self)
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(10000)
        root.addWidget(self.log, 2)

        config_browse.clicked.connect(self._browse_config)
        output_browse.clicked.connect(self._browse_output)
        diagnostics.clicked.connect(self._show_diagnostics)
        add_files.clicked.connect(self._add_files)
        add_folder.clicked.connect(lambda: self._add_folder(False))
        add_recursive.clicked.connect(lambda: self._add_folder(True))
        add_video.clicked.connect(self._add_video)
        remove.clicked.connect(self._remove_selected)
        clear.clicked.connect(self._clear_sources)
        self.start_button.clicked.connect(self._start)
        self.cancel_button.clicked.connect(self._cancel)
        self.retry_button.clicked.connect(self._start)
        self.copy_log_button.clicked.connect(self._copy_log)
        self.open_output_button.clicked.connect(self._open_output)

        for widget in (
            self.geometry_engine,
            self.depth_pro2,
            self.depth_model,
            self.matting,
            self.sapiens_normal,
            self.aux_pointmap,
            self.known_height,
            self.height_cm,
            self.complete_body,
            self.physics,
            self.marigold_depth,
            self.marigold_normal,
            self.albedo_provider,
            self.roughness_provider,
            self.video_window,
            self.video_overlap,
        ):
            if isinstance(widget, QComboBox):
                widget.currentIndexChanged.connect(self._update_controls)
            elif isinstance(widget, (QSpinBox, QDoubleSpinBox)):
                widget.valueChanged.connect(self._update_controls)
            else:
                widget.toggled.connect(self._update_controls)

    def _restore_settings(self) -> None:
        default_config = Path(__file__).resolve().parents[1] / "config.example.json"
        self.config_path.setText(self.settings.value("config_path", str(default_config)))
        self.output_root.setText(self.settings.value("output_root", ""))

    def closeEvent(self, event) -> None:
        self.settings.setValue("config_path", self.config_path.text())
        self.settings.setValue("output_root", self.output_root.text())
        super().closeEvent(event)

    def _browse_config(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Base Human Asset Baker config",
            self.config_path.text(),
            "JSON (*.json)",
        )
        if path:
            self.config_path.setText(path)

    def _browse_output(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "Output root", self.output_root.text())
        if path:
            self.output_root.setText(path)

    def _show_diagnostics(self) -> None:
        DiagnosticsDialog(Path(self.config_path.text()).expanduser(), self).exec()

    def _add_source(self, path: Path, source_kind: str, recursive: bool = False) -> None:
        resolved = path.expanduser().resolve()
        if any(s.path == resolved and s.recursive == recursive for s in self.sources):
            return
        self.sources.append(SourceRow(resolved, source_kind, recursive))
        self._refresh_table()

    def _add_files(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Add images",
            "",
            "Images (*.jpg *.jpeg *.png *.tif *.tiff *.webp *.bmp)",
        )
        for path in paths:
            self._add_source(Path(path), "image")

    def _add_video(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Add videos",
            "",
            "Videos (*.mp4 *.mov *.mkv *.avi *.webm *.m4v)",
        )
        for path in paths:
            self._add_source(Path(path), "video")

    def _add_folder(self, recursive: bool) -> None:
        path = QFileDialog.getExistingDirectory(
            self,
            "Add folder recursively" if recursive else "Add folder",
        )
        if path:
            self._add_source(Path(path), "folder", recursive)

    def _remove_selected(self) -> None:
        rows = sorted(
            {index.row() for index in self.table.selectionModel().selectedRows()},
            reverse=True,
        )
        for row in rows:
            if 0 <= row < len(self.sources):
                self.sources.pop(row)
        self._refresh_table()

    def _clear_sources(self) -> None:
        if self.process is None:
            self.sources.clear()
            self._refresh_table()

    def _refresh_table(self) -> None:
        self.table.setRowCount(len(self.sources))
        engine_name = "Sapiens" if self.geometry_engine.currentData() == "sapiens" else "ml-sharp"
        dp2 = "On" if self.depth_pro2.isChecked() else "Off"
        for row, source in enumerate(self.sources):
            kind = source.source_kind
            if kind == "folder" and source.recursive:
                kind = "folder recursive"
            values = [
                str(source.path),
                kind,
                engine_name,
                dp2,
                "Off" if source.source_kind == "video" else ("On" if self.physics.isChecked() else "Off"),
                "Queued",
                "0%",
                "",
            ]
            for column, value in enumerate(values):
                self.table.setItem(row, column, QTableWidgetItem(value))

    def _update_controls(self, *_args) -> None:
        is_ml_sharp = self.geometry_engine.currentData() == "ml_sharp"
        self.aux_pointmap.setEnabled(is_ml_sharp)
        self.depth_model.setEnabled(self.depth_pro2.isChecked())
        self.height_cm.setEnabled(self.known_height.isChecked())
        self.video_overlap.setMaximum(max(0, self.video_window.value() - 1))
        if self.video_overlap.value() >= self.video_window.value():
            self.video_overlap.setValue(max(0, self.video_window.value() - 1))
        self._refresh_table()

    def _load_base_config(self) -> dict[str, Any]:
        path = Path(self.config_path.text()).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f"Base config not found: {path}")
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("schema") != "sphysics.job.v1":
            raise ValueError("Base config must use schema sphysics.job.v1")
        return data

    def _build_job_template(self, base: dict[str, Any]) -> dict[str, Any]:
        job = copy.deepcopy(base)
        job.pop("image", None)
        job.pop("output_dir", None)

        geometry = dict(job.get("geometry") or {})
        geometry["engine"] = self.geometry_engine.currentData()
        geometry["sapiens_pointmap_auxiliary"] = self.aux_pointmap.isChecked()
        job["geometry"] = geometry

        dp2 = dict(job.get("depth_pro2") or {})
        dp2["enabled"] = self.depth_pro2.isChecked()
        dp2["model"] = self.depth_model.currentData()
        dp2["video_mode"] = "buffered"
        dp2["video_window"] = self.video_window.value()
        dp2["video_overlap"] = self.video_overlap.value()
        job["depth_pro2"] = dp2

        sapiens = dict(job.get("sapiens") or {})
        tasks = copy.deepcopy(sapiens.get("tasks") or {})
        if "segmentation" in tasks:
            tasks["segmentation"]["enabled"] = True
        if "matting" in tasks:
            tasks["matting"]["enabled"] = self.matting.isChecked()
        if "normal" in tasks:
            tasks["normal"]["enabled"] = self.sapiens_normal.isChecked()
        sapiens["tasks"] = tasks
        job["sapiens"] = sapiens

        scale = dict(job.get("scale") or {})
        scale["enabled"] = True
        scale["user_height_m"] = self.height_cm.value() / 100.0 if self.known_height.isChecked() else None
        job["scale"] = scale

        structural = dict(job.get("structural_body") or {})
        structural["enabled"] = self.complete_body.isChecked()
        job["structural_body"] = structural

        physics = dict(job.get("physics") or {})
        physics["enabled"] = self.physics.isChecked()
        job["physics"] = physics

        marigold = dict(job.get("marigold") or {})
        for key, enabled in (
            ("depth", self.marigold_depth.isChecked()),
            ("normal", self.marigold_normal.isChecked()),
        ):
            spec = dict(marigold.get(key) or {})
            spec["enabled"] = enabled
            marigold[key] = spec
        job["marigold"] = marigold

        appearance = dict(job.get("appearance") or {})
        albedo = dict(appearance.get("albedo") or {})
        albedo["provider"] = self.albedo_provider.currentData()
        appearance["albedo"] = albedo
        roughness = dict(appearance.get("roughness") or {})
        roughness["provider"] = self.roughness_provider.currentData()
        appearance["roughness"] = roughness
        job["appearance"] = appearance

        video = dict(job.get("video") or {})
        video["depth_mode"] = "buffered"
        video["depth_window"] = self.video_window.value()
        video["depth_overlap"] = self.video_overlap.value()
        job["video"] = video
        return job

    def _validate_requested_mode(self, job: dict[str, Any]) -> None:
        engine = _deep_get(job, "geometry", "engine")
        physics = bool(_deep_get(job, "physics", "enabled"))
        dp2 = bool(_deep_get(job, "depth_pro2", "enabled"))
        auxiliary = bool(_deep_get(job, "geometry", "sapiens_pointmap_auxiliary"))
        if physics and engine == "ml_sharp" and not dp2 and not auxiliary:
            raise ValueError(
                "Physics + ml-sharp needs Depth Pro 2 or Sapiens Pointmap auxiliary. "
                "Enable one of them."
            )

    def _build_batch_document(self) -> tuple[dict[str, Any], Path]:
        if not self.sources:
            raise ValueError("Queue is empty")

        output_root = Path(self.output_root.text()).expanduser().resolve()
        output_root.mkdir(parents=True, exist_ok=True)

        template = self._build_job_template(self._load_base_config())
        self._validate_requested_mode(template)

        sources = []
        for source in self.sources:
            entry: dict[str, Any] = {"path": str(source.path)}
            if source.source_kind == "folder":
                entry["recursive"] = source.recursive
            if source.source_kind == "video":
                video_scale = copy.deepcopy(template.get("scale") or {})
                video_scale["user_height_m"] = None
                entry["overrides"] = {
                    "physics": {"enabled": False},
                    "structural_body": {"enabled": False},
                    "scale": video_scale,
                }
            sources.append(entry)

        batch = {
            "schema": "humanasset.batch.v1",
            "output_root": str(output_root),
            "job_template": template,
            "sources": sources,
        }

        ui_dir = output_root / ".humanasset_ui"
        ui_dir.mkdir(parents=True, exist_ok=True)
        batch_path = ui_dir / f"queue_{time.strftime('%Y%m%d-%H%M%S')}.json"
        batch_path.write_text(
            json.dumps(batch, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        return batch, batch_path

    def _batch_command(self, batch_path: Path) -> tuple[str, list[str]]:
        if getattr(sys, "frozen", False):
            gui_exe = Path(sys.executable).resolve()
            candidates = [
                gui_exe.with_name("HumanAssetBatch.exe"),
                gui_exe.parent.parent / "HumanAssetBatch" / "HumanAssetBatch.exe",
            ]
            for candidate in candidates:
                if candidate.is_file():
                    return str(candidate), [str(batch_path)]
            raise FileNotFoundError(
                "HumanAssetBatch.exe was not found next to the packaged UI. "
                "Rebuild/distribute both PyInstaller folders."
            )

        return (
            sys.executable,
            [
                "-m",
                "sphysics.windows_app",
                "--run-batch",
                str(batch_path),
            ],
        )

    def _start(self) -> None:
        if self.process is not None:
            return

        try:
            _, batch_path = self._build_batch_document()
            batch_job = load_batch_job(batch_path)
        except Exception as exc:
            QMessageBox.critical(self, "Cannot start", str(exc))
            return

        self.item_to_row.clear()
        self.row_item_total.clear()
        self.row_item_complete.clear()

        source_path_to_row = {
            str(source.path.resolve()).lower(): row
            for row, source in enumerate(self.sources)
            if source.source_kind != "folder"
        }
        folder_rows = [
            (row, source.path.resolve())
            for row, source in enumerate(self.sources)
            if source.source_kind == "folder"
        ]

        for item in batch_job.items:
            resolved = item.input_path.resolve()
            row = source_path_to_row.get(str(resolved).lower())

            if row is None:
                for folder_row, folder_path in folder_rows:
                    try:
                        resolved.relative_to(folder_path)
                        row = folder_row
                        break
                    except ValueError:
                        continue

            if row is not None:
                self.item_to_row[item.item_id] = row
                self.row_item_total[row] = self.row_item_total.get(row, 0) + 1
                self.row_item_complete.setdefault(row, 0)

        self.pipe_buffer = ""
        self.full_log = ""
        self.log.clear()
        self.overall_progress.setValue(0)
        self.status_label.setText("Starting")
        self.current_label.setText("")

        program, arguments = self._batch_command(batch_path)
        process = QProcess(self)
        process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        process.readyReadStandardOutput.connect(self._read_process_output)
        process.finished.connect(self._process_finished)
        process.errorOccurred.connect(self._process_error)
        self.process = process

        self.start_button.setEnabled(False)
        self.cancel_button.setEnabled(True)
        process.start(program, arguments)

    def _read_process_output(self) -> None:
        if self.process is None:
            return
        raw = bytes(self.process.readAllStandardOutput()).decode("utf-8", errors="replace")
        if not raw:
            return
        self.pipe_buffer += raw
        while "\n" in self.pipe_buffer:
            line, self.pipe_buffer = self.pipe_buffer.split("\n", 1)
            self._handle_line(line.rstrip("\r"))

    def _handle_line(self, line: str) -> None:
        self.full_log += line + "\n"
        if line.startswith(EVENT_PREFIX):
            try:
                event = json.loads(line[len(EVENT_PREFIX):])
            except json.JSONDecodeError:
                self.log.appendPlainText(line)
                return
            self._handle_event(event)
        elif line:
            self.log.appendPlainText(line)

    def _row_for_item(self, item_id: str | None) -> int | None:
        if not item_id:
            return None
        if item_id in self.item_to_row:
            return self.item_to_row[item_id]
        for key, row in self.item_to_row.items():
            if item_id.startswith(key + "-f"):
                return row
        return None

    def _set_row(
        self,
        row: int | None,
        *,
        status: str | None = None,
        progress: float | None = None,
        output: str | None = None,
    ) -> None:
        if row is None:
            return
        if status is not None:
            self.table.item(row, 5).setText(status)
        if progress is not None:
            pct = max(0, min(100, round(progress * 100)))
            self.table.item(row, 6).setText(f"{pct}%")
        if output is not None:
            self.table.item(row, 7).setText(output)

    def _handle_event(self, event: dict[str, Any]) -> None:
        name = str(event.get("event") or "")
        item_id = event.get("item_id")
        row = self._row_for_item(str(item_id) if item_id else None)

        if name == "batch_start":
            self.status_label.setText("Running")
        elif name == "batch_provider_start":
            self.current_label.setText(str(event.get("task") or ""))
            self.status_label.setText("Running provider")
        elif name == "batch_item_pipeline_start":
            self._set_row(row, status="Processing")
        elif name == "batch_item_complete":
            progress = event.get("progress")
            if isinstance(progress, (int, float)):
                self._set_row(row, status="Processing", progress=float(progress))
        elif name == "batch_item_failed":
            self._set_row(row, status="Failed")
        elif name == "batch_item_result":
            if row is not None:
                self.row_item_complete[row] = self.row_item_complete.get(row, 0) + 1
                total = max(1, self.row_item_total.get(row, 1))
                done = min(total, self.row_item_complete[row])
                self._set_row(
                    row,
                    status="Complete" if done >= total else f"Complete {done}/{total}",
                    progress=float(done) / float(total),
                    output=str(event.get("output_dir") or ""),
                )

                completed_rows = sum(
                    1
                    for r, count in self.row_item_complete.items()
                    if count >= max(1, self.row_item_total.get(r, 1))
                )
                if self.sources:
                    self.overall_progress.setValue(
                        round(100.0 * completed_rows / len(self.sources))
                    )
        elif name == "task_plan":
            self.current_label.setText(str(event.get("task") or ""))
        elif name == "phase":
            phase = str(event.get("phase") or "")
            task = str(event.get("task") or "")
            self.current_label.setText(" / ".join(x for x in (task, phase) if x))
        elif name == "vram":
            free_b = event.get("free_bytes")
            total_b = event.get("total_bytes")
            if isinstance(free_b, (int, float)) and isinstance(total_b, (int, float)):
                self.status_label.setText(
                    f"GPU {free_b / 2**30:.1f}/{total_b / 2**30:.1f} GB free"
                )
        elif name == "video_extract_start":
            self._set_row(row, status="Extracting video")
        elif name == "video_extract_complete":
            self._set_row(row, status="Video frames ready")
        elif name == "batch_complete":
            self.overall_progress.setValue(100)
            self.status_label.setText("Complete")

        self.log.appendPlainText(json.dumps(event, ensure_ascii=False))

    def _process_finished(self, exit_code: int, _exit_status) -> None:
        if self.pipe_buffer:
            self._handle_line(self.pipe_buffer.rstrip("\r\n"))
            self.pipe_buffer = ""

        if exit_code == 0:
            self.status_label.setText("Complete")
            self.overall_progress.setValue(100)
            for row in range(self.table.rowCount()):
                if self.table.item(row, 5).text() != "Failed":
                    self._set_row(row, status="Complete", progress=1.0)
        else:
            self.status_label.setText(f"Failed ({exit_code})")

        if self.process is not None:
            self.process.deleteLater()
        self.process = None
        self.start_button.setEnabled(True)
        self.cancel_button.setEnabled(False)

    def _process_error(self, error) -> None:
        self.status_label.setText(f"Process error: {error}")

    def _cancel(self) -> None:
        if self.process is None:
            return
        pid = int(self.process.processId())
        self.status_label.setText("Cancelling")
        if os.name == "nt" and pid > 0:
            try:
                subprocess.run(
                    ["taskkill", "/PID", str(pid), "/T", "/F"],
                    check=False,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            except Exception:
                self.process.kill()
        else:
            self.process.kill()

    def _copy_log(self) -> None:
        QApplication.clipboard().setText(self.full_log)

    def _open_output(self) -> None:
        path = Path(self.output_root.text()).expanduser()
        if path.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.resolve())))


def run_ui() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("Human Asset Baker")
    app.setOrganizationName("IFJArchitecture")
    window = HumanAssetBakerWindow()
    window.show()
    return app.exec()
