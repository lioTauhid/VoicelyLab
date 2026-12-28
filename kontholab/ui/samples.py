"""The samples: one card per text, one row per sample, so they can be compared by ear."""

import re
import shutil
import time
from pathlib import Path

import soundfile as sf
from PySide6.QtCore import QEasingCurve, QVariantAnimation, Signal
from PySide6.QtWidgets import QBoxLayout, QFileDialog, QFrame, QMessageBox, QWidget

from .. import audio, catalog, results
from . import theme, widgets
from .library import Library
from .processes import Job
from .widgets import (
    Badge,
    Button,
    Clip,
    Confirm,
    DropBox,
    IconButton,
    OneLine,
    Sound,
    column,
    duration,
    label,
    row,
    strip,
)

# What the similarity of two voices means. Measured with this same model on real LibriSpeech
# recordings: two clips of one person score 0.78 on average (95% are above 0.54), clips of two
# different people 0.10 (95% are below 0.36).
MATCH_LEVELS = ((0.7, "very close"), (0.54, "close"), (0.36, "partly alike"), (-1.0, "not alike"))
NARROW = 670  # below this width the scores of every sample stand under its name


def _match_words(value: float) -> str:
    return next(words for least, words in MATCH_LEVELS if value >= least)


class SampleRow(QWidget):
    """What one model made, or how far it is. The number comes first: people pick a sample, not a model."""

    retry = Signal(object)  # this row

    def __init__(self, run: results.Run, model: catalog.Model):
        super().__init__()
        self.model, self.result = model, None
        self.name = f"Sample {run.number(model.id)} ({model.name})"
        self.setAccessibleName(self.name)
        self._run = run
        self._started = 0.0
        self._details = ""
        self._narrow = False

        self.badge = Badge("check", "Closest voice")
        self.status = label(role="caption")
        self._top = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        self._top.setSpacing(2)
        title = row(label(f"Sample {run.number(model.id)}", "name"), label(f"({model.name})", tone="muted"), gap=5)
        title.addSpacing(5)
        title.addWidget(self.badge)
        title.addStretch(1)
        self._top.addLayout(title)
        self._top.addWidget(self.status)
        self._bar = widgets.progress_bar(self.name)
        self.clip = Clip(self.name, 44, quiet=True)
        self.clip.problem.connect(self._show_message)
        self.save = Button("Save as…", icon="save")
        self.save.setAccessibleName(f"Save as… {self.name}")
        self.save.clicked.connect(self._save_as)
        self.message = label(wrap=True)
        self.details = Button("Details", "link")
        self.details.clicked.connect(self._show_details)
        self.again = Button("Try again", icon="again")
        self.again.setAccessibleName(f"Try again, {self.name}")
        self.again.clicked.connect(lambda: self.retry.emit(self))

        self._layout = column(self, (16, 14, 16, 14), 8)
        self._layout.addLayout(self._top)
        self._layout.addWidget(self._bar)
        self._sound = strip((self.clip, 1), self.save)
        self._trouble = strip((self.message, 1), self.details, self.again)
        self._layout.addWidget(self._sound)
        self._layout.addWidget(self._trouble)
        self.waiting()

    def _show_only(self, *visible: QWidget) -> None:
        for widget in (self.badge, self._bar, self._sound, self._trouble):
            widget.setVisible(widget in visible)
        self._arrange()

    def set_narrow(self, narrow: bool) -> None:
        self._narrow = narrow
        self._arrange()

    def _arrange(self) -> None:
        under = self._narrow and self.result is not None
        self._top.setDirection(QBoxLayout.Direction.TopToBottom if under else QBoxLayout.Direction.LeftToRight)

    def _show_message(self, text: str) -> None:
        """Something went wrong with a finished sample, which stays as it is."""
        self.message.setText(text)
        for button in (self.details, self.again):
            button.hide()
        self._trouble.show()

    def made_from(self, job: Job, source: Path) -> None:
        """Remember what was asked, to be able to ask it again, and the recording to compare with."""
        self.job, self.source = job, source

    # ----- how far it is -----

    def waiting(self) -> None:
        self.result, self.has_failed, self._started = None, False, 0.0
        self._show_only(self._bar)
        self._bar.setRange(0, 1000)
        self._bar.setValue(0)
        self._say("Waiting")

    def loading(self) -> None:
        self._bar.setRange(0, 0)  # it cannot tell how long this takes
        self._say("Loading the model…")

    def working(self, fraction: float) -> None:
        now = time.monotonic()
        if self._started == 0:
            self._started = now
            self._bar.setRange(0, 1000)
        self._bar.setValue(int(fraction * 1000))
        words = f"Speaking… {fraction:.0%}"
        spent = now - self._started
        if fraction > 0.1 and spent > 4:
            words += f", about {duration(max(1, round(spent * (1 - fraction) / fraction)))} left"
        self._say(words)

    def _say(self, words: str, tip: str = "", tone: str = "") -> None:
        self.status.setText(words)
        self.status.setToolTip(tip)
        widgets.set_tone(self.status, tone)

    def finished(self, result: results.Result, new: bool = False) -> None:
        self.result = result
        self._show_only(self._sound)
        self._show_scores()
        if new:
            self.load(True)
            if not theme.calm():
                self._rise()

    def load(self, wanted: bool) -> None:
        """Have the sound ready to play. Long samples need much memory, so a folded card lets go of them."""
        if self.result is not None:
            self.clip.load(self._run.wav(self.model.id) if wanted else None)

    def _rise(self) -> None:
        """A new sample comes up by 8 pixels."""
        self._motion = QVariantAnimation(self, startValue=8.0, endValue=0.0, duration=240)
        self._motion.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._motion.valueChanged.connect(
            lambda low: self._layout.setContentsMargins(16, 14 + round(low), 16, 14 - round(low))
        )
        self._motion.start()

    def show_match(self, value: float) -> None:
        self.result.match = value
        self._show_scores()

    def set_best(self, best: bool, alone: bool) -> None:
        """The closest voice stands out; the others keep a quiet play button."""
        if self.result is not None:
            self.badge.setVisible(best)
            self.clip.button.set_quiet(not (best or alone))

    def _show_scores(self) -> None:
        result, scores, notes = self.result, [], []
        if result.match is not None:
            scores.append(f"Voice match {result.match:.2f}, {_match_words(result.match)}")
            notes.append(
                "Voice match: how alike a speaker recognition model finds this voice and yours.\n"
                "Two recordings of the same person usually score about 0.8, two different people about 0.1."
            )
        if result.clear is not None:
            scores.append(f"Words {max(0.0, result.clear):.0%} right")
            notes.append(
                "Words: how many letters a speech recogniser heard as they are written.\n"
                "Of real people it hears about 94% in Bangla."
            )
        if notes:
            notes.append("These are only a guide: your ears decide.")
        ratio = result.work_seconds / max(result.audio_seconds, 0.1)
        device = "Apple GPU" if result.device == "mps" else "CPU"
        again = f"\n{result.again} part{'s' * (result.again > 1)} spoken again" if result.again else ""
        notes.append(
            f"Took {duration(result.work_seconds)} on the {device} ({ratio:.1f}× the clip's length), "
            f"{result.peak_mb / 1000:.1f} GB memory{again}"
        )
        self._say(" · ".join(scores) or f"Took {duration(result.work_seconds)}", "\n\n".join(notes))

    def failed(self, message: str, details: str) -> None:
        self._details = details
        self.details.setVisible(bool(details))
        self.has_failed = True
        self._show_only(self._trouble)
        self.message.setText(message)
        self._say("Failed", tone="bad")

    def stopped(self) -> None:
        self._show_only()
        self._say("Stopped")

    # ----- what can be done with it -----

    def _show_details(self) -> None:
        box = QMessageBox(self.window())
        box.setText(f"{self.name} could not be finished.")
        box.setInformativeText(self.message.text())
        box.setDetailedText(self._details)
        box.exec()

    def _save_as(self) -> None:
        words = " ".join(re.sub(r"[^\w\s\u0980-\u09ff]", "", self._run.text).split()[:5])
        suggestion = str(Path.home() / f"{self.name} - {words}.wav")
        target, _ = QFileDialog.getSaveFileName(self, "Save this sample", suggestion, "WAV (*.wav);;MP3 (*.mp3)")
        if not target:
            return
        source = self._run.wav(self.model.id)
        try:
            if target.lower().endswith(".mp3"):
                samples, rate = audio.read_audio(source)
                sf.write(target, samples, rate, format="MP3")
            else:
                shutil.copyfile(source, target)
        except (OSError, sf.LibsndfileError) as error:
            self._show_message(f"The sample could not be saved: {error}")


