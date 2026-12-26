"""PySide6 interface: place points, track, check, correct, analyse, export."""
import copy
import importlib.util
import json
import os
import shutil
import sys
import time
from pathlib import Path

import cv2
import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QScrollArea,
                               QListWidget, QMainWindow, QMessageBox, QPlainTextEdit, QPushButton, QSlider,
                               QVBoxLayout, QWidget)

from . import analysis, batch, body, cadence, engine, engines, export, external, relief

COLORS = ("#ff4040", "#40ff40", "#40a0ff", "#ffe040", "#ff40ff", "#40ffff", "#ffa040", "#ffffff")


class VideoView(QWidget):
    clicked = Signal(float, float, bool)  # image x, y, right button

    def __init__(self):
        super().__init__()
        self.image, self.overlay = None, []
        self.setMinimumSize(480, 480)

    def _fit(self):
        scale = min(self.width() / self.image.width(), self.height() / self.image.height())
        return scale, (self.width() - scale * self.image.width()) / 2, (self.height() - scale * self.image.height()) / 2

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#202020"))
        if self.image is None:
            return
        scale, ox, oy = self._fit()
        painter.drawImage(QRectF(ox, oy, scale * self.image.width(), scale * self.image.height()), self.image)
        to_view = lambda p: QPointF(ox + scale * p[0], oy + scale * p[1])
        for name, color, points, closed in self.overlay:
            painter.setPen(QPen(QColor(color), 2))
            view = [to_view(p) for p in points]
            if len(view) == 1:
                painter.drawLine(view[0] + QPointF(-7, 0), view[0] + QPointF(7, 0))
                painter.drawLine(view[0] + QPointF(0, -7), view[0] + QPointF(0, 7))
            elif closed:
                painter.drawPolygon(QPolygonF(view))
            else:
                painter.drawPolyline(QPolygonF(view))
            painter.drawText(view[0] + QPointF(8, -6), name)

    def mousePressEvent(self, event):
        if self.image is None:
            return
        scale, ox, oy = self._fit()
        x, y = (event.position().x() - ox) / scale, (event.position().y() - oy) / scale
        if 0 <= x < self.image.width() and 0 <= y < self.image.height():
            self.clicked.emit(x, y, event.button() == Qt.RightButton)


class Plot(QWidget):
    """Relative vertical motion of the selected track (mm)."""

    def __init__(self):
        super().__init__()
        self.values, self.cursor = None, 0
        self.setMinimumHeight(140)

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#181818"))
        if self.values is None or not np.isfinite(self.values).any():
            return
        low, high = np.nanmin(self.values), np.nanmax(self.values)
        span = max(high - low, 1e-6)
        step = self.width() / max(len(self.values) - 1, 1)
        painter.setPen(QPen(QColor("#40a0ff"), 1))
        for k in range(1, len(self.values)):
            a, b = self.values[k - 1], self.values[k]
            if np.isfinite(a) and np.isfinite(b):
                painter.drawLine(QPointF((k - 1) * step, (a - low) / span * (self.height() - 20) + 10),
                                 QPointF(k * step, (b - low) / span * (self.height() - 20) + 10))
        painter.setPen(QColor("#ffffff"))
        painter.drawText(6, 14, f"{low:.1f} à {high:.1f} mm (bas = positif)")
        painter.drawLine(QPointF(self.cursor * step, 0), QPointF(self.cursor * step, self.height()))


class RangeBar(QWidget):
    """The whole video as a bar, with a handle at the start and one at the end of the clip."""
    moved = Signal(int, int, int)  # first, last (excluded), frame to show

    def __init__(self):
        super().__init__()
        self.count, self.first, self.last, self.held = 1, 0, 1, None
        self.setMinimumHeight(30)
        self.setToolTip("Glissez les deux poignées : début et fin de l'extrait")

    def set(self, count, first, last):
        self.count, self.first, self.last = max(count, 1), first, last
        self.update()

    def _x(self, frame):
        return 8 + frame / self.count * (self.width() - 16)

    def paintEvent(self, _):
        painter = QPainter(self)
        a, b = self._x(self.first), self._x(self.last)
        painter.fillRect(QRectF(8, 11, self.width() - 16, 8), QColor("#505050"))
        painter.fillRect(QRectF(a, 11, b - a, 8), QColor("#40a0ff"))
        for x in (a, b):
            painter.fillRect(QRectF(x - 5, 3, 10, 24), QColor("#ffffff"))
            painter.setPen(QPen(QColor("#202020"), 1))
            painter.drawRect(QRectF(x - 5, 3, 10, 24))

    def mousePressEvent(self, event):
        x = event.position().x()
        a, b = abs(x - self._x(self.first)), abs(x - self._x(self.last))
        self.held = "first" if a < b or (a == b and x < self._x(self.first)) else "last"
        self.mouseMoveEvent(event)

    def mouseMoveEvent(self, event):
        if self.held is None:
            return
        frame = round((event.position().x() - 8) / max(self.width() - 16, 1) * self.count)
        if self.held == "first":
            self.first = min(max(frame, 0), self.last - 1)
        else:
            self.last = max(min(frame, self.count), self.first + 1)
        self.update()
        self.moved.emit(self.first, self.last, self.first if self.held == "first" else self.last - 1)

    def mouseReleaseEvent(self, _):
        self.held = None


