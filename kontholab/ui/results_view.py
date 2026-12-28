"""The results: one card per run, one row per model, so the models can be compared by ear."""

import re
import shutil
import time
from pathlib import Path

import soundfile as sf
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QMessageBox, QProgressBar, QVBoxLayout, QWidget

from .. import audio, catalog, results
from . import widgets
from .widgets import button, duration, label

# What the similarity of two voices means. Measured with this same model on real LibriSpeech
# recordings: two clips of one person score 0.78 on average (95% are above 0.54), clips of two
# different people 0.10 (95% are below 0.36).
MATCH_LEVELS = ((0.7, "very close"), (0.54, "close"), (0.36, "partly alike"), (-1.0, "not alike"))


def _match_words(value: float) -> str:
    return next(words for least, words in MATCH_LEVELS if value >= least)


class ResultRow(QWidget):
    """One model's part of a run: waiting, working, finished or failed."""

    def __init__(self, run: results.Run, model: catalog.Model):
        super().__init__()
        self._run, self._model = run, model
        self._started = 0.0
        self._details = ""

        self._status = label(role="muted")
        top = QHBoxLayout()
        top.addWidget(label(model.name, "name"))
        top.addStretch(1)
        top.addWidget(self._status)
        self._bar = QProgressBar()
        self._bar.setTextVisible(False)
        self._clip = widgets.Clip()
        self._message = label(role="error", wrap=True)
        self._clip.problem.connect(self._show_message)
        self._figures = label(role="muted", wrap=True)
        self._save = button("Save as…", "link")
        self._save.clicked.connect(self._save_as)
        self._more = button("Details", "link")
        self._more.clicked.connect(self._show_details)
        bottom = QHBoxLayout()
        bottom.addWidget(self._figures, 1)
        bottom.addWidget(self._more)
        bottom.addWidget(self._save)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(6)
        layout.addLayout(top)
        layout.addWidget(self._bar)
        layout.addWidget(self._clip)
        layout.addWidget(self._message)
        layout.addLayout(bottom)
        self._show_only()
        self._status.setText("Waiting")

    def _show_only(self, *visible: QWidget) -> None:
        for widget in (self._bar, self._clip, self._message, self._figures, self._save, self._more):
            widget.setVisible(widget in visible)

    def _show_message(self, text: str) -> None:
        self._message.setText(text)
        self._message.setVisible(True)

    def loading(self) -> None:
        self._show_only(self._bar)
        self._bar.setRange(0, 0)
        self._status.setText("Loading the model…")

    def working(self, fraction: float) -> None:
        now = time.monotonic()
        if self._started == 0:
            self._started = now
            self._show_only(self._bar)
            self._bar.setRange(0, 1000)
        self._bar.setValue(int(fraction * 1000))
        text = f"Speaking… {fraction:.0%}"
        spent = now - self._started
        if fraction > 0.1 and spent > 4:
            text += f" · about {duration(max(1, round(spent * (1 - fraction) / fraction)))} left"
        self._status.setText(text)

    def finished(self, result: results.Result) -> None:
        self._show_only(self._clip, self._figures, self._save)
        self._clip.load(self._run.wav(result.model))
        ratio = result.work_seconds / max(result.audio_seconds, 0.1)
        device = "Apple GPU" if result.device == "mps" else "CPU"
        again = f" · {result.again} part{'s' * (result.again > 1)} spoken again" if result.again else ""
        self._figures.setText(
            f"Took {duration(result.work_seconds)} on the {device} ({ratio:.1f}× the clip's length) · "
            f"{result.peak_mb / 1000:.1f} GB memory{again}"
        )
        self._result = result
        self._show_scores()

    def show_match(self, value: float) -> None:
        self._result.match = value
        self._show_scores()

    def _show_scores(self) -> None:
        scores, notes = [], []
        if self._result.clear is not None:
            scores.append(f"Words {max(0.0, self._result.clear):.0%} right")
            notes.append(
                "Words: how many letters a speech recogniser heard as they are written.\n"
                "Of real people it hears about 94% in Bangla."
            )
        if self._result.match is not None:
            scores.append(f"Voice match {self._result.match:.2f}, {_match_words(self._result.match)}")
            notes.append(
                "Voice match: how alike a speaker recognition model finds this voice and yours.\n"
                "Two recordings of the same person usually score about 0.8, two different people about 0.1."
            )
        self._status.setText(" · ".join(scores))
        self._status.setToolTip("\n\n".join([*notes, "These are only a guide: your ears decide."]) if notes else "")

    def failed(self, message: str, details: str) -> None:
        self._details = details
        self._show_only(self._message, self._more)
        self._message.setText(message)
        self._status.setText("Failed")

    def cancelled(self) -> None:
        self._show_only()
        self._status.setText("Cancelled")

    def _show_details(self) -> None:
        box = QMessageBox(self.window())
        box.setText(f"{self._model.name} could not finish.")
        box.setInformativeText(self._message.text())
        box.setDetailedText(self._details)
        box.exec()

    def _save_as(self) -> None:
        words = " ".join(re.sub(r"[^\w\s\u0980-\u09ff]", "", self._run.text).split()[:5])
        suggestion = str(Path.home() / f"{self._model.name} - {words}.wav")
        target, _ = QFileDialog.getSaveFileName(self, "Save this clip", suggestion, "WAV (*.wav);;MP3 (*.mp3)")
        if not target:
            return
        source = self._run.wav(self._model.id)
        try:
            if target.lower().endswith(".mp3"):
                samples, rate = audio.read_audio(source)
                sf.write(target, samples, rate, format="MP3")
            else:
                shutil.copyfile(source, target)
        except (OSError, sf.LibsndfileError) as error:
            self._show_message(f"The clip could not be saved: {error}")


