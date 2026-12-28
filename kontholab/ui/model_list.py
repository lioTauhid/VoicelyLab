"""The models: what each one is, whether it is downloaded, and whether to use it."""

import time

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QProgressBar, QVBoxLayout, QWidget

from .. import catalog, downloads, paths
from . import widgets
from .processes import Downloader
from .widgets import button, label


def _size(count: float) -> str:
    return f"{count / 1e9:.1f} GB" if count >= 1e9 else f"{count / 1e6:.0f} MB"


class ModelRow(QWidget):
    changed = Signal()

    def __init__(self, model: catalog.Model, downloader: Downloader):
        super().__init__()
        self.model = model
        self.ready = False
        self._downloader = downloader
        # Every model brings the small voice-match model along.
        self._files = model.files + catalog.files_of(catalog.SPEAKER_CHECK)
        self._speaks = True
        self._speed_start: tuple[float, float] | None = None

        self.tick = QCheckBox(model.name)
        self.tick.setStyleSheet("font-weight: 600;")
        self.tick.setChecked(True)
        self.tick.toggled.connect(lambda _: self.changed.emit())
        use = "" if model.commercial else ", not for commercial use"
        self._about = label(f"{model.language_note} · {model.licence}{use}", "muted", wrap=True)
        self._summary = label(model.summary, "muted", wrap=True)
        self._problem = label(role="error", wrap=True)
        self._problem.hide()
        self._bar = QProgressBar()
        self._bar.setTextVisible(False)
        self._bar.setRange(0, 1000)
        self._bar.hide()

        self._state = label(role="muted")
        self._action = button("")
        self._action.clicked.connect(self._act)

        top = QHBoxLayout()
        top.setSpacing(10)
        top.addWidget(self.tick)
        top.addWidget(self._about, 1)
        top.addWidget(self._state)
        top.addWidget(self._action)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 9, 12, 9)
        layout.setSpacing(3)
        layout.addLayout(top)
        layout.addWidget(self._summary)
        layout.addWidget(self._bar)
        layout.addWidget(self._problem)
        self.refresh()

    @property
    def usable(self) -> bool:
        return self.ready and self._speaks

    @property
    def chosen(self) -> bool:
        return self.usable and self.tick.isChecked()

    def set_language(self, language: str) -> None:
        self._speaks = self.model.speaks(language)
        self._language_name = catalog.LANGUAGES[language]
        self.refresh()

    def refresh(self) -> None:
        waiting_for = downloads.missing(self._files, paths.models_dir())
        state = self._downloader.state(self.model.id)
        self.ready = not waiting_for
        self.tick.setEnabled(self.usable)
        self._bar.setVisible(state == "downloading")
        if state:
            self._action.setText("Cancel")
            if state == "waiting":
                self._state.setText("Waiting for the other download")
        else:
            self._speed_start = None
            size = sum(f.size for f in waiting_for)
            self._action.setText(f"Download {_size(size)}")
            if self.ready:
                self._state.setText("" if self._speaks else f"Does not speak {self._language_name}")
            else:
                self._state.setText("")
        self._action.setVisible(bool(state) or not self.ready)
        self._state.setVisible(bool(self._state.text()))

    def show_progress(self, done: float, total: float) -> None:
        now = time.monotonic()
        if self._speed_start is None:
            self._speed_start = (now, done)
        started, already = self._speed_start
        self._bar.setValue(int(1000 * done / total))
        text = f"{_size(done)} of {_size(total)}"
        if now - started > 5 and done > already:
            left = (total - done) * (now - started) / (done - already)
            text += f" · about {widgets.duration(max(60, left)).split(' min ')[0]} min left" if left < 3600 else ""
        self._state.setText(text)
        self._state.show()

    def show_problem(self, message: str) -> None:
        self._problem.setText(message)
        self._problem.setVisible(bool(message))

    def _act(self) -> None:
        self.show_problem("")
        if self._downloader.state(self.model.id):
            self._downloader.cancel(self.model.id)
        else:
            self._downloader.start(self.model.id, self._files)


class ModelList(QWidget):
    changed = Signal()

    def __init__(self, downloader: Downloader):
        super().__init__()
        frame = widgets.card()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(frame)
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(1, 1, 1, 1)
        layout.setSpacing(0)
        self.rows = {model.id: ModelRow(model, downloader) for model in catalog.MODELS}
        for index, row in enumerate(self.rows.values()):
            if index:
                layout.addWidget(widgets.line())
            layout.addWidget(row, alignment=Qt.AlignmentFlag(0))
            row.changed.connect(self.changed)
        downloader.changed.connect(self._refresh)
        downloader.done.connect(self._refresh)
        downloader.progress.connect(self._show_progress)
        downloader.failed.connect(self._show_problem)

    def set_language(self, language: str) -> None:
        for row in self.rows.values():
            row.set_language(language)

    def _refresh(self, *_) -> None:
        for row in self.rows.values():
            row.refresh()
        self.changed.emit()

    def _show_progress(self, item: str, done: float, total: float) -> None:
        if item in self.rows:
            self.rows[item].show_progress(done, total)

    def _show_problem(self, item: str, message: str) -> None:
        if item in self.rows:
            self.rows[item].show_problem(message)
