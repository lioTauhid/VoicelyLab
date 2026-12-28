"""The chosen voice, on the one deep green field of the Clone screen, and the parts it shares with New voice."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QFrame, QWidget

from .. import catalog, voices
from ..text import guess_language
from .library import Library
from .widgets import Badge, Button, Check, Clip, OneLine, TextBox, column, label, row, set_tone

NEED_WORDS = " and ".join(model.name for model in catalog.MODELS if model.needs_transcript)


class CleanCheck(Check):
    """Clean up background noise: ticked or not, at work, or waiting for a small download."""

    def __init__(self, library: Library):
        super().__init__("Clean up background noise")
        self._library, self._voice = library, None
        self.setToolTip(
            "Turns the noise behind the voice down and shortens long pauses.\n"
            "Your recording is kept: untick this to use it as it is."
        )
        self.clicked.connect(lambda wanted: library.clean(self._voice, wanted))
        library.cleaner.changed.connect(self.refresh)

    def show_voice(self, voice: voices.Voice | None) -> None:
        self._voice = voice
        self.refresh()

    def refresh(self) -> None:
        voice, library = self._voice, self._library
        if voice is None:
            return
        busy = library.is_cleaning(voice)
        self.set_note("working…" if busy else "" if voice.cleaned.is_file() else library.cleaner.note)
        self.setChecked(library.wants_clean(voice))
        self.setEnabled(not busy)


class WordsEditor(QWidget):
    """What is said in the clip. It can be typed, or filled in by listening to the clip."""

    def __init__(self, library: Library, lines: tuple[int, int] = (2, 2)):
        super().__init__()
        self._library, self._voice = library, None
        self.box = TextBox("Words spoken in this clip", "transcript", "Type exactly what is said in the clip")
        self.box.grow(*(28 * count + 18 for count in lines))
        self.box.textChanged.connect(self._edited)
        self.note = label(role="caption", wrap=True)
        self.fill = Button("Fill in for me", "link")
        self.fill.clicked.connect(lambda: library.fill_in(self._voice))
        layout = column(self, gap=6)
        layout.addWidget(label("Words spoken in this clip", "label"))
        layout.addWidget(self.box)
        layout.addLayout(row((self.note, 1), self.fill))
        library.listener.changed.connect(self.refresh)

    def show_voice(self, voice: voices.Voice | None) -> None:
        self._voice = voice
        self.refresh()

    def _edited(self) -> None:
        if self._voice is not None:
            self._library.set_words(self._voice, self.box.toPlainText())
            self.refresh()

    def refresh(self) -> None:
        voice, library = self._voice, self._library
        if voice is None:
            return
        if " ".join(self.box.toPlainText().split()) != voice.transcript:  # not while it is being typed
            self.box.setPlainText(voice.transcript)
        listening = library.is_listening(voice)
        note = library.listener.note
        self.fill.setText("Listening…" if listening else "Fill in for me" + f" ({note})" * bool(note))
        self.fill.setEnabled(not listening and not library.listener.state)
        words = f"{NEED_WORDS} need these words. The other models do not."
        self.note.setText("Correct anything that differs from the clip." if voice.transcript else words)


class VoiceStage(QFrame):
    new = Signal()

    def __init__(self, library: Library):
        super().__init__()
        self.setObjectName("stage")
        self._library = library
        self._shown = None  # the voice, and the file and length of the clip whose sound is loaded
        self.name = OneLine(role="display")
        self.name.setFixedHeight(72)  # more than its line, for the letters that reach out of it
        self.toggle = Button("Show words", "link")
        self.toggle.clicked.connect(lambda: self.open_words(self.words.isHidden()))
        new = Button("New voice", icon="mic")
        new.on_stage = True
        new.clicked.connect(self.new)
        self.clip = Clip(height=72, large=True)
        self.clip.time.hide()  # it stands below, with the language
        self.clip.sound.moved.connect(lambda _: self._show_facts())
        self.clip.problem.connect(self._show_problem)
        self.facts = label(role="caption")
        self.status = Badge(plain=True)
        self.clean = CleanCheck(library)
        self.advice = label(role="caption", tone="warn", wrap=True)
        self.words = WordsEditor(library)
        self.words.hide()

        below = column(gap=12)
        below.addWidget(self.clip)
        below.addLayout(row(self.facts, self.status, 1, self.clean, gap=16))
        below.addWidget(self.advice)
        below.addWidget(self.words)
        layout = column(self, (24, 6, 24, 20))
        layout.addLayout(row((self.name, 1), self.toggle, new))
        layout.addLayout(below)
        library.listed.connect(self.refresh)
        library.updated.connect(self._on_updated)
        library.problem.connect(self._on_problem)
        self.refresh()

    def open_words(self, wanted: bool) -> None:
        self.words.setVisible(wanted)
        self.toggle.setText("Hide words" if wanted else "Show words")

    def _on_updated(self, voice_id: str) -> None:
        if self._library.voice and self._library.voice.id == voice_id:
            self.refresh()

    def refresh(self) -> None:
        voice, library = self._library.voice, self._library
        self.clean.show_voice(voice)
        self.words.show_voice(voice)
        if voice is None:
            self.clip.sound.stop()
            return
        self.name.setText(voice.name)
        self.clip.button.set_name(voice.name)
        shown = (voice.id, voice.wav, voice.seconds)
        if self._shown != shown:
            self._shown = shown
            self.clip.load(voice.wav)
        if library.is_listening(voice):
            self.status.say("", "Listening for the words…")
        elif voice.transcript:
            self.status.say("check", "Words filled in", "good")
        else:
            self.status.say("warn", "Words missing", "warn")
        self._show_facts()
        self._say("\n".join(library.advice(voice)), "warn")

    def _show_facts(self) -> None:
        voice = self._library.voice
        if voice is None:
            return
        parts = [self.clip.time.text()]
        if voice.transcript:
            parts.append(catalog.LANGUAGES[guess_language(voice.transcript)])
        self.facts.setText(" · ".join(parts))

    def _say(self, text: str, tone: str) -> None:
        set_tone(self.advice, tone)
        self.advice.setText(text)
        self.advice.setVisible(bool(text))

    def _show_problem(self, message: str) -> None:
        self._say(message, "bad")

    def _on_problem(self, voice_id: str, message: str) -> None:
        if self._library.voice and self._library.voice.id == voice_id:
            self._show_problem(message)