class RunCard(QWidget):
    removed = Signal(object)

    def __init__(self, run: results.Run, models: list[catalog.Model]):
        super().__init__()
        self.run = run
        self.rows = {model.id: ResultRow(run, model) for model in models}
        frame = widgets.card()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(frame)
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(1, 1, 1, 1)
        layout.setSpacing(0)

        text = label(run.text if len(run.text) <= 180 else run.text[:180].rstrip() + "…", wrap=True)
        text.setToolTip(run.text if len(run.text) > 180 else "")
        when = time.strftime("%d %b, %H:%M", time.localtime(run.created)).lstrip("0")
        words = QVBoxLayout()
        words.setSpacing(3)
        words.addWidget(text)
        speed = f" · {run.speed:g}× speed" if run.speed != 1 else ""
        words.addWidget(label(f"{run.voice} · {when}{speed}", "muted"))
        self._remove = widgets.IconButton("trash", "Delete these results")
        self._remove.clicked.connect(lambda: self.removed.emit(self))
        head = QHBoxLayout()
        head.setContentsMargins(14, 10, 8, 10)
        head.addLayout(words, 1)
        head.addWidget(self._remove)
        layout.addLayout(head)
        for row in self.rows.values():
            layout.addWidget(widgets.line())
            layout.addWidget(row)

    def set_busy(self, busy: bool) -> None:
        self._remove.setVisible(not busy)


class ResultsView(QWidget):
    def __init__(self):
        super().__init__()
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(12)
        self._empty = label(
            "Nothing yet. Every model you tick speaks the same text, so you can compare them here.",
            "muted",
            wrap=True,
        )
        self._layout.addWidget(self._empty)
        self._cards: list[RunCard] = []
        for run in reversed(results.load_recent()):
            card = self.add(run, [catalog.model(result.model) for result in run.results])
            for result in run.results:
                card.rows[result.model].finished(result)

    def add(self, run: results.Run, models: list[catalog.Model]) -> RunCard:
        """Put a new card on top."""
        card = RunCard(run, models)
        card.removed.connect(self._delete)
        self._cards.append(card)
        self._layout.insertWidget(0, card)
        self._empty.hide()
        return card

    def _delete(self, card: RunCard) -> None:
        widgets.Clip.stop_all()
        card.run.delete()
        self.discard(card)

    def discard(self, card: RunCard) -> None:
        self._cards.remove(card)
        self._layout.removeWidget(card)
        card.deleteLater()
        self._empty.setVisible(not self._cards)
