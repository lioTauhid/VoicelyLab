"""The Clone screen: the chosen voice, the text, the models beside them, and the samples below."""

import sys

from PySide6.QtCore import QCoreApplication, QEasingCurve, QEvent, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
    QKeySequence,
    QShortcut,
    QSyntaxHighlighter,
    QTextCharFormat,
    QTextCursor,
)
from PySide6.QtWidgets import QGridLayout, QSizePolicy, QWidget

from .. import catalog, results
from ..feelings import FEELINGS, NORMAL
from ..text import feeling_after, feelings_in, guess_language, marks_in, without_feelings
from . import processes, theme, widgets
from .library import Library
from .models import Models, ModelsPanel, progress_words
from .options import SPEEDS, Options
from .samples import SampleCard, SampleRow, SamplesView
from .settings_screen import FinishCheck, WordsCheck
from .voice_stage import VoiceStage
from .widgets import Button, Select, TextBox, column, label, panel, row, strip

SAMPLES = {
    "bn": "এই কথাগুলো আমি বলিনি, আমার কণ্ঠ থেকে কম্পিউটার তৈরি করেছে। শুনে কি আমার মতোই লাগছে?",
    "en": "I never said these words. A computer made them from a few seconds of my voice. Does it sound like me?",
}
MAX_TEXT = 5000


class Foot(QWidget):
    """Two rows below the text: a note, then the tools with the main button at the right end.

    Where that row is too narrow for both, the tools and the note change places."""

    GAP = 12

    def __init__(self, note: QWidget, tools: QWidget, *buttons: Button):
        super().__init__()
        self._note, self._tools, self._buttons = note, tools, buttons
        self._narrow: bool | None = None
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(self.GAP)
        self._grid.setVerticalSpacing(8)
        self._grid.setColumnStretch(0, 1)
        self._arrange()
        for button in buttons:  # only one of them is shown at a time; the Tab key comes to it last
            self._grid.addWidget(button, 1, 1)

    def _arrange(self) -> None:
        button = max(button.minimumSizeHint().width() for button in self._buttons)
        narrow = self.width() < self._tools.minimumSizeHint().width() + self.GAP + button
        if narrow != self._narrow:
            self._narrow = narrow
            above, beside = (self._tools, self._note) if narrow else (self._note, self._tools)
            for part in (above, beside):
                self._grid.removeWidget(part)
            self._grid.addWidget(above, 0, 0, 1, 2)
            self._grid.addWidget(beside, 1, 0)

    def minimumSizeHint(self) -> QSize:
        """As narrow as it can get, however it is arranged now: else the window could not be made smaller."""
        return QSize(self._tools.minimumSizeHint().width(), super().minimumSizeHint().height())

    def resizeEvent(self, event):
        self._arrange()

    def event(self, event):
        if event.type() == QEvent.Type.LayoutRequest:  # the words on a button or in a menu have changed
            self._arrange()
        return super().event(event)