class Trajectory(QWidget):
    """Path of the selected marker: lateral (right) against vertical (down), same scale."""

    def __init__(self):
        super().__init__()
        self.points, self.cursor = None, 0
        self.setMinimumSize(180, 140)

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#181818"))
        if self.points is None:
            return
        good = np.isfinite(self.points).all(axis=1)
        if not good.any():
            return
        low, high = self.points[good].min(axis=0), self.points[good].max(axis=0)
        scale = (min(self.width(), self.height()) - 30) / max(*(high - low), 1e-6)
        view = np.array((self.width() / 2, self.height() / 2)) + (self.points - (low + high) / 2) * scale
        painter.setPen(QPen(QColor("#40ff40"), 1))
        for k in range(1, len(view)):
            if good[k] and good[k - 1]:
                painter.drawLine(QPointF(*view[k - 1]), QPointF(*view[k]))
        painter.setPen(QColor("#ffffff"))
        painter.drawText(6, 14, f"latéral {high[0] - low[0]:.0f} × vertical {high[1] - low[1]:.0f} mm")
        if good[self.cursor]:
            painter.drawEllipse(QPointF(*view[self.cursor]), 3, 3)


def missing(tool):
    """What an optional tool still needs: it must not look usable before."""
    if tool == "Sports2D":  # a program of its own, often in another environment
        return [] if shutil.which("sports2d") else ["sports2d"]
    return [m for m in ("torch", "tapnet") if importlib.util.find_spec(m) is None]


class Worker(QThread):
    done = Signal(object, str)

    def __init__(self, function, *arguments):
        super().__init__()
        self.function, self.arguments = function, arguments

    def run(self):
        try:
            self.done.emit(self.function(*self.arguments), "")
        except Exception as error:  # shown to the user, never hidden
            self.done.emit(None, f"{type(error).__name__}: {error}")


