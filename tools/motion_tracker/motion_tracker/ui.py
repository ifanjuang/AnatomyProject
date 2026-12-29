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
from PySide6.QtCore import QPointF, QRectF, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QImage, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QScrollArea,
                               QListWidget, QMainWindow, QMessageBox, QPlainTextEdit, QPushButton, QSlider,
                               QVBoxLayout, QWidget, QTabWidget)

from . import analysis, batch, body, cadence, engine, engines, export, external, relief, takes

COLORS = ("#ff4040", "#40ff40", "#40a0ff", "#ffe040", "#ff40ff", "#40ffff", "#ffa040", "#ffffff")


ROLES = {"point": "Point à mesurer", "reference": "Référence stable", "region": "Zone à mesurer"}


class VideoView(QWidget):
    clicked = Signal(float, float, bool)  # image x, y, right button

    def __init__(self):
        super().__init__()
        self.image, self.overlay = None, []
        self.setMinimumSize(440, 290)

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
            if len(view) == 1 and closed:
                painter.drawLine(view[0] + QPointF(-7, 0), view[0] + QPointF(7, 0))
                painter.drawLine(view[0] + QPointF(0, -7), view[0] + QPointF(0, 7))
            elif closed:
                painter.drawPolygon(QPolygonF(view))
            elif len(view) > 1:
                painter.drawPolyline(QPolygonF(view))
            if name:
                anchor = view[0] + QPointF(8, -6)
                bounds = painter.fontMetrics().boundingRect(name)
                anchor.setX(max(4, min(anchor.x(), self.width() - bounds.width() - 6)))
                anchor.setY(max(18, min(anchor.y(), self.height() - 6)))
                painter.fillRect(QRectF(bounds).translated(anchor).adjusted(-3, -2, 3, 2), QColor(0, 0, 0, 185))
                painter.drawText(anchor, name)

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
        self.file_fps = 0.0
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
        self.clip_name.setPlaceholderText("Ex. Marche lente · prise 1")
        self.clip_subject.setPlaceholderText("Sujet : nom de code, ex. S01")
        self.clip_subject.setToolTip("Un code, jamais le vrai nom de la personne")
        self.clip_detail.setPlaceholderText("Détail (geste, tenue, prise…)")
        self.tracks = QListWidget()
        self.tracks.currentRowChanged.connect(self.track_selected)
        self.role = QComboBox()
        for value, label in ROLES.items():
            self.role.addItem(label, value)
        self.series = QComboBox()
        self.series.addItems([*body.SERIES, *body.LIMBS])
        self.auto_frame = None
        self.replace_scale = False
        self.track_name = QLineEdit()
        self.track_name.setPlaceholderText("Nom libre, ex. épaule gauche")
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
        self.info.setTextFormat(Qt.PlainText)
        self.report = QPlainTextEdit()
        self.report.setReadOnly(True)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.advance)
        self.panel = QTabWidget()

        def page(title):
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            content = QWidget()
            layout = QVBoxLayout(content)
            layout.setAlignment(Qt.AlignTop)
            scroll.setWidget(content)
            self.panel.addTab(scroll, title)
            return layout

        def hint(text):
            label = QLabel(text)
            label.setWordWrap(True)
            return label

        side = page("Vidéo")
        for label, slot in (("Ouvrir une vidéo", self.open_video), ("Ouvrir un projet", self.open_project),
                            ("Enregistrer le projet", self.save_project)):
            side.addWidget(self.button(label, slot))
        side.addWidget(hint("Déplacez les deux poignées sous la vidéo pour choisir l’extrait."))
        side.addWidget(self.clips)
        for label, widget in (("Nom de l’extrait", self.clip_name), ("Code sujet (facultatif, ex. s03)", self.clip_subject),
                              ("Détail (facultatif)", self.clip_detail)):
            side.addWidget(QLabel(label))
            side.addWidget(widget)
        side.addWidget(hint("Avec le code seul, le nom est créé automatiquement."))
        for label, slot in (("Ajouter l'extrait", self.add_clip), ("Modifier l'extrait choisi", self.change_clip),
                            ("Supprimer l'extrait", self.remove_clip), ("Toute la vidéo", self.whole_video)):
            side.addWidget(self.button(label, slot))
        side.addWidget(self.camera)
        side.addWidget(hint("Cadence automatique. Corrigez-la uniquement si la vidéo est au ralenti et que vous connaissez la cadence de capture."))
        side.addWidget(self.button("Corriger la cadence du ralenti…", self.set_fps))
        self.reset_fps = self.button("Revenir à la cadence du fichier", lambda: self.apply_fps(0))
        side.addWidget(self.reset_fps)
        self.reset_fps.hide()
        side.addWidget(self.button("Passer aux repères →", lambda: self.panel.setCurrentIndex(1)))
        side = page("Repères")
        side.addWidget(hint("Choisissez une série sur une image nette. Vérifiez les positions proposées avant le suivi."))
        side.addWidget(self.series)
        side.addWidget(self.button("Détecter et placer la série", self.auto_place))
        self.tracks.setMinimumHeight(115)
        side.addWidget(self.tracks)
        side.addWidget(hint("Pour corriger, sélectionnez une ligne puis cliquez sur la vidéo. Pour une zone, cliquez ses coins puis fermez-la."))
        side.addWidget(self.button("Supprimer la sélection", self.remove_track))
        side.addWidget(self.button("Fermer la zone", self.close_region))
        side.addWidget(QLabel("Ajouter un repère personnalisé"))
        side.addWidget(self.role)
        side.addWidget(self.track_name)
        side.addWidget(self.dark)
        side.addWidget(self.button("Ajouter et placer à la main", self.add_track))
        side.addWidget(hint("La pose estime les mm par pixel. Pour mesurer plus précisément, utilisez une règle dans le plan du mouvement."))
        side.addWidget(self.button("Mesurer avec une règle…", self.start_scale))
        side.addWidget(self.button("Estimer avec la pose", self.auto_scale))
        self.marks = QCheckBox("Orienter les axes avec 3 références")
        self.marks.clicked.connect(self.set_frame)
        self.frame_hint = hint("")
        self.frame_hint.setTextFormat(Qt.PlainText)
        side.addWidget(self.marks)
        side.addWidget(self.frame_hint)
        self.update_frame_hint()
        side.addWidget(self.button("Suivre", self.track))
        side.addWidget(self.button("Détecter la pose seule", self.detect_pose))
        side = page("Analyse")
        side.addWidget(hint("Segments d’analyse de cet extrait. Sans segment, l’extrait entier est analysé. La pose cherche une orientation stable, pas un corps immobile."))
        self.segment_list = QListWidget()
        self.segment_list.setFixedHeight(85)
        self.segment_list.itemClicked.connect(lambda item: self.slider.setValue(item.data(Qt.UserRole)[0]))
        side.addWidget(self.segment_list)
        self.segment_view = QComboBox()
        self.segment_view.addItems(["Face et dos", "Face", "Dos", "Profil"])
        side.addWidget(self.segment_view)
        for label, slot in (("Détecter et remplacer les segments", self.auto_segments), ("Début de segment", self.mark_start),
                            ("Fin de segment", self.mark_end), ("Supprimer le segment sélectionné", self.remove_segment),
                            ("Effacer les segments de cet extrait", self.clear_segments)):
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
                            ("Exporter l'image (Baker)", self.export_frame)):
            side.addWidget(self.button(label, slot))
        side = page("File")
        self.queue_list = QListWidget()
        self.queue_list.setMaximumHeight(130)
        side.addWidget(self.queue_list)
        for label, slot in (("Ajouter à la file", self.queue_current), ("Ajouter tous les extraits", self.queue_clips),
                            ("Ajouter d'autres projets", self.queue_projects), ("Retirer de la file", self.unqueue),
                            ("Lancer la file", self.run_queue),
                            ("Bilan par sujet (dossier)", self.compare_takes)):
            side.addWidget(self.button(label, slot))
        self.panel.setMinimumWidth(330)
        main = QVBoxLayout()
        main.addWidget(self.view, 5)
        controls = QHBoxLayout()
        controls.addWidget(self.button("Lecture / pause", self.play))
        self.layers = {}
        for key, label in (("points", "Repères"), ("names", "Noms"), ("trail", "Traces"),
                           ("delta", "Déplacement"), ("pose", "Squelette")):
            box = QCheckBox(label)
            box.setChecked(key in ("points", "names"))
            box.toggled.connect(self.refresh)
            controls.addWidget(box)
            self.layers[key] = box
        self.layers["delta"].setToolTip("Écart latéral et vertical depuis la première mesure valide, relatif aux références.")
        main.addLayout(controls)
        main.addWidget(self.slider)
        main.addWidget(self.bar)
        main.addWidget(self.range_text)
        self.measurements = QLabel()
        self.measurements.setWordWrap(True)
        main.addWidget(self.measurements)
        main.addWidget(self.info)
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
        layout.addWidget(self.panel, 1)
        central = QWidget()
        central.setLayout(layout)
        self.setCentralWidget(central)

    def start(self, worker):
        """Run a background job; the project cannot change until it has finished."""
        self.panel.setEnabled(False)
        self.view.setEnabled(False)
        self.bar.setEnabled(False)
        worker.done.connect(self.release)
        worker.start()

    def release(self, *_):
        self.panel.setEnabled(True)
        self.view.setEnabled(True)
        self.bar.setEnabled(True)

    def button(self, label, slot):
        button = QPushButton(label)
        button.clicked.connect(slot)
        return button

    def fail(self, message):
        QMessageBox.warning(self, "Suivi de mouvement", message)

    def track_selected(self):
        self.pending = []
        self.refresh()

    def current(self):
        row = self.tracks.currentRow()
        return self.project.tracks[row] if self.project and 0 <= row < len(self.project.tracks) else None

    def load(self, project):
        count, fps = engine.video_info(project.video)
        self.pending, self.scale_clicks, self.auto_frame = [], None, None
        self.project, self.count, self.fps, self.result = project, count, fps, None
        self.pose, self.external, self.relief = None, [], None
        self.pose_model = self.relief_path = ""
        self.marks.setChecked(project.frame == "marques")
        self.camera.setCurrentIndex(self.camera.findData(project.camera))
        self.file_fps = fps
        self.fps = project.fps or fps
        self.report.clear()
        if self.capture:
            self.capture.release()
        self.capture = cv2.VideoCapture(project.video)
        self.capture.set(cv2.CAP_PROP_ORIENTATION_AUTO, 1)  # phone videos: some OpenCV builds leave them lying down
        self.slider.setMaximum(count - 1)
        self.slider.setValue(0)
        for box in (self.clip_name, self.clip_subject, self.clip_detail):
            box.clear()
        self.fill_clips()
        self.set_range(0, count)
        self.fill_list()
        self.show_frame(0)
        self.info.setText(f"{count} images, {self.fps:.2f} images/s. Choisissez un extrait puis ouvrez Repères → Détecter et placer la série.")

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
            self.report.clear()
        self.first, self.last = first, last
        self.segment_start = None
        self.show_segments()
        self.bar.set(self.count, first, last)
        self.range_text.setText(f"De {first / self.fps:.2f} s à {last / self.fps:.2f} s, soit "
                                f"{(last - first) / self.fps:.2f} s ({last - first} images)")

    def move_range(self, first, last, shown):
        if self.project:
            self.set_range(first, last)
            self.fill_list()
            self.slider.setValue(shown)
            self.refresh()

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
        code = self.clip_subject.text().strip()
        name = self.clip_name.text().strip()
        taken = {c.name for i, c in enumerate(self.project.clips) if i != row}
        if not name and code:
            name = code
            number = 2
            while name in taken:
                name = f"{code} ({number})"
                number += 1
        if not name:
            raise ValueError("Indiquez un nom d’extrait ou un code sujet, par exemple s03.")
        clip = engine.Clip(name, self.first, self.last, code, self.clip_detail.text())
        if clip.name in taken:
            raise ValueError(f"« {clip.name} » existe déjà. Modifiez l’extrait choisi ou changez son nom.")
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

    def update_frame_hint(self):
        refs = [t.name for t in self.project.tracks if t.role == "reference"] if self.project else []
        origin, left, right = (refs + ["à placer"] * 3)[:3]
        self.frame_hint.setText(f"Origine : {origin} · Axe vers le milieu de {left} et {right}" +
            ". Seules les trois premières références orientent les axes." if self.marks.isChecked() else
            "Une référence stable suffit. Les axes suivent la pose ou l’image. Avec trois marques, utilisez par exemple sternum puis côtes droite et gauche.")

    def fill_list(self):
        self.update_frame_hint()
        row = self.tracks.currentRow()
        self.tracks.clear()
        for track in self.project.tracks:
            placed = any(self.first <= k < self.last for k in track.seeds)
            self.tracks.addItem(f"{track.name} · {ROLES[track.role]}" + ("" if placed else " · à placer"))
        self.tracks.setCurrentRow(max(0, min(row, self.tracks.count() - 1)))

    def add_track(self):
        if not self.project:
            return
        name = self.track_name.text().strip()
        if not name:
            return self.fail("Donnez un nom au nouveau repère.")
        if any(t.name == name for t in self.project.tracks):
            return self.fail(f"« {name} » existe déjà. Sélectionnez-le pour corriger sa position.")
        role = self.role.currentData()
        self.project.tracks.append(engine.Track(name, role, {}, self.dark.isChecked()))
        self.track_name.clear()
        self.result = None
        self.fill_list()
        self.tracks.setCurrentRow(len(self.project.tracks) - 1)
        self.info.setText("Cliquez les coins puis « Fermer la zone »." if role == "region"
                          else f"Cliquez sur l’image pour placer {name}.")

    def remove_track(self):
        if self.current():
            del self.project.tracks[self.tracks.currentRow()]
            self.result = None
            self.fill_list()
            self.refresh()

    def on_click(self, x, y, right):
        if self.scale_clicks is not None:
            if right:
                self.scale_clicks = None
                self.info.setText("Mesure annulée.")
                self.refresh()
                return
            self.scale_clicks.append((x, y))
            if len(self.scale_clicks) == 2:
                self.finish_scale()
            self.refresh()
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
            track.seeds = {k: v for k, v in track.seeds.items() if not self.first <= k < self.last}
            track.seeds[self.slider.value()] = self.pending
            self.result = None
            self.pending = []
            self.fill_list()
            self.refresh()

    def auto_scale(self):
        if not self.project:
            return self.fail("Ouvrez une vidéo.")
        if self.pose is None:
            self.detect_pose(replace_scale=True)
        else:
            self.estimate(self.pose)
            self.refresh()

    def estimate(self, pose):
        from .pose import estimated_scale
        try:
            value = estimated_scale(pose)
        except ValueError:
            self.info.setText("Estimation impossible. Cadrez épaules et hanches ou mesurez avec une règle.")
            return False
        self.project.mm_per_px, self.project.scale_source = value, "estimee"
        self.report.clear()
        self.info.setText("Échelle estimée par la pose. Vérifiez avec une règle si possible.")
        return True

    def start_scale(self):
        if self.project:
            self.timer.stop()
            self.scale_clicks = []
            self.info.setText("Cliquez les deux extrémités de la règle sur la même image. Clic droit pour annuler.")

    def finish_scale(self):
        a, b = np.array(self.scale_clicks)
        self.scale_clicks = None
        length, ok = QInputDialog.getDouble(self, "Échelle", "Longueur réelle (mm)", 500, 1, 10000, 1)
        if not ok or np.linalg.norm(b - a) < 2:
            return
        self.project.mm_per_px = float(length / np.linalg.norm(b - a))
        self.project.scale_source = "mesuree"
        self.report.clear()
        self.info.setText("Échelle mesurée sur la règle.")

    def show_segments(self):
        self.segment_list.clear()
        if not self.project:
            return
        for start, stop in self.project.segments:
            a, b = max(start, self.first), min(stop, self.last)
            if a < b:
                self.segment_list.addItem(f"{a / self.fps:.2f} – {b / self.fps:.2f} s  ·  images {a} à {b-1}")
                self.segment_list.item(self.segment_list.count()-1).setData(Qt.UserRole, [a, b])

    def replace_segments(self, first, last, added):
        # Keep portions outside the edited interval, including across clip boundaries.
        kept = []
        for a, b in self.project.segments:
            if a < first:
                kept.append([a, min(first, b)])
            if b > last:
                kept.append([max(last, a), b])
        self.project.segments = sorted(kept + added)
        self.segment_start = None
        self.report.clear()
        self.show_segments()
        self.info.setText(f"{self.segment_list.count()} segment(s). Relancez l’analyse." if self.segment_list.count()
                          else "Aucun segment. L’analyse portera sur tout l’extrait.")

    def mark_start(self):
        if self.project and self.first <= self.slider.value() < self.last:
            self.segment_start = self.slider.value()
            self.info.setText(f"Début à l’image {self.segment_start}. Avancez puis cliquez sur Fin de segment.")

    def mark_end(self):
        if self.segment_start is None:
            return self.info.setText("Choisissez d’abord un début de segment.")
        a, b = self.segment_start, self.slider.value() + 1
        if not a + 1 < b <= self.last:
            return self.info.setText("Choisissez une image après le début, dans l’extrait.")
        if any(start < b and stop > a for start, stop in self.project.segments):
            return self.info.setText("Ce segment chevauche un autre segment. Supprimez-le ou changez les bornes.")
        self.replace_segments(a, b, [[a, b]])

    def remove_segment(self):
        item = self.segment_list.currentItem()
        if item is None:
            return self.info.setText("Sélectionnez un segment dans la liste.")
        a, b = item.data(Qt.UserRole)
        self.replace_segments(a, b, [])

    def clear_segments(self):
        if self.project:
            self.replace_segments(self.first, self.last, [])

    def show_frame(self, k):
        if not self.capture:
            return
        if self.scale_clicks:
            self.scale_clicks = []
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
        mode = "ralenti corrigé" if self.project.fps else "auto · fichier"
        fps = self.result["fps"] if self.result else self.fps
        if self.result and "times" in self.result:
            mode += " · variable"
        self.reset_fps.setVisible(bool(self.project.fps))
        scale = "en pixels · lancez la détection pour estimer les mm"
        if self.project.mm_per_px > 0:
            source = {"mesuree": "règle", "estimee": "estimation"}.get(self.project.scale_source, "projet")
            scale = f"{self.project.mm_per_px:.3f} mm/px ({source})"
        self.measurements.setText(f"Cadence {fps:.2f} images/s ({mode})    •    Échelle {scale}")
        k, overlay = self.slider.value(), []
        if self.scale_clicks:
            overlay.append(("Règle", "#ffffff", self.scale_clicks, True))
        enabled = {key for key, box in self.layers.items() if box.isChecked()}
        if "pose" in enabled and self.pose is not None and self.first <= k < self.last:
            joints = self.pose["landmarks_px"][k - self.first]
            if joints is not None:
                for indices in ((15, 13, 11, 12, 14, 16), (11, 23, 24, 12), (27, 25, 23), (28, 26, 24)):
                    line = [joints[i] for i in indices]
                    if np.isfinite(line).all():
                        overlay.append(("", "#59ddff", line, False))
        here = k - self.first if self.result and self.first <= k < self.first + self.result["count"] else None
        axes = None
        if here is not None and "delta" in enabled:
            try:
                axes = [analysis.relative_motion(self.result, self.project.mm_per_px or 1, axis)[1]
                        for axis in ("lateral", "vertical")]
            except ValueError:
                axes = None
        for i, track in enumerate(self.project.tracks):
            color = COLORS[i % len(COLORS)]
            tracked = self.result["tracks"].get(track.name) if here is not None else None
            name = track.name if "names" in enabled else ""
            if tracked and np.isfinite(tracked["position"][here]).all():
                if "trail" in enabled:
                    path = tracked["position"][max(0, here - 29):here + 1]
                    gaps = np.flatnonzero(~np.isfinite(path).all(axis=1))
                    if len(gaps):
                        path = path[gaps[-1] + 1:]
                    if len(path) > 1:
                        overlay.append(("", color, path, False))
                if axes and track.name in axes[0]:
                    x, y = (a[track.name] for a in axes)
                    valid = np.flatnonzero(np.isfinite(x) & np.isfinite(y))
                    if len(valid) and np.isfinite([x[here], y[here]]).all():
                        unit = {"mesuree": "mm", "estimee": "mm estimés"}.get(self.project.scale_source, "px")
                        name += f"  Δx {x[here]-x[valid[0]]:+.1f}  Δy {y[here]-y[valid[0]]:+.1f} {unit}"
                if "points" in enabled or name:
                    overlay.append((name, color, [tracked["position"][here]], "points" in enabled))
            elif k in track.seeds and ("points" in enabled or name):
                seed = track.seeds[k]
                points = seed if track.role == "region" else [seed]
                overlay.append((name, color, points if "points" in enabled else points[:1], "points" in enabled))
        if self.pending:
            overlay.append(("zone", "#ffffff", self.pending, len(self.pending) == 1))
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
            return self.fail("Dans Repères, détectez une série ou placez des points personnalisés.")
        if self.project.frame == "marques" and sum(t.role == "reference" for t in self.project.tracks) < 3:
            return self.fail("Ajoutez trois références stables ou décochez « Orienter les axes avec 3 références ».")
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
        self.update_frame_hint()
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
            self.apply_fps(value)

    def apply_fps(self, value):
        if self.project:
            self.project.fps = value
            self.fps = value or self.file_fps
            self.timer.stop()
            self.report.clear()
            self.pose, self.result = None, None
            self.set_range(self.first, self.last)
            self.fill_clips(self.clips.currentRow())
            self.info.setText(f"{self.fps:.2f} images/s. Relancez la pose et le suivi.")
            self.refresh()

    def choose_tapir(self, checked):
        if not checked:
            return
        default = Path(os.environ.get("LOCALAPPDATA", "")) / "AnatomyProject/models/bootstapir_checkpoint_v2.pt"
        if default.is_file() and default.is_absolute():
            self.tapir = str(default)
            self.info.setText("BootsTAPIR v2 sélectionné pour le prochain suivi des points.")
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

    def auto_place(self):
        if not self.project:
            return self.fail("Ouvrez une vidéo dans l’onglet Vidéo.")
        self.timer.stop()
        if not self.first <= self.slider.value() < self.last:
            self.slider.setValue(self.first)
        if self.pose is not None:
            return self.suggest()
        self.detect_pose(automatic=True)

    def detect_pose(self, *, automatic=False, replace_scale=False):
        if not self.project:
            return
        if importlib.util.find_spec("mediapipe") is None:
            return self.fail("MediaPipe manque. Utilisez run_generator_windows.ps1 ou placez les repères à la main.")
        model = self.pose_model or os.environ.get("MOTION_POSE_MODEL", "")
        if not Path(model).is_file():
            model, _ = QFileDialog.getOpenFileName(self, "Modèle de pose MediaPipe", "", "Modèle (*.task)")
        if not model:
            return
        from .pose import detect
        self.replace_scale = replace_scale
        self.auto_frame = self.slider.value() if automatic else None
        self.pose_model = model
        self.info.setText("Détection de la pose…")
        self.worker = Worker(detect, self.project.video, model, self.fps, self.first, self.last)
        self.worker.done.connect(self.posed)
        self.start(self.worker)

    def posed(self, pose, error):
        frame, self.auto_frame = self.auto_frame, None
        if error:
            self.info.setText("")
            return self.fail(error)
        self.pose, self.result = pose, None
        if self.replace_scale or self.project.scale_source == "estimee" or self.project.mm_per_px <= 0:
            self.estimate(pose)
        found = sum(p is not None for p in pose["landmarks_px"])
        self.info.setText(f"Pose sur {found}/{len(pose['landmarks_px'])} images. Relancez le suivi.")
        self.refresh()
        if frame is not None:
            self.slider.setValue(frame)
            self.suggest()

    def suggest(self):
        if self.pose is None:
            return self.fail("Détectez d'abord la pose.")
        if not self.first <= self.slider.value() < self.last:
            return self.fail("Placez-vous sur une image de l'extrait.")
        try:
            proposed = body.suggest_series(self.pose, self.slider.value() - self.first, self.series.currentText())
        except ValueError as error:
            return self.fail(str(error))
        frame, known = self.slider.value(), {t.name: t for t in self.project.tracks}
        added = []
        image = self.view.image
        for name, (role, place) in proposed.items():
            xy = np.asarray(place).reshape(-1, 2)
            if not (np.isfinite(xy).all() and (xy >= 0).all() and (xy < [image.width(), image.height()]).all()):
                continue
            if name not in known:
                known[name] = engine.Track(name, role)
                self.project.tracks.append(known[name])
            track = known[name]
            if track.role == role and not any(self.first <= k < self.last for k in track.seeds):
                track.seeds[frame] = place
                added.append(name)
        if added:
            self.result = None
            self.fill_list()
            self.refresh()
        self.info.setText(f"{len(added)} sur {len(proposed)} proposés ajoutés. Positions existantes conservées. "
                          "Vérifiez les points puis cliquez sur Suivre. Pour les zones hors champ, changez d’image.")

    def auto_segments(self):
        if self.pose is None:
            return self.fail("Détectez d'abord la pose.")
        views = (("face", "dos"), ("face",), ("dos",), ("profil",))[self.segment_view.currentIndex()]
        ranges = body.stable_segments(self.pose, self.fps, views)
        if not ranges:
            return self.info.setText("Aucune vue stable de 0,8 s. Segments conservés. Vérifiez le squelette et la vue choisie.")
        self.replace_segments(self.first, self.last, [[a + self.first, b + self.first] for a, b in ranges])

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

    def compare_takes(self):
        folder = QFileDialog.getExistingDirectory(self, "Dossier contenant les exports à comparer")
        if folder:
            try:
                lines, page = takes.report(folder)
            except (ValueError, KeyError, OSError) as error:
                return self.fail(str(error))
            self.info.setText(self.verdicts(lines) + f" Page : {page.name}, dans le dossier choisi.")
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(page)))

    @staticmethod
    def verdicts(lines):
        count = {v: sum(line["verdict"] == v for line in lines) for v in ("concordent", "désaccord", "non mesurable", "à compléter")}
        return "Bilan : " + ", ".join(f"{n} {v}" for v, n in count.items() if n) + "." if lines else "Bilan : rien à comparer."

    def queue_done(self, answer, error):
        self.stop_button.hide()
        if error:
            return self.fail(error)
        lines, failed = answer
        shown = ("test", "extrait", "repere", "frequence_Hz", "amortissement", "amplitude_mm", "articulation", "mm_pour_10_deg", "remarque")
        self.report.setPlainText("\n".join(["\t".join(shown)] + [
            "\t".join("" if line.get(k) is None else str(line[k]) for k in shown) for line in lines]))
        self.info.setText(f"File terminée, {failed} échec(s). Tableau : {self.queue_folder.name}/comparaison.csv")
        if failed < len(self.queue):
            try:
                self.info.setText(self.info.text() + " " + self.verdicts(takes.report(self.queue_folder)[0]))
            except (ValueError, KeyError, OSError):
                pass  # nothing was run: the table above already says why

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
