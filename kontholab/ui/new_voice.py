"""Adding a voice: read a short text aloud or choose a file, look it over, then save it."""

import os
import sys
from pathlib import Path

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QTextCharFormat, QTextCursor, QTextDocument
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QFileDialog,
    QLineEdit,
    QSizePolicy,
    QTextEdit,
    QWidget,
)

from .. import audio
from . import theme, widgets
from .library import Library
from .voice_stage import CleanCheck, WordsEditor
from .widgets import (
    Button,
    Check,
    Clip,
    DropBox,
    Icon,
    IconButton,
    Segmented,
    TextBox,
    column,
    head,
    label,
    panel,
    row,
)

# About 25 seconds with a wide mix of sounds, and with a surprise and a question for the melody.
SCRIPTS = {
    "Bangla": "আজ সকালে ঝিরঝির বৃষ্টি হচ্ছিল, তাই ছাতা নিয়ে বের হলাম। "
    "মোড়ের দোকানে গরম চা খেয়ে মনটা একদম ভালো হয়ে গেল। "
    "হঠাৎ দেখি, ভিড়ের মধ্যে পুরোনো এক বন্ধু দাঁড়িয়ে আছে! "
    "সে হেসে জিজ্ঞেস করল, এই বৃষ্টিতে কোথায় যাচ্ছ? "
    "আমি বললাম, ঢাকার সবচেয়ে বড় ইলিশটা কিনতে। "
    "তারপর দুজনে গল্প করতে করতে ধীরে ধীরে ঘরে ফিরলাম।",
    "English": "This morning I walked to the market while it was still quiet. "
    "The bread was warm, the coffee was strong, and nobody was in a hurry. "
    "Then I saw an old friend by the bridge, for the first time in years! "
    "She laughed and asked, where are you going with that umbrella? "
    "I said I was only looking for some fresh fish. "
    "So we took the long way home, and talked about everything.",
}
READING = 24.0  # seconds that a script takes at a normal pace
SHORT = 10.0  # seconds; with less the voice is clearly not as close
MAX_RECORDING = 45  # seconds: time for a slow reader to finish, though no more than the first 30 are used
NOTES = (  # while it records, until so many seconds
    (audio.ENOUGH, f"Keep going. {audio.BEST_REFERENCE} is best."),
    (audio.MAX_REFERENCE, "Enough for a good clone. Stop when you finish the text."),
    (float("inf"), "That is all it needs. It will end with your last whole sentence."),
)
AUDIO_FILES = "Audio or video (*.wav *.mp3 *.m4a *.aac *.flac *.ogg *.opus *.wma *.aiff *.mp4 *.mov *.webm *.mkv)"