class SampleCard(QFrame):
    """One text in one voice, with the samples made from it. It keeps that voice, whichever is chosen now."""

    removed = Signal(object)

    def __init__(self, run: results.Run, models: list[catalog.Model], library: Library):
        super().__init__()
        self.setObjectName("panel")
        self.run = run
        self._library = library
        self._busy = False
        self.rows = {model.id: SampleRow(run, model) for model in models}

        when = time.strftime("%d %b, %H:%M", time.localtime(run.created)).lstrip("0")
        speed = f" · {run.speed:g}× speed" if run.speed != 1 else ""
        self._facts = f"{run.voice} · {when}{speed}"
        self.facts = OneLine(self._facts, "caption")
        words = column()
        words.addWidget(OneLine(run.text))
        words.addWidget(self.facts)
        self._original = Sound(self)
        self.original = Button("Play original", icon="play")
        self.original.clicked.connect(self._play_original)
        self._original.moved.connect(self._show_original)
        self.delete = IconButton("trash", "Delete these samples")
        self.delete.clicked.connect(self._ask_first)
        self.toggle = IconButton("down", "Show these samples")
        self.toggle.setCheckable(True)
        self.toggle.clicked.connect(self.open_samples)
        self._head = QWidget()
        first_line = row(gap=8)
        first_line.addLayout(words, 1)
        first_line.addWidget(self.original)
        first_line.addLayout(row(self.delete, self.toggle, gap=4))
        self._head.setLayout(first_line)
        self.ask = Confirm()
        self.ask.hide()
        self.ask.answered.connect(self._answered)

        self._body = QWidget()
        body = column(self._body)
        for sample in self.rows.values():
            body.addWidget(widgets.line())
            body.addWidget(sample)
        layout = column(self, (1, 1, 1, 1))
        top = column(margins=(15, 11, 7, 11))
        top.addWidget(self._head)
        top.addWidget(self.ask)
        layout.addLayout(top)
        layout.addWidget(self._body)
        library.listed.connect(self._find_original)
        self._find_original()
        self.set_earlier(False)

    def set_earlier(self, earlier: bool) -> None:
        """Only the newest card is open by itself."""
        self.toggle.setVisible(earlier)
        self.open_samples(not earlier)

    def open_samples(self, wanted: bool) -> None:
        self._body.setVisible(wanted)
        self.toggle.setChecked(wanted)
        self.toggle.set_name("Hide these samples" if wanted else "Show these samples")
        for sample in self.rows.values():
            sample.load(wanted)
        self._show_facts()
        self._find_original()

    def _show_facts(self) -> None:
        count = len(self.run.results)
        made = f"{count or 'no'} sample{'s' * (count != 1)}"
        self.facts.setText(self._facts if self.toggle.isChecked() else f"{self._facts} · {made}")

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        self.delete.setVisible(not busy)
        for sample in self.rows.values():
            sample.again.setEnabled(not busy)
        self.show_best()

    def show_best(self) -> None:
        """Mark the closest voice, once all samples are there to be compared."""
        made = [sample for sample in self.rows.values() if sample.result is not None]
        scored = [sample for sample in made if sample.result.match is not None]
        best = None
        if len(made) > 1 and len(scored) == len(made) and not self._busy:
            best = max(scored, key=lambda sample: sample.result.match)
        for sample in made:
            sample.set_best(sample is best, alone=len(made) == 1)

    def resizeEvent(self, event):
        for sample in self.rows.values():
            sample.set_narrow(self.width() < NARROW)

    def hideEvent(self, event):
        self._original.stop()

    # ----- the voice it was made from -----

    def _find_original(self) -> None:
        voice = self._library.source_of(self.run)
        self.original.setVisible(voice is not None and self.toggle.isChecked())

    def _play_original(self) -> None:
        voice = self._library.source_of(self.run)
        if self._original.samples is None and voice is not None:
            self._original.load(voice.original)
        self._original.toggle()

    def _show_original(self, position: float | None) -> None:
        self.original.setText("Play original" if position is None else "Stop original")
        self.original.set_icon("play" if position is None else "stop")

    # ----- deleting it -----

    def _ask_first(self) -> None:
        count = len(self.run.results)
        if not count:
            self.removed.emit(self)  # nothing would be lost
            return
        self._head.hide()
        self.ask.ask(f"Delete these {count} samples?" if count > 1 else "Delete this sample?")

    def _answered(self, yes: bool) -> None:
        self.ask.hide()
        self._head.show()
        if yes:
            self.removed.emit(self)