class Marks(QSyntaxHighlighter):
    """Shows what is not spoken, like [pause 1s] and [sad], in green. A mark that is not understood stays as it is."""

    def __init__(self, text: TextBox):
        super().__init__(text.document())
        QGuiApplication.styleHints().colorSchemeChanged.connect(self.rehighlight)

    def highlightBlock(self, line: str) -> None:
        look = QTextCharFormat()
        look.setForeground(QColor(theme.colours().primary_text))
        for start, end in marks_in(line):  # Qt counts an emoji as two letters
            before, long = (len(part.encode("utf-16-le")) // 2 for part in (line[:start], line[start:end]))
            self.setFormat(before, long, look)


class CloneScreen(QWidget):
    new_voice = Signal()

    def __init__(self, library: Library, models: Models, runner: processes.Runner, options: Options):
        super().__init__()
        self.setObjectName("page")
        self._library, self._options, self.runner = library, options, runner
        self._store, self._acting = models, models.acting
        self._rows: dict[processes.Job, SampleRow] = {}  # of the samples being made
        self._cards: dict[processes.Job, SampleCard] = {}

        self.stage = VoiceStage(library)
        self.stage.new.connect(self.new_voice)
        self.stage.toggle.clicked.connect(lambda: self._refresh())
        self.samples = SamplesView()
        content = QWidget()
        page = column(content, (24, 20, 24, 24), 16)
        self._writing = self._build_text()
        page.addWidget(self.stage)
        page.addWidget(self._writing)
        page.addWidget(self.samples)
        page.addStretch(1)
        self._area = widgets.scroll(content)
        layout = row((self._area, 1), gap=0)
        layout.addWidget(self._build_side(models))
        self.setLayout(layout)
        self._restore()

        library.listed.connect(self._refresh)
        library.updated.connect(lambda _: self._refresh())
        models.changed.connect(self._refresh)
        runner.loading.connect(lambda job: self._rows[job].loading())
        runner.progress.connect(lambda job, *how_far: self._rows[job].working(*how_far))
        runner.done.connect(self._on_done)
        runner.failed.connect(self._on_failed)
        runner.finished.connect(self._on_finished)
        self._text_changed()

    # ----- layout -----

    def _build_text(self) -> QWidget:
        self.text = TextBox(
            "Text to speak", "composer", "Type or paste what the voice should say", bare=True, most=MAX_TEXT
        )
        self.text.grow(34 * 3, 34 * 6)
        self.text.textChanged.connect(self._text_changed)
        self._marks = Marks(self.text)
        self.language = Select("Language")
        self.language.addItem("", "")
        for code, name in catalog.LANGUAGES.items():
            self.language.addItem(name, code)
        self.language.currentIndexChanged.connect(self._language_chosen)
        self.speed = Select("Speed", "Speed")
        for name, speed in SPEEDS.items():
            self.speed.addItem(name, speed)
        self.speed.currentTextChanged.connect(lambda name: self._options.put("speed", name))
        pause = Button("Add a pause", "link", short="Pause")
        pause.setToolTip(
            "Puts [pause 1s] where the cursor is. Change the number for a longer or shorter one.\n"
            "An empty line makes a pause too."
        )
        pause.clicked.connect(self.add_pause)
        feeling = Button("Add a feeling", "link", short="Feeling")
        feeling.setToolTip(
            "Puts a mark like [sad] where the cursor is. What follows is spoken that way, up to the next mark.\n"
            "Select some words first, and only those are."
        )
        choices = {one.name: one.id for one in FEELINGS.values()} | {"Normal again": NORMAL[0]}
        self.feelings = widgets.add_menu(
            feeling, {name: lambda mark=mark: self.add_feeling(mark) for name, mark in choices.items()}
        )
        self.fetch = self.feelings.addAction("")
        self.fetch.triggered.connect(lambda: self._acting.cancel() if self._acting.state else self._acting.fetch())
        self.feelings.aboutToShow.connect(self._offer_download)
        key = "⌘ Return" if sys.platform == "darwin" else "Ctrl+Enter"
        self.generate = Button("Generate", "primary", hint=key)
        self.generate.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.generate.clicked.connect(self._generate)
        for keys in ("Ctrl+Return", "Ctrl+Enter"):  # the large key, and the one beside the numbers
            QShortcut(QKeySequence(keys), self, activated=self.generate.click)
        self.stop = Button("Stop", icon="stop")
        self.stop.clicked.connect(self._stop)
        self.stop.hide()
        self.hint = label(role="caption", wrap=True)
        self.hint.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        frame = panel()
        layout = column(frame, (20, 16, 20, 14), 10)
        layout.addWidget(self.text)
        tools = strip(self.language, self.speed, strip(pause, feeling, gap=0), 1)
        layout.addWidget(Foot(self.hint, tools, self.generate, self.stop))
        return frame

    def _build_side(self, models: Models) -> QWidget:
        side = panel("inspector")
        side.setFixedWidth(312)
        self.models = ModelsPanel(models)
        self.finish = FinishCheck(self._options, "Studio finish")
        self.check = WordsCheck(self._options, self._library, "Speak unclear parts again")
        foot = column(margins=(16, 12, 16, 16), gap=8)
        foot.addWidget(self.finish)
        foot.addWidget(self.check)
        layout = column(side, (1, 0, 0, 0))
        layout.addWidget(widgets.scroll(self.models, "onsurface"), 1)
        layout.addWidget(widgets.line())
        layout.addLayout(foot)
        return side

    # ----- the text -----

    def add_pause(self) -> None:
        self.text.insertPlainText(" [pause 1s] ")
        self.text.setFocus()

    def add_feeling(self, mark: str) -> None:
        """Speak what follows that way; or only the selected words, and then go on as before."""
        cursor = self.text.textCursor()
        before = self._between(0, cursor.selectionStart())
        selected = self._between(cursor.selectionStart(), cursor.selectionEnd())
        after = self._between(cursor.selectionEnd(), self.text.document().characterCount() - 1)
        words = without_feelings(selected).strip()
        if words and after.strip():
            words += f" [{feeling_after(before + selected) or NORMAL[0]}]" + " " * (not after[0].isspace())
        cursor.insertText(" " * (before.strip() != "" and not before[-1].isspace()) + f"[{mark}] {words}")
        self.text.setFocus()

    def _offer_download(self) -> None:
        missing = self._acting.missing
        self.fetch.setVisible(bool(missing))
        self.fetch.setText("Stop the download" if self._acting.state else f"Download, {widgets.size(missing)}")

    def _between(self, start: int, end: int) -> str:
        part = QTextCursor(self.text.document())
        part.setPosition(start)
        part.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
        return part.selectedText().replace("\u2029", "\n")

    @property
    def language_code(self) -> str:
        return self.language.currentData() or guess_language(self.text.toPlainText())

    def _language_chosen(self) -> None:
        wanted = self.language.currentData()
        if wanted in SAMPLES and self.text.toPlainText() in SAMPLES.values():
            self.text.setPlainText(SAMPLES[wanted])  # nothing of the user's own is there yet
        self._text_changed()

    def _text_changed(self) -> None:
        text = self.text.toPlainText()
        self.language.setItemText(0, f"Detected: {catalog.LANGUAGES[guess_language(text)]}")
        self.models.set_language(self.language_code)
        self._refresh()

    # ----- what can run right now -----

    def plan(self) -> tuple[list[catalog.Model], str]:
        """The models that would run now, and what the user should know or do first."""
        voice = self._library.voice
        rows = list(self.models.rows.values())
        if voice is None:
            return [], "Add your voice first."
        if self._library.is_cleaning(voice):
            return [], "One moment: the recording is being cleaned."
        if not self.text.toPlainText().strip():
            return [], "Type something for the voice to say."
        chosen = [row.model for row in rows if row.chosen]
        if not chosen:
            if any(row.usable for row in rows):
                return [], "Tick at least one model."
            return [], f"Download a model that speaks {catalog.LANGUAGES[self.language_code]} first."
        if not voice.transcript:
            silent = [model for model in chosen if model.needs_transcript]
            chosen = [model for model in chosen if not model.needs_transcript]
            if silent:
                names, verb = catalog.names(silent), "needs" if len(silent) == 1 else "need"
                how = "Press Show words to fill them in." if self.stage.words.isHidden() else "Fill them in above."
                return chosen, f"{names} also {verb} the words spoken in your clip. {how}"
        if feelings_in(self.text.toPlainText()):
            plain = [model for model in chosen if not model.feels(self.language_code)]
            if len(plain) < len(chosen) and self._acting.missing:
                return [], self._why_no_feelings()
            if plain:
                speak = f"speak{'s' * (len(plain) == 1)} {catalog.LANGUAGES[self.language_code]}"
                return chosen, f"{catalog.names(plain)} {speak} without feelings."
        return chosen, ""

    def _why_no_feelings(self) -> str:
        if self._acting.state:
            return f"Downloading what feelings need: {progress_words(self._acting)}."
        size = widgets.size(self._acting.missing)
        return self._acting.problem or f"Feelings need a download of {size} first. Start it under Add a feeling."

    def _refresh(self) -> None:
        models, note = self.plan()
        self.generate.setEnabled(bool(models) and not self.runner.busy)
        self.generate.setText(f"Generate {len(models)} samples" if len(models) > 1 else "Generate")
        count = len(self.text.toPlainText().strip())
        length = f"{count} character{'s' * (count != 1)}"
        self.hint.setText(length if self.runner.busy or not note else note)

    # ----- generating -----

    def _generate(self) -> None:
        models, _ = self.plan()
        if not models or self.runner.busy:
            return
        voice, text = self._library.voice, self.text.toPlainText().strip()
        feelings = {one: [str(voice.feeling(one)), FEELINGS[one].words] for one in feelings_in(text)}
        cleaned = voice.wav != voice.original
        speed = self.speed.currentData()
        run = results.new_run(text, voice.name + ", cleaned" * cleaned, speed, voice.id, [m.id for m in models])
        card = self.samples.add(run, models)
        self._follow(card)
        self._library.mark_used(voice)
        jobs = [
            processes.Job(
                model,
                self._options.get("device"),
                {
                    "text": text,
                    "language": self.language_code,
                    "reference": str(voice.wav),
                    "transcript": voice.transcript,
                    "speed": run.speed,
                    "output": str(run.wav(model.id)),
                    "finish": self.finish.isChecked(),
                    "check": self.check.box.isChecked(),
                }
                | ({"feelings": feelings} if feelings and model.feels(self.language_code) else {}),
            )
            for model in models
        ]
        for job in jobs:
            # What counts is how alike the sample is to the real voice, so not to the cleaned copy.
            card.rows[job.model.id].made_from(job, voice.original)
        self._start(card, jobs)
        self.show_newest()

    def _follow(self, card: SampleCard) -> None:
        for sample in card.rows.values():
            sample.retry.connect(lambda sample, card=card: self._retry(card, sample))

    def _retry(self, card: SampleCard, sample: SampleRow) -> None:
        """Ask the same model for the same words in the same voice once more."""
        voice = self._library.find(card.run.voice_id)
        if self._store.is_locked(sample.model):  # there was another plan when it was first tried
            self._store.offer(sample.model)
        elif voice is not None and self._library.is_locked(voice):
            self._library.choose(voice)  # which says why not
        elif not self.runner.busy:
            card.run.folder.mkdir(parents=True, exist_ok=True)  # it is gone when nothing came of the first try
            sample.waiting()
            self._start(card, [sample.job])

    def _start(self, card: SampleCard, jobs: list[processes.Job]) -> None:
        for job in jobs:
            self._rows[job], self._cards[job] = card.rows[job.model.id], card
        card.set_busy(True)
        self.runner.start(jobs)
        self.generate.hide()
        self.stop.show()
        self._refresh()

    def show_newest(self) -> None:
        """Bring the new samples into view, with room for them to grow. The page moves no more than that takes,
        so the voice stays there to compare with, and never past the text, where Stop is."""
        card, bar = self.samples.cards[0], self._area.verticalScrollBar()
        card.show()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.LayoutRequest)  # it takes its place now, not later
        end = self.samples.y() + card.y() + card.height_when_done() + 16
        goal = min(self._writing.y() - 16, max(bar.value(), end - self._area.viewport().height()))
        motion = QVariantAnimation(self, startValue=bar.value(), endValue=goal, duration=1 if theme.calm() else 280)
        motion.setEasingCurve(QEasingCurve.Type.OutCubic)
        motion.valueChanged.connect(lambda place: bar.setValue(place))
        motion.start(QVariantAnimation.DeletionPolicy.DeleteWhenStopped)

    def _on_done(self, job: processes.Job, figures: dict) -> None:
        card, sample = self._cards[job], self._rows[job]
        run = card.run
        result = results.Result(job.model.id, **{key: value for key, value in figures.items() if key != "event"})
        run.results.append(result)
        run.save()
        sample.finished(result, new=True)

        def compared(value):
            if value is not None and run.folder.is_dir():
                result.match = round(value, 3)
                run.save()
                sample.show_match(result.match)
                card.show_best()

        processes.listen(self, "match", sample.source, run.wav(job.model.id), then=compared)

    def _on_failed(self, job: processes.Job, message: str, details: str) -> None:
        self._rows[job].failed(message, details)

    def _stop(self) -> None:
        for sample in self._rows.values():
            if sample.result is None and not sample.has_failed:
                sample.stopped()
        self.runner.cancel()

    def _on_finished(self) -> None:
        for card in set(self._cards.values()):
            card.set_busy(False)
            if not card.run.results:
                card.run.delete()  # nothing was saved; the card stays so its message can be read
        self._rows.clear()
        self._cards.clear()
        self.stop.hide()
        self.generate.show()
        self._refresh()

    # ----- opening and closing -----

    def _restore(self) -> None:
        self.text.setPlainText(self._options.get("text") or SAMPLES["bn"])
        self.speed.setCurrentIndex(max(0, self.speed.findText(self._options.get("speed"))))

    def shut(self) -> None:
        self._options.put("text", self.text.toPlainText())