class Script(TextBox):
    """The text to read aloud, all of it in sight: in the middle of its room, and in the largest letters that
    leave some of that free. Its words turn green about as fast as they are read."""

    SIZES = ("script", "script_medium", "script_small", "script_least")

    def __init__(self):
        super().__init__("Text to read aloud", self.SIZES[0], bare=True)
        self.setReadOnly(True)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.viewport().setCursor(Qt.CursorShape.ArrowCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.textChanged.connect(self._fit)

    def _fit(self) -> None:
        for role in self.SIZES:
            if (needed := self._height_in(role)) <= 0.85 * self.height():
                break
        if role != self.role:
            self.set_type(role)
        self.setViewportMargins(0, max(0, (self.height() - needed) // 2), 0, 0)

    def _height_in(self, role: str) -> int:
        trial = QTextDocument(self.toPlainText())
        trial.setDocumentMargin(0)
        trial.setDefaultFont(theme.font(role))
        trial.setTextWidth(self.width())
        trial.size()  # this is what lays it out
        return theme.LINES[role] * trial.firstBlock().layout().lineCount()

    def show_read(self, share: float) -> None:
        words = self.toPlainText().split(" ")
        cursor = QTextCursor(self.document())
        cursor.setPosition(len(" ".join(words[: int(share * len(words))])), QTextCursor.MoveMode.KeepAnchor)
        read = QTextEdit.ExtraSelection()
        read.cursor = cursor
        read.format = QTextCharFormat()
        read.format.setForeground(QColor(theme.colours().primary_text))
        self.setExtraSelections([read])


class Follower:
    """Guesses how much of a text has been read: by the time that somebody speaks, put right in every pause."""

    PAUSE = 0.2  # seconds; a shorter silence is inside a word
    NEAR = 25  # letters

    def __init__(self, words: str):
        # Nearly every pause is at one of these signs. Each is known by the share of the text up to there.
        self._signs = [place / len(words) for place, sign in enumerate(words, 1) if sign in ",.!?।"]
        self._near = self.NEAR / len(words)
        self._pace = 1 / READING  # share of the text in a second
        self._loudest = self._spoken = self._quiet = 0.0
        self.share = 0.0

    def hear(self, level: float, seconds: float) -> None:
        if 0.12 * level > self._loudest:  # what was heard so far is silence next to this
            self._spoken = self._quiet = self.share = 0.0
        self._loudest = max(self._loudest, level)
        if level > max(0.01, 0.12 * self._loudest):
            self._quiet = 0.0
        elif self._quiet < self.PAUSE:
            self._quiet += seconds
        else:
            return
        self._spoken += seconds
        self.share = min(1.0, self.share + seconds * self._pace)
        if self._quiet >= self.PAUSE:
            self._spoken -= self._quiet
            self.share -= self._quiet * self._pace
            sign = min(self._signs, key=lambda sign: abs(sign - self.share))
            if self._spoken > 0.5 and abs(sign - self.share) < self._near:
                self.share = sign
                pace = min(1.6 / READING, max(0.6 / READING, sign / self._spoken))
                self._pace += 0.3 * (pace - self._pace)


class RecordButton(widgets.Ringed, QAbstractButton):
    """Red, because it is about the microphone. Nothing else in the app is."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(80, 80)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.set_recording(False)

    def set_recording(self, recording: bool) -> None:
        self._recording = recording
        self.setAccessibleName("Stop recording" if recording else "Record")
        self.setToolTip(self.accessibleName())
        self.update()

    def paintEvent(self, event):
        c = theme.colours()
        painter, box = self.start_painting(40)
        theme.fill(painter, box, box.width() / 2, c.record_hover if self.active else c.record)
        theme.draw_icon(painter, "stop" if self._recording else "mic", QRectF(23, 23, 34, 34), c.on_record)


class _Tip(QWidget):
    def __init__(self):
        super().__init__()
        self._icon, self.words = Icon("check", "primary_text"), label(wrap=True)
        line = row(self._icon, (self.words, 1))
        line.setAlignment(self._icon, Qt.AlignmentFlag.AlignTop)
        self.setLayout(line)

    def say(self, good: bool, words: str) -> None:
        self._icon.change("check" if good else "warn", "primary_text" if good else "warning")
        self.words.setText(words)


class NewVoice(QWidget):
    back = Signal()
    saved = Signal()

    def __init__(self, library: Library):
        super().__init__()
        self.setObjectName("page")
        self.setAcceptDrops(True)
        self._library = library
        self._recorder = audio.Recorder()
        self._reference: audio.Reference | None = None  # what is known about the new recording
        self._shown: tuple[Path, float] | None = None  # the clip whose sound is loaded, and its length
        self.recording = False

        self._back = IconButton("back", "Back to Clone")
        self._back.clicked.connect(self.back)
        self.title = label(role="title")
        self._booth = self._build_booth()
        self._review = self._build_review()
        self._review.hide()
        body = row((self._booth, 1), (self._review, 1), gap=16, margins=(24, 0, 24, 24))
        body.addWidget(self._build_side())
        layout = column(self)
        layout.addWidget(head(self._back, self.title, 1))
        layout.addLayout(body, 1)

        self._tick = QTimer(self, interval=50)
        self._tick.timeout.connect(self._follow_recording)
        library.listed.connect(self.refresh)
        library.updated.connect(self._on_updated)
        library.problem.connect(self._on_problem)
        self.language.changed.connect(self._show_script)
        self._show_script(self.language.value)
        self.refresh()

    # ----- layout -----

    def _build_booth(self) -> QWidget:
        booth = panel("stage")
        self._lead = label(role="label")
        self.language = Segmented("Language of the text", list(SCRIPTS))
        place = self.language.sizePolicy()
        place.setRetainSizeWhenHidden(True)  # or the text would move up as soon as the recording starts
        self.language.setSizePolicy(place)
        self.script = Script()
        self.wave = widgets.Waveform(56)
        self.record = RecordButton()
        self.record.clicked.connect(self._toggle_recording)
        self.state = label(role="heading")
        self._state_note = label(role="caption", wrap=True)
        self.mic_problem = label(tone="bad", wrap=True)
        words = column(gap=2)
        words.addStretch(1)
        words.addWidget(self.state)
        words.addWidget(self._state_note)
        words.addStretch(1)
        foot = row(self.record, gap=16)
        foot.addLayout(words, 1)
        layout = column(booth, (48, 24, 48, 28), 16)
        layout.addLayout(row(self._lead, 1, self.language))
        layout.addWidget(self.script, 1)
        layout.addWidget(self.wave)
        layout.addLayout(foot)
        layout.addWidget(self.mic_problem)
        self.mic_problem.hide()
        self._show_idle()
        return booth

    def _build_review(self) -> QWidget:
        content = QWidget()
        self.name = QLineEdit()
        self.name.setAccessibleName("Voice name")
        self.name.textChanged.connect(lambda _: self._refresh_save())
        self.clip = Clip("your recording", 72, large=True)
        self.clip.problem.connect(self._show_review_problem)
        stage = panel("stage")
        column(stage, (24, 20, 24, 20)).addWidget(self.clip)
        self.words = WordsEditor(self._library, lines=(3, 5))
        self.clean = CleanCheck(self._library)
        self.allowed = Check("This is my voice, or I have permission to use it")
        self.allowed.toggled.connect(lambda _: self._refresh_save())
        self.review_problem = label(tone="bad", wrap=True)
        self.review_problem.hide()
        self.save = Button("Save voice", "primary", large=True)
        self.save.clicked.connect(self._save)
        self.again = Button("Record again", icon="again", large=True)
        self.again.clicked.connect(self._start_again)
        self._hint = label(role="caption")

        layout = column(content, (24, 20, 24, 16), 16)
        name = column(gap=6)
        name.addWidget(label("Voice name", "label"))
        name.addWidget(self.name)
        layout.addLayout(name)
        layout.addWidget(stage)
        layout.addWidget(self.words)
        checks = column(gap=8)
        checks.addWidget(self.clean, alignment=Qt.AlignmentFlag.AlignLeft)
        checks.addWidget(self.allowed, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addLayout(checks)
        layout.addWidget(self.review_problem)
        foot = column(gap=8)
        foot.addLayout(row(self.save, self.again, 1))
        foot.addWidget(self._hint)
        layout.addLayout(foot)
        layout.addStretch(1)
        frame = panel()
        column(frame, (1, 8, 1, 8)).addWidget(widgets.scroll(content, "onsurface"))
        return frame

    def _build_side(self) -> QWidget:
        side = QWidget()
        side.setFixedWidth(312)
        self.drop = DropBox()
        self.choose = Button("Choose audio file…")
        self.choose.clicked.connect(self._choose_file)
        self.drop.add(
            Icon("file", "ink", 28),
            label("Drop a recording here", "label"),
            label("WAV, MP3, M4A or a video", "caption"),
            self.choose,
        )
        self.file_problem = label(tone="bad", wrap=True)
        self.file_problem.hide()
        self.built_in = Button("Or try it with a built-in voice", "link")
        self.built_in.clicked.connect(self._use_built_in)
        tips = panel()
        self._tips_title = label(role="heading")
        self.tips = [_Tip() for _ in range(3)]
        inside = column(tips, (16, 14, 16, 16), 12)
        inside.addWidget(self._tips_title)
        for tip in self.tips:
            inside.addWidget(tip)
        layout = column(side, gap=16)
        layout.addWidget(self.drop)
        layout.addWidget(self.file_problem)
        layout.addWidget(self.built_in, alignment=Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(tips)
        note = "Recordings stay on this computer. Only clone your own voice, or one you have permission to use."
        layout.addWidget(label(note, "caption", wrap=True))
        layout.addStretch(1)
        return side

    # ----- what is on the screen -----

    @property
    def first(self) -> bool:
        """The very first voice: there is nothing to go back to."""
        return not self._library.voices

    def refresh(self) -> None:
        draft = self._library.draft
        self._back.setVisible(not self.first)
        self.title.setText("Check your new voice" if draft else "Add your voice" if self.first else "New voice")
        self._booth.setVisible(draft is None)
        self._review.setVisible(draft is not None)
        self.drop.setVisible(draft is None)
        self.built_in.setVisible(self.first and draft is None)
        self.clean.show_voice(draft)
        self.words.show_voice(draft)
        self._show_tips()
        self._refresh_save()

    def _show_tips(self) -> None:
        draft, facts, library = self._library.draft, self._reference, self._library
        self._tips_title.setText("This recording" if draft else "For a close clone")
        if draft is None or facts is None:
            best = f"{audio.BEST_REFERENCE} is best"
            words = (best, "A quiet room, no fan or music", "One person, speaking normally")
            for tip, text in zip(self.tips, words):
                tip.say(True, text)
            return
        if not library.is_noisy(draft):
            self.tips[0].say(True, "Quiet room, no noise behind the voice")
        elif library.wants_clean(draft):
            self.tips[0].say(False, "Some noise, so cleaning is on")
        else:
            self.tips[0].say(False, "Some noise behind the voice. Tick the box to clean it up.")
        if draft.seconds < SHORT:
            self.tips[1].say(False, f"Only {draft.seconds:.1f} s. {audio.BEST_REFERENCE} gives a closer voice.")
        elif facts.shortened or draft.seconds < facts.seconds - 0.1:
            self.tips[1].say(True, f"{draft.seconds:.0f} s, up to your last whole sentence")
        else:
            self.tips[1].say(True, f"{draft.seconds:.0f} s, a good length")
        if facts.clipped:
            self.tips[2].say(False, "Too loud, so it is distorted. Move back from the microphone.")
        elif facts.quiet:
            self.tips[2].say(False, "Very quiet. Move closer to the microphone.")
        else:
            self.tips[2].say(True, "Loud enough, never distorted")

    def _on_updated(self, voice_id: str) -> None:
        draft = self._library.draft
        if draft is not None and draft.id == voice_id:
            if self._shown != (draft.wav, draft.seconds):
                self._load_clip()
            self.clean.refresh()
            self.words.refresh()
            self._show_tips()
            self._show_review_problem("")

    def _load_clip(self) -> None:
        draft = self._library.draft
        self._shown = (draft.wav, draft.seconds)
        self.clip.load(draft.wav)

    def _on_problem(self, voice_id: str, message: str) -> None:
        if self._library.draft is not None and self._library.draft.id == voice_id:
            self._show_review_problem(message)

    @staticmethod
    def _say(place, message: str) -> None:
        place.setText(message)
        place.setVisible(bool(message))

    def _show_review_problem(self, message: str) -> None:
        self._say(self.review_problem, message)

    # ----- recording -----

    def _show_script(self, language: str) -> None:
        self.script.setPlainText(SCRIPTS[language])

    def _show_idle(self) -> None:
        self._lead.setText("Read this aloud")
        self.state.setText("Record")
        self._state_note.setText("Takes about 25 seconds")
        self.wave.set_levels([], "wave_source")
        self.script.setExtraSelections([])

    def _toggle_recording(self) -> None:
        if self.recording:
            self._finish_recording()
        else:
            self._say(self.mic_problem, "")
            self._with_microphone(self._start_recording)

    def _with_microphone(self, start) -> None:
        """On a Mac, ask for the microphone first: recording without permission gives only silence."""
        if sys.platform != "darwin" or "KONTHO_MAC_APP" not in os.environ:
            start()  # Windows and Linux do not ask; from a terminal, macOS asks for the terminal
            return
        from PySide6.QtCore import QMicrophonePermission

        app, permission = QApplication.instance(), QMicrophonePermission()

        def answered(*_):
            if app.checkPermission(permission) == Qt.PermissionStatus.Granted:
                start()
            else:
                self._say(
                    self.mic_problem,
                    "This app may not use the microphone. Allow it in System Settings › "
                    "Privacy & Security › Microphone, then open the app again.",
                )

        if app.checkPermission(permission) == Qt.PermissionStatus.Undetermined:
            app.requestPermission(permission, self, answered)
        else:
            answered()

    def _start_recording(self) -> None:
        widgets.Sound.stop_all()
        try:
            self._recorder.start()
        except audio.AudioError as error:
            self._say(self.mic_problem, str(error))
            return
        self._levels: list[float] = []
        self._follower = Follower(self.script.toPlainText())
        self._set_recording(True)
        self._lead.setText("Read at your normal pace")
        self._tick.start()
        self._follow_recording()

    def _set_recording(self, recording: bool) -> None:
        self.recording = recording
        self.record.set_recording(recording)
        self.language.setVisible(not recording)
        for other in (self.choose, self.built_in):
            other.setEnabled(not recording)

    def _follow_recording(self) -> None:
        seconds, level = self._recorder.seconds, self._recorder.level
        self._levels.append(min(1.0, level * 1.6))
        self.wave.set_levels([max(pair) for pair in zip(self._levels[::2], self._levels[1::2])], "record")
        self._follower.hear(level, self._tick.interval() / 1000)
        self.script.show_read(self._follower.share)
        self.state.setText(f"Recording, {widgets.clock(seconds)}")
        self._state_note.setText(next(note for end, note in NOTES if seconds < end))
        if seconds >= MAX_RECORDING:
            self._finish_recording()

    def _finish_recording(self) -> None:
        self._tick.stop()
        samples, rate = self._recorder.stop()
        self._set_recording(False)
        self._show_idle()
        script, all_read = SCRIPTS[self.language.value], self._follower.share > 0.85
        self._look_over(samples, rate, "My voice", self.mic_problem, script, all_read)

    # ----- a file, or the voice that comes with the app -----

    def _choose_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Choose a clip of the voice", str(Path.home()), AUDIO_FILES)
        if path:
            self.add_file(Path(path))

    def add_file(self, path: Path) -> None:
        self._say(self.file_problem, "")
        try:
            samples, rate = audio.read_audio(path, max_seconds=90)
        except (audio.AudioError, OSError) as error:
            self._say(self.file_problem, str(error))
            return
        self._look_over(samples, rate, path.stem, self.file_problem)

    def _use_built_in(self) -> None:
        self._library.add_built_in()
        self.saved.emit()

    def _dropped(self, event) -> Path | None:
        urls = event.mimeData().urls()
        waiting = self._library.draft is None and not self.recording
        return Path(urls[0].toLocalFile()) if waiting and urls and urls[0].isLocalFile() else None

    def _light(self, on: bool) -> None:
        self.drop.lit = on
        self.drop.update()

    def dragEnterEvent(self, event):
        if self._dropped(event):
            event.acceptProposedAction()
            self._light(True)

    def dragLeaveEvent(self, event):
        self._light(False)

    def dropEvent(self, event):
        self._light(False)
        if path := self._dropped(event):
            event.acceptProposedAction()
            self.add_file(path)

    # ----- looking it over -----

    def _look_over(self, samples, rate: int, name: str, problem_place, script: str = "", all_read=False) -> None:
        try:
            self._reference = self._library.start_draft(samples, rate, name, script, all_read)
        except audio.AudioError as error:
            self._say(problem_place, str(error))
            return
        for place in (self.mic_problem, self.file_problem, self.review_problem):
            self._say(place, "")
        self.again.setText("Record again" if script else "Start again")
        self.name.setText(self._library.draft.name)
        self.allowed.setChecked(False)
        self._load_clip()
        self.refresh()
        if self.isVisible():
            self.name.setFocus()
            self.name.selectAll()

    def _refresh_save(self) -> None:
        named, allowed = bool(self.name.text().strip()), self.allowed.isChecked()
        self.save.setEnabled(named and allowed)
        self._hint.setText("Give the voice a name to save it." if not named else "Tick the permission line to save.")
        self._hint.setVisible(not (named and allowed))

    def _save(self) -> None:
        self.clip.sound.stop()
        self._library.keep_draft(self.name.text())
        self.saved.emit()

    def _start_again(self) -> None:
        self.clip.sound.stop()
        self._library.drop_draft()
        self.refresh()

    def hideEvent(self, event):
        # The microphone is never on behind another screen; what was said so far is kept.
        if self.recording and not event.spontaneous():
            self._finish_recording()

    def shut(self) -> None:
        """The window is closing, and a voice that was not saved goes with it."""
        self._tick.stop()
        self._recorder.stop()
        self.recording = False
        self._library.drop_draft()
