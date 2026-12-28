"""Left side of the window: the saved voices, and adding a new one."""

import os
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from .. import audio, catalog, cleanup, downloads, paths, voices
from . import processes, widgets
from .widgets import button, label

NEED_WORDS = " and ".join(model.name for model in catalog.MODELS if model.needs_transcript)
# Short enough to read in 8 to 10 seconds, with a wide mix of sounds.
SCRIPTS = {
    "Bangla": "আজ সকালে হালকা বৃষ্টি হচ্ছিল, তাই ছাতা নিয়ে বের হলাম। মোড়ের দোকানে গরম চা খেয়ে মনটা একদম ভালো হয়ে গেল।",
    "English": "This morning I walked to the market while it was still quiet. "
    "The bread was warm, the coffee was strong, and nobody was in a hurry.",
}
SAMPLE_VOICE = Path(__file__).parent.parent / "sample_voice"  # .wav and .txt
MAX_RECORDING = 30  # seconds
AUDIO_FILES = "Audio or video (*.wav *.mp3 *.m4a *.aac *.flac *.ogg *.opus *.wma *.aiff *.mp4 *.mov *.webm *.mkv)"


class VoicePanel(QWidget):
    changed = Signal()  # another voice is selected, or its words changed

    def __init__(self, downloader: processes.Downloader):
        super().__init__()
        self._downloader = downloader
        self._recorder = audio.Recorder()
        self._recording = False
        self._listening: str | None = None  # id of the voice being transcribed
        self._listen_when_ready = False
        self._cleaning: set[str] = set()  # ids of the voices being cleaned
        self._clean_when_ready: set[str] = set()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addWidget(label("Voice", "heading"))
        self._list = QListWidget()
        self._list.setAccessibleName("Saved voices")
        self._list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._list.currentItemChanged.connect(lambda *_: self._show_current())
        layout.addWidget(self._list)
        self._details = self._build_details()
        layout.addWidget(self._details)
        layout.addWidget(self._build_add())
        layout.addStretch(1)

        self._tick = QTimer(self, interval=50)
        self._tick.timeout.connect(self._follow_recording)
        downloader.changed.connect(self._refresh_listen_button)
        downloader.changed.connect(self._refresh_clean)
        downloader.progress.connect(self._on_download_progress)
        downloader.done.connect(self._on_downloaded)
        downloader.failed.connect(self._on_download_failed)
        self.reload()

    # ----- layout -----

    def _build_details(self) -> QWidget:
        frame = widgets.card()
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        self._name = QLineEdit()
        self._name.setAccessibleName("Voice name")
        self._name.editingFinished.connect(self._rename)
        delete = widgets.IconButton("trash", "Delete this voice")
        delete.clicked.connect(self._delete)
        top = QHBoxLayout()
        top.addWidget(self._name, 1)
        top.addWidget(delete)
        layout.addLayout(top)

        self._clip = widgets.Clip()
        self._clip.problem.connect(self._show_problem)
        layout.addWidget(self._clip)
        self._advice = label(role="warning", wrap=True)
        layout.addWidget(self._advice)
        self._clean = QCheckBox()
        self._clean.setToolTip(
            "Turns the noise behind the voice down and shortens long pauses.\n"
            "Your recording is kept: untick this to use it as it is."
        )
        self._clean.clicked.connect(self._clean_clicked)
        layout.addWidget(self._clean)

        layout.addWidget(label("Words spoken in this clip"))
        self._words = QPlainTextEdit()
        self._words.setAccessibleName("Words spoken in this clip")
        self._words.setPlaceholderText("Type exactly what is said in the clip")
        self._words.setTabChangesFocus(True)
        self._words.setFixedHeight(92)
        self._words.textChanged.connect(self._words_edited)
        layout.addWidget(self._words)
        self._listen = button("", "link")
        self._listen.clicked.connect(self._auto_fill)
        layout.addWidget(self._listen, alignment=Qt.AlignmentFlag.AlignLeft)
        self._words_note = label(role="muted", wrap=True)
        layout.addWidget(self._words_note)
        return frame

    def _build_add(self) -> QWidget:
        frame = widgets.card()
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)
        layout.addWidget(label("Add your voice", "name"))

        self._script_language = "Bangla"
        self._script_switch = button("", "link")
        self._script_switch.clicked.connect(self._switch_script)
        row = QHBoxLayout()
        row.addWidget(label("Read this aloud:", "muted"), 1)
        row.addWidget(self._script_switch)
        layout.addLayout(row)
        self._script = label("", "script", wrap=True)
        layout.addWidget(self._script)
        self._switch_script(toggle=False)

        self._record = button("Record", "record")
        self._record.clicked.connect(self._toggle_recording)
        self._choose = button("Choose audio file…")
        self._choose.clicked.connect(self._choose_file)
        row = QHBoxLayout()
        row.addWidget(self._record, 1)
        row.addWidget(self._choose, 1)
        layout.addLayout(row)

        self._sample = button("Or try it with a sample voice", "link")
        self._sample.clicked.connect(self._add_sample)
        layout.addWidget(self._sample, alignment=Qt.AlignmentFlag.AlignLeft)

        self._meter = widgets.LevelMeter()
        self._meter.hide()
        layout.addWidget(self._meter)
        self._problem = label(role="error", wrap=True)
        self._problem.hide()
        layout.addWidget(self._problem)
        layout.addWidget(label("Only clone your own voice, or one you have permission to use.", "muted", wrap=True))
        return frame

    # ----- the list -----

    @property
    def voice(self) -> voices.Voice | None:
        item = self._list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _find(self, voice_id: str) -> voices.Voice | None:
        """The voice as it is now, or None if it was deleted in the meantime."""
        found = (self._list.item(row).data(Qt.ItemDataRole.UserRole) for row in range(self._list.count()))
        return next((voice for voice in found if voice.id == voice_id), None)

    def reload(self, select: str | None = None) -> None:
        self._list.blockSignals(True)
        self._list.clear()
        for voice in voices.load_all():
            item = QListWidgetItem(voice.name)
            item.setData(Qt.ItemDataRole.UserRole, voice)
            self._list.addItem(item)
            if voice.id == select:
                self._list.setCurrentItem(item)
        if self._list.currentItem() is None and self._list.count():
            self._list.setCurrentRow(self._list.count() - 1)
        self._list.blockSignals(False)
        rows = self._list.count()
        self._list.setVisible(rows > 1)  # a single voice is already shown in full below
        self._list.setFixedHeight(min(4, rows) * self._list.sizeHintForRow(0) + 4 if rows else 0)
        self._sample.setVisible(rows == 0)
        self._show_current()

    def _show_current(self) -> None:
        voice = self.voice
        self._details.setVisible(voice is not None)
        if voice:
            self._name.setText(voice.name)
            self._show_clip()
            self._set_words(voice.transcript)
            self._refresh_listen_button()
        self.changed.emit()

    def _show_clip(self) -> None:
        voice = self.voice
        self._clip.load(voice.wav)
        advice = list(voice.warnings)
        if voice.wav == voice.original and self._is_noisy(voice):
            advice.append("There is noise behind the voice. The results will have it too, unless you tick the box.")
        self._advice.setText("\n".join(advice))
        self._advice.setVisible(bool(advice))
        self._refresh_clean()

    def _set_words(self, text: str) -> None:
        self._words.blockSignals(True)
        self._words.setPlainText(text)
        self._words.blockSignals(False)
        self._refresh_words_note()

    def _refresh_words_note(self) -> None:
        empty = not self._words.toPlainText().strip()
        self._words_note.setText(f"{NEED_WORDS} need these words. The other models do not." if empty else "")
        self._words_note.setVisible(empty)

    def _words_edited(self) -> None:
        self.voice.transcript = self._words.toPlainText()
        voices.save(self.voice)
        self._refresh_words_note()
        self.changed.emit()

    def _rename(self) -> None:
        voice = self.voice
        if voice and self._name.text().strip() and self._name.text() != voice.name:
            voice.name = self._name.text()
            voices.save(voice)
            self._list.currentItem().setText(voice.name)
            self._name.setText(voice.name)

    def _delete(self) -> None:
        voice = self.voice
        question = QMessageBox(self.window())
        question.setIcon(QMessageBox.Icon.Question)
        question.setText(f"Delete the voice “{voice.name}”?")
        question.setInformativeText("Its recording is removed from this computer. Finished results stay.")
        delete = question.addButton("Delete", QMessageBox.ButtonRole.DestructiveRole)
        question.addButton(QMessageBox.StandardButton.Cancel)
        question.exec()
        if question.clickedButton() is delete:
            self._clip.stop()
            voices.delete(voice)
            self.reload()

    # ----- adding a voice -----

    def _switch_script(self, _=False, toggle: bool = True) -> None:
        names = list(SCRIPTS)
        if toggle:
            self._script_language = names[1 - names.index(self._script_language)]
        self._script.setText(SCRIPTS[self._script_language])
        self._script_switch.setText(f"Read in {names[1 - names.index(self._script_language)]}")

    def _show_problem(self, text: str) -> None:
        self._problem.setText(text)
        self._problem.setVisible(bool(text))

    def _toggle_recording(self) -> None:
        if self._recording:
            self._finish_recording()
        else:
            self._show_problem("")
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
                self._show_problem(
                    "This app may not use the microphone. Allow it in System Settings › "
                    "Privacy & Security › Microphone, then open the app again."
                )

        if app.checkPermission(permission) == Qt.PermissionStatus.Undetermined:
            app.requestPermission(permission, self, answered)
        else:
            answered()

    def _start_recording(self) -> None:
        widgets.Clip.stop_all()
        try:
            self._recorder.start()
        except audio.AudioError as error:
            self._show_problem(str(error))
            return
        self._recording = True
        self._choose.setEnabled(False)
        self._script_switch.setEnabled(False)
        self._meter.show()
        self._tick.start()
        self._follow_recording()

    def _follow_recording(self) -> None:
        seconds = self._recorder.seconds
        self._record.setText(f"Stop  {seconds:.0f} s")
        self._meter.set_level(self._recorder.level)
        if seconds >= MAX_RECORDING:
            self._finish_recording()

    def _finish_recording(self) -> None:
        self._tick.stop()
        samples, rate = self._recorder.stop()
        self._recording = False
        self._record.setText("Record")
        self._choose.setEnabled(True)
        self._script_switch.setEnabled(True)
        self._meter.hide()
        self._add(samples, rate, "My voice", SCRIPTS[self._script_language])

    def _choose_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Choose a clip of the voice", str(Path.home()), AUDIO_FILES)
        if path:
            self.add_file(Path(path))

    def add_file(self, path: Path) -> None:
        self._show_problem("")
        try:
            samples, rate = audio.read_audio(path, max_seconds=90)
        except (audio.AudioError, OSError) as error:
            self._show_problem(str(error))
            return
        self._add(samples, rate, path.stem, "")

    def _add_sample(self) -> None:
        """Chatterbox's own built-in voice, for hearing the models before recording anything."""
        samples, rate = audio.read_audio(SAMPLE_VOICE.with_suffix(".wav"))
        self._add(samples, rate, "Sample voice", SAMPLE_VOICE.with_suffix(".txt").read_text(encoding="utf-8"))

    def _add(self, samples, rate: int, name: str, transcript: str) -> None:
        try:
            reference = audio.prepare_reference(samples, rate)
        except audio.AudioError as error:
            self._show_problem(str(error))
            return
        if reference.shortened:
            reference.warnings.append(f"Only the first {reference.seconds:.0f} s are used.")
            transcript = ""  # the words no longer match the shorter clip
        voice = voices.create(voices.free_name(name), transcript, reference)
        self.reload(select=voice.id)
        if self._is_noisy(voice) and not self._cleaner_missing():
            self._clean_up(self.voice)
        if not transcript and self._can_listen():
            self._auto_fill()

    # ----- cleaning -----

    @property
    def cleaning(self) -> bool:
        """Whether the clip of the chosen voice is about to change."""
        return self.voice is not None and self.voice.id in self._cleaning

    def _is_noisy(self, voice: voices.Voice) -> bool:
        try:
            return cleanup.is_noisy(*audio.read_audio(voice.original))
        except (audio.AudioError, OSError):
            return False

    def _cleaner_missing(self) -> int:
        """How many bytes must be downloaded first."""
        return sum(f.size for f in downloads.missing(catalog.files_of(catalog.CLEANER), paths.models_dir()))

    def _refresh_clean(self, item: str = catalog.CLEANER, done: float = 0, total: float = 0) -> None:
        voice = self.voice
        if voice is None or item != catalog.CLEANER:
            return
        state, note = self._downloader.state(catalog.CLEANER), ""
        if self.cleaning:
            note = " (working…)"
        elif state:
            note = f" (downloading, {done / total:.0%})" if total else " (waiting for the download)"
        elif not voice.cleaned.is_file() and (size := self._cleaner_missing()):
            note = f" ({size / 1e6:.0f} MB download)"
        self._clean.setText("Clean up background noise" + note)
        self._clean.setChecked(voice.clean or self.cleaning or voice.id in self._clean_when_ready)
        self._clean.setEnabled(not self.cleaning)

    def _clean_clicked(self, wanted: bool) -> None:
        voice = self.voice
        self._show_problem("")
        self._clean_when_ready.discard(voice.id)
        if not wanted or voice.cleaned.is_file():
            self._use_cleaned(voice, wanted)
        elif self._cleaner_missing():
            self._clean_when_ready.add(voice.id)
            self._downloader.start(catalog.CLEANER, catalog.files_of(catalog.CLEANER))
            self._refresh_clean()
        else:
            self._clean_up(voice)

    def _use_cleaned(self, voice: voices.Voice, wanted: bool) -> None:
        voice.clean = wanted
        voices.save(voice)
        if self.voice and self.voice.id == voice.id:
            self._show_clip()
            self.changed.emit()

    def _clean_up(self, voice: voices.Voice) -> None:
        self._cleaning.add(voice.id)

        def cleaned(seconds):
            self._cleaning.discard(voice.id)
            if now := self._find(voice.id):
                if seconds is None:
                    self._show_problem("This recording could not be cleaned. It is used as it is.")
                self._use_cleaned(now, seconds is not None)

        processes.listen(self, "clean", voice.original, voice.cleaned, then=cleaned)
        self._refresh_clean()
        self.changed.emit()

    # ----- writing down the words -----

    def _can_listen(self) -> bool:
        return not downloads.missing(catalog.listening_files(), paths.models_dir())

    def _refresh_listen_button(self, *_) -> None:
        state = self._downloader.state(catalog.TRANSCRIBER)
        self._listen.setEnabled(not self._listening and not state)
        if self._listening:
            self._listen.setText("Listening…")
        elif state:
            self._listen.setText("Downloading…" if state == "downloading" else "Waiting to download…")
        elif self._can_listen():
            self._listen.setText("Fill in for me")
        else:
            size = sum(f.size for f in downloads.missing(catalog.listening_files(), paths.models_dir())) / 1e6
            self._listen.setText(f"Fill in for me ({size:.0f} MB download)")

    def _auto_fill(self) -> None:
        self._show_problem("")
        if not self._can_listen():
            self._listen_when_ready = True
            self._downloader.start(catalog.TRANSCRIBER, catalog.listening_files())
            return
        voice = self.voice
        self._listening = voice.id
        self._refresh_listen_button()

        def heard(text):
            self._listening = None
            if text and (now := self._find(voice.id)):
                now.transcript = text
                voices.save(now)
                if self.voice.id == now.id:
                    self._set_words(text)
                    self.changed.emit()
            elif not text:
                self._show_problem("No words could be made out in this clip. Type them in instead.")
            self._refresh_listen_button()

        processes.listen(self, "transcribe", voice.wav, then=heard)

    def _on_download_progress(self, item: str, done: float, total: float) -> None:
        self._refresh_clean(item, done, total)
        if item == catalog.TRANSCRIBER:
            self._listen.setText(f"Downloading… {done / total:.0%}")

    def _on_downloaded(self, item: str) -> None:
        if item == catalog.TRANSCRIBER and self._listen_when_ready:
            self._listen_when_ready = False
            if self.voice and not self.voice.transcript:
                self._auto_fill()
        if item == catalog.CLEANER:
            waiting, self._clean_when_ready = self._clean_when_ready, set()
            for voice in filter(None, map(self._find, waiting)):
                self._clean_up(voice)

    def _on_download_failed(self, item: str, message: str) -> None:
        if item == catalog.TRANSCRIBER:
            self._listen_when_ready = False
            self._show_problem(message)
        if item == catalog.CLEANER:
            self._clean_when_ready.clear()
            self._refresh_clean()
            self._show_problem(message)

    def stop(self) -> None:
        """The window is closing."""
        self._tick.stop()
        self._recorder.stop()