class QueueWorker(Worker):
    progress = Signal(int, str)

    def __init__(self, tests, out):
        super().__init__(lambda: batch.run_all(tests, out, self.progress.emit, lambda: self.stop))
        self.stop = False


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Suivi de mouvement — AnatomyProject")
        self.project, self.count, self.fps, self.result = None, 0, 0.0, None
        self.first, self.last = 0, 0  # the part of the video being worked on
        self.capture, self.pending, self.scale_clicks, self.segment_start = None, [], None, None
        self.pose = None
        self.external, self.tapir = [], None
        self.pose_model, self.relief_path = "", ""
        self.queue = []  # tests waiting, on any video
        self.view, self.plot, self.trajectory = VideoView(), Plot(), Trajectory()
        self.view.clicked.connect(self.on_click)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.valueChanged.connect(self.show_frame)
        self.bar, self.range_text = RangeBar(), QLabel()
        self.bar.moved.connect(self.move_range)
        self.clips = QListWidget()
        self.clips.setMaximumHeight(110)
        self.clips.itemClicked.connect(lambda _: self.open_clip())
        self.clip_name, self.clip_subject, self.clip_detail = QLineEdit(), QLineEdit(), QLineEdit()
        self.clip_name.setPlaceholderText("Nom de l'extrait (obligatoire)")
        self.clip_subject.setPlaceholderText("Sujet : nom de code, ex. S01")
        self.clip_subject.setToolTip("Un code, jamais le vrai nom de la personne")
        self.clip_detail.setPlaceholderText("Détail (geste, tenue, prise…)")
        self.tracks = QListWidget()
        self.tracks.currentRowChanged.connect(lambda _: self.refresh())
        self.role = QComboBox()
        self.role.addItems(["point", "reference", "region"])
        self.dark = QCheckBox("Marque sombre (grain, tatouage, pastille)")
        self.camera = QComboBox()
        for label, value in (("Caméra : automatique", "auto"), ("Caméra fixe (sur pied)", "fixe"),
                             ("Caméra en mouvement (à la main)", "mobile")):
            self.camera.addItem(label, value)
        self.camera.setToolTip("Fixe : rien n'est compensé, le bruit du décor n'entre pas dans les mesures.\n"
                               "Automatique : cherche dans le décor si l'appareil a bougé.")
        self.camera.currentIndexChanged.connect(self.set_camera)
        self.info = QLabel("Ouvrez une vidéo.")
        self.info.setWordWrap(True)
        self.report = QPlainTextEdit()
        self.report.setReadOnly(True)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.advance)
        side = QVBoxLayout()
        for label, slot in (("Ouvrir une vidéo", self.open_video), ("Ouvrir un projet", self.open_project),
                            ("Enregistrer le projet", self.save_project)):
            side.addWidget(self.button(label, slot))
        side.addWidget(QLabel("Extraits de la vidéo"))
        side.addWidget(self.clips)
        for widget in (self.clip_name, self.clip_subject, self.clip_detail):
            side.addWidget(widget)
        for label, slot in (("Début ici", self.start_here), ("Fin ici", self.end_here),
                            ("Ajouter l'extrait", self.add_clip), ("Modifier l'extrait choisi", self.change_clip),
                            ("Supprimer l'extrait", self.remove_clip), ("Toute la vidéo", self.whole_video)):
            side.addWidget(self.button(label, slot))
        side.addWidget(QLabel("Repères"))
        side.addWidget(self.role)
        side.addWidget(self.dark)
        for label, slot in (("Ajouter un repère", self.add_track), ("Supprimer", self.remove_track),
                            ("Fermer la zone", self.close_region), ("Définir l'échelle", self.start_scale),
                            ("Début de segment", self.mark_start), ("Fin de segment", self.mark_end),
                            ("Effacer les segments", self.clear_segments)):
            side.addWidget(self.button(label, slot))
        side.addWidget(self.tracks)
        side.addWidget(self.camera)
        self.marks = QCheckBox("Repère sur les 3 références")
        self.marks.clicked.connect(self.set_frame)
        side.addWidget(self.marks)
        side.addWidget(self.button("Images/s réelles", self.set_fps))
        for label, slot in (("Détecter la pose (modèle .task)", self.detect_pose),
                            ("Proposer les repères ici", self.suggest), ("Segments stables (pose)", self.auto_segments)):
            side.addWidget(self.button(label, slot))
        self.use_tapir = QCheckBox("Suivre avec TAPIR (modèle .pt)")
        self.use_tapir.clicked.connect(self.choose_tapir)
        side.addWidget(self.use_tapir)
        self.sports_button = self.button("Lancer Sports2D (angles)", self.sports2d)
        side.addWidget(self.sports_button)
        for widget, tool in ((self.use_tapir, "TAPIR"), (self.sports_button, "Sports2D")):
            absent = missing(tool)
            if absent:
                widget.setEnabled(False)
                widget.setText(f"{tool} : pas installé")
                widget.setToolTip("Manque : " + ", ".join(absent) + " (voir README.md)")
        for label, slot in (("Importer .mot / .trc", self.import_motion),
                            ("Importer la courbure (.npz)", self.import_relief)):
            side.addWidget(self.button(label, slot))
        self.track_button = self.button("Suivre", self.track)
        side.addWidget(self.track_button)
        side.addWidget(QLabel("Moteurs d'analyse"))
        self.engine_boxes = {}
        for name, function in engines.ENGINES.items():
            box = QCheckBox(name)
            box.setToolTip(function.__doc__.strip())
            box.setChecked(name in ("ballottement", "rebond"))
            self.engine_boxes[name] = box
            side.addWidget(box)
        for label, slot in (("Analyser", self.analyse), ("Exporter JSON + CSV", self.export),
                            ("Exporter l'image (Baker)", self.export_frame), ("Lecture / pause", self.play)):
            side.addWidget(self.button(label, slot))
        side.addWidget(QLabel("File de tests (même vidéo ou non)"))
        self.queue_list = QListWidget()
        self.queue_list.setMaximumHeight(130)
        side.addWidget(self.queue_list)
        for label, slot in (("Ajouter à la file", self.queue_current), ("Ajouter tous les extraits", self.queue_clips),
                            ("Ajouter d'autres projets", self.queue_projects), ("Retirer de la file", self.unqueue),
                            ("Lancer la file", self.run_queue)):
            side.addWidget(self.button(label, slot))
        side.addWidget(self.info)
        main = QVBoxLayout()
        main.addWidget(self.view, 5)
        main.addWidget(self.slider)
        main.addWidget(self.bar)
        main.addWidget(self.range_text)
        self.stop_button = self.button("Arrêter la file après ce test", self.stop_queue)
        self.stop_button.hide()
        main.addWidget(self.stop_button)
        curves = QHBoxLayout()
        curves.addWidget(self.plot, 3)
        curves.addWidget(self.trajectory, 1)
        main.addLayout(curves, 1)
        main.addWidget(self.report, 1)
        layout = QHBoxLayout()
        layout.addLayout(main, 4)
        panel = self.panel = QWidget()
        panel.setLayout(side)
        scroll = QScrollArea()
        scroll.setWidget(panel)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setMinimumWidth(panel.sizeHint().width() + scroll.verticalScrollBar().sizeHint().width() + 4)
        layout.addWidget(scroll, 1)
        central = QWidget()
        central.setLayout(layout)
        self.setCentralWidget(central)

    def start(self, worker):
        """Run a background job; the project cannot change until it has finished."""
        self.panel.setEnabled(False)
        self.view.setEnabled(False)
        worker.done.connect(self.release)
        worker.start()

    def release(self, *_):
        self.panel.setEnabled(True)
        self.view.setEnabled(True)

    def button(self, label, slot):
        button = QPushButton(label)
        button.clicked.connect(slot)
        return button

    def fail(self, message):
        QMessageBox.warning(self, "Suivi de mouvement", message)

    def current(self):
        row = self.tracks.currentRow()
        return self.project.tracks[row] if self.project and 0 <= row < len(self.project.tracks) else None

    def load(self, project):
        count, fps = engine.video_info(project.video)
        self.project, self.count, self.fps, self.result = project, count, fps, None
        self.pose, self.external, self.relief = None, [], None
        self.pose_model = self.relief_path = ""
        self.marks.setChecked(project.frame == "marques")
        self.camera.setCurrentIndex(self.camera.findData(project.camera))
        self.fps = project.fps or fps
        if self.capture:
            self.capture.release()
        self.capture = cv2.VideoCapture(project.video)
        self.slider.setMaximum(count - 1)
        self.slider.setValue(0)
        for box in (self.clip_name, self.clip_subject, self.clip_detail):
            box.clear()
        self.fill_list()
        self.fill_clips()
        self.set_range(0, count)
        self.show_frame(0)
        self.info.setText(f"{count} images, {self.fps:.2f} images/s. Choisissez un extrait si besoin, puis ajoutez un repère de référence.")

    def open_video(self):
        path, _ = QFileDialog.getOpenFileName(self, "Vidéo", "", "Vidéos (*.mp4 *.mov *.avi *.mkv)")
        if path:
            try:
                self.load(engine.Project(path))
            except ValueError as error:
                self.fail(str(error))

    def open_project(self):
        path, _ = QFileDialog.getOpenFileName(self, "Projet", "", "Projet (*.json)")
        if path:
            try:
                self.load(engine.Project.load(path))
            except (ValueError, OSError, KeyError, TypeError) as error:
                self.fail(str(error))

    def save_project(self):
        if not self.project:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Projet", "projet.json", "Projet (*.json)")
        if path:
            self.project.save(path)

    def set_range(self, first, last):
        """Work on [first, last) only; what was computed on another range is dropped."""
        if (first, last) != (self.first, self.last):
            self.result = self.pose = None
        self.first, self.last = first, last
        self.bar.set(self.count, first, last)
        self.range_text.setText(f"De {first / self.fps:.2f} s à {last / self.fps:.2f} s, soit "
                                f"{(last - first) / self.fps:.2f} s ({last - first} images)")

    def move_range(self, first, last, shown):
        if self.project:
            self.set_range(first, last)
            self.slider.setValue(shown)
            self.refresh()

    def start_here(self):
        k = self.slider.value()
        self.move_range(k, self.last if self.last > k else self.count, k)

    def end_here(self):
        k = self.slider.value()
        self.move_range(self.first if self.first <= k else 0, k + 1, k)

    def whole_video(self):
        if self.project:
            self.clips.setCurrentRow(-1)
            self.move_range(0, self.count, self.slider.value())

    def chosen_clip(self):
        row = self.clips.currentRow()
        return row if self.project and 0 <= row < len(self.project.clips) else None

    def active_clip(self):
        """The saved clip whose range is being worked on, or None."""
        row = self.chosen_clip()
        clip = None if row is None else self.project.clips[row]
        return clip if clip and (clip.first, clip.last) == (self.first, self.last) else None

    def fill_clips(self, row=-1):
        self.clips.clear()
        for c in self.project.clips:
            self.clips.addItem(f"{c.name}{' [' + c.subject + ']' if c.subject else ''} — "
                               f"{c.first / self.fps:.1f} à {c.last / self.fps:.1f} s")
            self.clips.item(self.clips.count() - 1).setToolTip(c.detail)
        self.clips.setCurrentRow(row)

    def open_clip(self):
        row = self.chosen_clip()
        if row is not None:
            clip = self.project.clips[row]
            if clip.last > self.count:
                return self.fail(f"{clip.name} dépasse la fin de la vidéo.")
            for box, text in zip((self.clip_name, self.clip_subject, self.clip_detail), (clip.name, clip.subject, clip.detail)):
                box.setText(text)
            self.move_range(clip.first, clip.last, clip.first)

    def read_clip(self, row=None):
        clip = engine.Clip(self.clip_name.text(), self.first, self.last, self.clip_subject.text(), self.clip_detail.text())
        if clip.name in [c.name for i, c in enumerate(self.project.clips) if i != row]:
            raise ValueError("Un autre extrait porte déjà ce nom")
        return clip

    def add_clip(self):
        if self.project:
            try:
                self.project.clips.append(self.read_clip())
            except ValueError as error:
                return self.fail(str(error))
            self.fill_clips(len(self.project.clips) - 1)
            self.info.setText("Extrait ajouté. « Enregistrer le projet » le garde sur le disque.")

    def change_clip(self):
        row = self.chosen_clip()
        if row is None:
            return self.fail("Choisissez d'abord un extrait dans la liste.")
        try:
            self.project.clips[row] = self.read_clip(row)
        except ValueError as error:
            return self.fail(str(error))
        self.fill_clips(row)

    def remove_clip(self):
        row = self.chosen_clip()
        if row is not None:
            del self.project.clips[row]
            self.fill_clips()

    def fill_list(self):
        row = self.tracks.currentRow()
        self.tracks.clear()
        for track in self.project.tracks:
            self.tracks.addItem(f"{track.name} [{track.role}] — {len(track.seeds)} placement(s)")
        self.tracks.setCurrentRow(max(0, min(row, self.tracks.count() - 1)))

    def add_track(self):
        if not self.project:
            return
        name, ok = QInputDialog.getText(self, "Repère", "Nom (nombril, fesse_g, thorax…)")
        name = name.strip()
        if ok and name and name not in [t.name for t in self.project.tracks]:
            self.project.tracks.append(engine.Track(name, self.role.currentText(), {}, self.dark.isChecked()))
            self.fill_list()
            self.tracks.setCurrentRow(len(self.project.tracks) - 1)
            self.info.setText("Zone : cliquez ses coins puis « Fermer la zone »." if self.role.currentText() == "region"
                              else "Cliquez le point sur l'image. Recliquez sur une autre image pour corriger.")

    def remove_track(self):
        if self.current():
            del self.project.tracks[self.tracks.currentRow()]
            self.result = None
            self.fill_list()
            self.refresh()

    def on_click(self, x, y, right):
        if self.scale_clicks is not None:
            self.scale_clicks.append((x, y))
            if len(self.scale_clicks) == 2:
                self.finish_scale()
            return
        track = self.current()
        if not track:
            return
        frame = self.slider.value()
        if right:
            track.seeds.pop(frame, None)
        elif track.role == "region":
            self.pending.append([x, y])
        else:
            track.seeds[frame] = [x, y]
        self.result = None
        self.fill_list()
        self.refresh()

    def close_region(self):
        track = self.current()
        if track and track.role == "region" and len(self.pending) >= 3:
            track.seeds = {self.slider.value(): self.pending}
            self.pending = []
            self.fill_list()
            self.refresh()

    def start_scale(self):
        if self.project:
            self.scale_clicks = []
            self.info.setText("Cliquez les deux extrémités d'une longueur connue (règle).")

    def finish_scale(self):
        a, b = np.array(self.scale_clicks)
        self.scale_clicks = None
        length, ok = QInputDialog.getDouble(self, "Échelle", "Longueur réelle (mm)", 500, 1, 10000, 1)
        if not ok or np.linalg.norm(b - a) < 2:
            return
        source, ok = QInputDialog.getItem(self, "Échelle", "Origine de cette longueur", ["mesuree", "estimee"], 0, False)
        if ok:
            self.project.mm_per_px, self.project.scale_source = float(length / np.linalg.norm(b - a)), source
            self.info.setText(f"Échelle : {self.project.mm_per_px:.3f} mm/px ({source}).")

    def mark_start(self):
        self.segment_start = self.slider.value()

    def mark_end(self):
        if self.project and self.segment_start is not None and self.slider.value() > self.segment_start:
            self.project.segments.append([self.segment_start, self.slider.value() + 1])
            self.segment_start = None
            self.info.setText(f"Segments analysés : {self.project.segments}")

    def clear_segments(self):
        if self.project:
            self.project.segments = []
            self.info.setText("Toute la vidéo sera analysée.")

    def show_frame(self, k):
        if not self.capture:
            return
        self.capture.set(cv2.CAP_PROP_POS_FRAMES, k)
        ok, image = self.capture.read()
        if not ok:
            self.info.setText(f"Image {k} illisible.")
            return
        rgb = np.ascontiguousarray(image[:, :, ::-1])
        self.view.image = QImage(rgb.data, rgb.shape[1], rgb.shape[0], rgb.strides[0], QImage.Format_RGB888).copy()
        self.pending = []
        self.refresh()

    def refresh(self):
        if not self.project:
            return
        k, overlay = self.slider.value(), []
        here = k - self.first if self.result and self.first <= k < self.first + self.result["count"] else None
        for i, track in enumerate(self.project.tracks):
            color = COLORS[i % len(COLORS)]
            tracked = self.result["tracks"].get(track.name) if here is not None else None
            if tracked and np.isfinite(tracked["position"][here]).all():
                overlay.append((track.name, color, [tracked["position"][here]], False))
            elif k in track.seeds:
                seed = track.seeds[k]
                overlay.append((track.name, color, seed if track.role == "region" else [seed], True))
        if self.pending:
            overlay.append(("zone", "#ffffff", self.pending, False))
        self.view.overlay = overlay
        self.view.update()
        cursor = min(max(k - self.first, 0), self.result["count"] - 1) if self.result else 0
        self.plot.values, self.plot.cursor = None, cursor
        self.trajectory.points, self.trajectory.cursor = None, cursor
        track = self.current()
        if self.result and track and self.project.mm_per_px > 0:
            try:
                self.plot.values = analysis.relative_motion(self.result, self.project.mm_per_px)[1].get(track.name)
                if self.plot.values is not None:
                    lateral = analysis.relative_motion(self.result, self.project.mm_per_px, "lateral")[1][track.name]
                    self.trajectory.points = np.stack((lateral, self.plot.values), axis=1)
            except ValueError:
                pass
        self.plot.update()
        self.trajectory.update()

    def track(self):
        if not self.project or not self.project.tracks:
            return
        try:
            part = self.project.part(self.first, self.last)
        except ValueError as error:
            return self.fail(str(error))
        self.info.setText("Suivi en cours…")
        first, last, fps, pose, camera = self.first, self.last, self.fps, self.pose, None
        tapir = self.tapir if self.use_tapir.isChecked() else None

        def job():
            frames, _, times = engine.load_video(part.video, first=first, last=last, with_times=True)
            return engine.run(part, frames, fps, camera, pose, tapir, times)

        self.worker = Worker(job)
        self.worker.done.connect(self.tracked)
        self.start(self.worker)

    def tracked(self, result, error):
        if error:
            self.info.setText("")
            return self.fail(error)
        self.result = result
        lost = {n: int(np.isnan(t["position"][:, 0]).sum()) for n, t in result["tracks"].items()}
        timing = cadence.report(result)
        self.info.setText(f"{timing['images_par_s']} images/s : fréquences jusqu'à {timing['frequence_max_conseillee_Hz']} Hz conseillées. "
                          + (f"Attention, {timing['attention']}. " if "attention" in timing else "")
                          + engines.camera(self.project, result, None)["verdict"].capitalize() + ". "
                          + f"Images sans position : {lost}. Vérifiez à l'image, puis corrigez en recliquant.")
        self.attach_relief()
        self.refresh()

    def set_frame(self, checked):
        if self.project:
            self.project.frame, self.result = "marques" if checked else "pose", None
            self.refresh()

    def set_camera(self):
        if self.project and self.project.camera != self.camera.currentData():
            self.project.camera, self.result = self.camera.currentData(), None
            self.refresh()

    def set_fps(self):
        if not self.project:
            return
        value, ok = QInputDialog.getDouble(self, "Cadence", "Images par seconde à la prise de vue",
                                           self.fps, 1, 1000, 3)
        if ok:
            self.fps = self.project.fps = value
            self.pose, self.result = None, None
            self.set_range(self.first, self.last)
            self.fill_clips(self.clips.currentRow())
            self.info.setText(f"{value:.2f} images/s. Relancez la pose et le suivi.")
            self.refresh()

    def choose_tapir(self, checked):
        if not checked:
            return
        self.tapir, _ = QFileDialog.getOpenFileName(self, "Modèle BootsTAPIR (PyTorch)", "", "Modèle (*.pt)")
        if not self.tapir:
            self.use_tapir.setChecked(False)

    def sports2d(self):
        if not self.project:
            return
        folder = QFileDialog.getExistingDirectory(self, "Dossier des résultats Sports2D (hors du dépôt)")
        if not folder:
            return
        self.info.setText("Sports2D en cours…")
        self.sports_worker = Worker(external.run_sports2d, self.project.video, folder)
        self.sports_worker.done.connect(self.sports_done)
        self.start(self.sports_worker)

    def sports_done(self, files, error):
        if error:
            self.info.setText("")
            return self.fail(error)
        self.add_motion(files)

    def import_motion(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Sports2D ou OpenCap", "", "Mouvement (*.mot *.trc *.sto)")
        if files:
            self.add_motion(files)

    def add_motion(self, files):
        try:
            self.external += external.load(files)
        except (ValueError, OSError, IndexError) as problem:
            return self.fail(str(problem))
        self.info.setText("Ajouté à l'export : " + ", ".join(block["file"] for block in self.external))

    def import_relief(self):
        if not self.project:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Analyse « Courbure » de l'atelier, même vidéo", "", "Données brutes (*.npz)")
        if path:
            try:
                self.relief, self.relief_path = relief.load(path), path
            except (ValueError, OSError) as problem:
                return self.fail(str(problem))
            self.info.setText("Courbure chargée ; elle sera lue sur chaque repère suivi.")
            self.attach_relief()

    def attach_relief(self):
        if self.relief and self.result:
            try:
                relief.attach(self.result, self.relief)
            except ValueError as problem:
                self.fail(str(problem))

    def detect_pose(self):
        if not self.project:
            return
        model = os.environ.get("MOTION_POSE_MODEL", "")
        if not Path(model).is_file():
            model, _ = QFileDialog.getOpenFileName(self, "Modèle de pose MediaPipe", "", "Modèle (*.task)")
        if not model:
            return
        from .pose import detect
        self.pose_model = model
        self.info.setText("Détection de la pose…")
        self.worker = Worker(detect, self.project.video, model, self.fps, self.first, self.last)
        self.worker.done.connect(self.posed)
        self.start(self.worker)

    def posed(self, pose, error):
        if error:
            self.info.setText("")
            return self.fail(error)
        self.pose, self.result = pose, None
        if not self.project.mm_per_px > 0:
            from .pose import estimated_scale
            try:
                self.project.mm_per_px, self.project.scale_source = estimated_scale(pose), "estimee"
            except ValueError as problem:
                return self.fail(str(problem))
        found = sum(p is not None for p in pose["landmarks_px"])
        self.info.setText(f"Pose sur {found}/{len(pose['landmarks_px'])} images. Relancez le suivi.")
        self.refresh()

    def suggest(self):
        if self.pose is None:
            return self.fail("Détectez d'abord la pose.")
        if not self.first <= self.slider.value() < self.last:
            return self.fail("Placez-vous sur une image de l'extrait.")
        try:
            proposed = body.suggest(self.pose, self.slider.value() - self.first)
        except ValueError as error:
            return self.fail(str(error))
        frame, known = self.slider.value(), {t.name: t for t in self.project.tracks}
        for name, (role, place) in proposed.items():
            if name not in known:
                self.project.tracks.append(engine.Track(name, role, {frame: place}))
        self.result = None
        self.fill_list()
        self.refresh()
        self.info.setText("Repères approximatifs : vérifiez chacun et recliquez ceux qui sont mal placés.")

    def auto_segments(self):
        if self.pose is None:
            return self.fail("Détectez d'abord la pose.")
        kept = [s for s in self.project.segments if s[1] <= self.first or s[0] >= self.last]
        found = [[a + self.first, b + self.first] for a, b in body.stable_segments(self.pose, self.fps)]
        self.project.segments = sorted(kept + found)
        self.info.setText(f"Segments face ou dos : {self.project.segments}")

    def chosen_engines(self):
        return [n for n, box in self.engine_boxes.items() if box.isChecked()]

    def settings(self):
        """What is ticked now, for a queued test."""
        return dict(engines=self.chosen_engines() or None, camera=self.camera.currentData(),
                    tapir=(self.tapir or "") if self.use_tapir.isChecked() else "")

    def enqueue(self, tests):
        """Add ready tests; those whose marks are missing are refused now rather than during the run."""
        refused = []
        for test in tests:
            try:
                first, last = (test.clip.first, test.clip.last) if test.clip else (0, engine.video_info(test.project.video)[0])
                if not test.project.tracks:
                    raise ValueError("aucun repère")
                test.project.part(first, last)
            except ValueError as error:
                refused.append(f"{test.name} : {error}")
                continue
            self.queue.append(test)
            self.queue_list.addItem(test.label())
            self.queue_list.item(len(self.queue) - 1).setToolTip(test.label())
        if refused:
            self.fail("Pas ajouté à la file :\n" + "\n".join(refused))
        self.info.setText(f"{len(self.queue)} test(s) dans la file.")

    def here(self):
        """Settings that only make sense for the video on screen."""
        return dict(self.settings(), pose_model=self.pose_model if self.pose else "",
                    curvature=self.relief_path if self.relief else "", external=list(self.external))

    def queue_current(self):
        if self.project:
            clip = self.active_clip()
            if clip is None and (self.first, self.last) != (0, self.count):
                clip = engine.Clip(self.clip_name.text().strip() or f"images {self.first} à {self.last - 1}", self.first, self.last)
            self.enqueue([batch.Test(copy.deepcopy(self.project), copy.deepcopy(clip), **self.here())])

    def queue_clips(self):
        if self.project:
            if not self.project.clips:
                return self.fail("Cette vidéo n'a pas encore d'extrait.")
            self.enqueue(batch.tests_of(copy.deepcopy(self.project), **dict(self.here(), pose_model=self.pose_model)))

    def queue_projects(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Projets à ajouter", "", "Projet (*.json)")
        for path in paths:
            try:
                self.enqueue(batch.tests_of(engine.Project.load(path), **dict(self.settings(), camera=""), pose_model=self.pose_model))
            except (ValueError, OSError, KeyError, TypeError) as error:
                self.fail(f"{Path(path).name} : {error}")

    def unqueue(self):
        row = self.queue_list.currentRow()
        if 0 <= row < len(self.queue):
            del self.queue[row]
            self.queue_list.takeItem(row)

    def run_queue(self, folder=None):
        if not self.queue:
            return self.fail("La file est vide.")
        folder = folder or QFileDialog.getExistingDirectory(self, "Dossier des résultats (hors du dépôt)")
        if not folder:
            return
        self.queue_folder = Path(folder) / time.strftime("tests_%Y%m%d_%H%M%S")
        try:
            self.queue_folder.mkdir()
        except OSError as error:
            return self.fail(str(error))
        self.worker = QueueWorker(list(self.queue), self.queue_folder)
        self.worker.progress.connect(self.queue_progress)
        self.worker.done.connect(self.queue_done)
        self.stop_button.show()
        self.start(self.worker)

    def queue_progress(self, i, state):
        self.queue_list.item(i).setText(f"[{state}] {self.queue[i].label()}")
        self.stop_button.setText(f"Test {i + 1} sur {len(self.queue)} : {state}. Arrêter la file après ce test")

    def stop_queue(self):
        self.worker.stop = True
        self.stop_button.setText("Arrêt demandé : le test en cours se termine")

    def queue_done(self, answer, error):
        self.stop_button.hide()
        if error:
            return self.fail(error)
        lines, failed = answer
        shown = ("test", "extrait", "repere", "frequence_Hz", "amortissement", "amplitude_mm", "articulation", "mm_pour_10_deg", "remarque")
        self.report.setPlainText("\n".join(["\t".join(shown)] + [
            "\t".join("" if line.get(k) is None else str(line[k]) for k in shown) for line in lines]))
        self.info.setText(f"File terminée, {failed} échec(s). Tableau : {self.queue_folder.name}/comparaison.csv")

    def report_data(self):
        chosen = self.chosen_engines()
        return engines.analyse(self.project.part(self.first, self.last), self.result, chosen or None, self.pose)

    def analyse(self):
        if not self.result:
            return self.fail("Lancez d'abord le suivi.")
        self.report.setPlainText(json.dumps(self.report_data(), indent=2, ensure_ascii=False))

    def export(self):
        if not self.result:
            return self.fail("Lancez d'abord le suivi.")
        clip = self.active_clip()
        name = "_".join(engine.file_name(t) for t in (clip.subject, clip.name) if t) if clip else "tracks"
        path, _ = QFileDialog.getSaveFileName(self, "Export", name + ".json", "JSON (*.json)")
        if not path:
            return
        if clip is None and (self.first, self.last) != (0, self.count):
            clip = engine.Clip("sans nom", self.first, self.last)
        data = export.payload(self.project.part(self.first, self.last), self.result, self.report_data(), self.pose,
                              self.external, clip)
        export.write_json(path, data)
        export.write_csv(Path(path).with_suffix(".csv"), data)
        self.info.setText(f"Exporté : {Path(path).name} et {Path(path).with_suffix('.csv').name}")

    def export_frame(self):
        if not self.capture:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Image", f"image_{self.slider.value():05d}.png", "PNG (*.png)")
        if path:
            self.view.image.save(path)

    def play(self):
        if self.timer.isActive():
            self.timer.stop()
        elif self.project:
            self.timer.start(int(1000 / self.fps))

    def advance(self):
        k = self.slider.value() + 1
        self.slider.setValue(k if self.first <= k < self.last else self.first)


def launch(project=None):
    app = QApplication.instance() or QApplication(sys.argv[:1])
    window = Window()
    if project:
        window.load(engine.Project.load(project))
    window.resize(1200, 900)
    window.show()
    return app.exec()