class SamplesView(QWidget):
    """The newest card open, the earlier ones folded."""

    def __init__(self, library: Library):
        super().__init__()
        self._library = library
        self.cards: list[SampleCard] = []  # the newest first
        self._layout = column(self, gap=10)
        self._layout.addWidget(label("Samples", "heading"))
        self._empty = DropBox(4)
        self._empty.add(
            label("Your samples appear here", "label"),
            label("Every ticked model speaks the same text, so you can compare them.", "caption"),
        )
        self._layout.addWidget(self._empty)
        self._earlier = label("Earlier", "heading")
        self._earlier.setContentsMargins(0, 10, 0, 0)
        for run in reversed(results.load_recent()):
            made = sorted(run.results, key=lambda result: run.number(result.model))
            card = self.add(run, [catalog.model(result.model) for result in made])
            for result in made:
                card.rows[result.model].finished(result)
            card.show_best()
        if self.cards:
            self.cards[0].open_samples(True)
        self._arrange()

    def add(self, run: results.Run, models: list[catalog.Model]) -> SampleCard:
        """Put a new card on top."""
        card = SampleCard(run, models, self._library)
        card.removed.connect(self.remove)
        self.cards.insert(0, card)
        self._layout.insertWidget(2, card)
        self._arrange()
        return card

    def remove(self, card: SampleCard) -> None:
        Sound.stop_all()
        card.run.delete()
        self.cards.remove(card)
        self._layout.removeWidget(card)
        card.hide()
        card.deleteLater()
        self._arrange()

    def _arrange(self) -> None:
        self._empty.setVisible(not self.cards)
        self._layout.removeWidget(self._earlier)
        self._layout.insertWidget(min(3, self._layout.count()), self._earlier)  # below the newest card
        self._earlier.setVisible(len(self.cards) > 1)
        for place, card in enumerate(self.cards):
            if card.toggle.isHidden() == (place > 0):  # only when its place has changed
                card.set_earlier(place > 0)
