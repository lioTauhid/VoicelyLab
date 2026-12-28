"""The user's voices: which one is chosen, adding one, and the work done on their recordings.

There is nothing to see here. The sidebar, Clone, New voice and All voices show the same voices, so
they all ask this one place.
"""

import time
from pathlib import Path

import numpy as np
from PySide6.QtCore import QObject, Signal

from .. import audio, catalog, cleanup, results, voices
from . import processes

BUILT_IN = Path(__file__).parent.parent / "sample_voice"  # .wav and .txt: the voice Chatterbox comes with


class Library(QObject):
    listed = Signal()  # a voice came, went or got another name, or another one is chosen
    updated = Signal(str)  # id of a voice: its clip, its words, or the work on them
    problem = Signal(str, str)  # id of a voice, message for the user

    def __init__(self, downloader: processes.Downloader, chosen: str = ""):
        super().__init__(downloader.parent())
        voices.drop_drafts()
        self.voices = voices.load_all()[::-1]  # the newest first
        self.draft: voices.Voice | None = None  # a new one that is not saved yet
        self.voice = self.find(chosen) or next(iter(self.voices), None)  # the chosen one
        self.cleaner = processes.Package(downloader, catalog.CLEANER, catalog.files_of(catalog.CLEANER))
        self.listener = processes.Package(downloader, catalog.TRANSCRIBER, catalog.listening_files())
        self._cleaning: set[str] = set()  # ids, like all of these
        self._clean_when_ready: set[str] = set()
        self._listening: set[str] = set()
        self._listen_when_ready: set[str] = set()
        self._noisy: dict[str, bool] = {}
        self._shapes: dict[str, np.ndarray] = {}
        self.cleaner.arrived.connect(self._on_cleaner)
        self.cleaner.failed.connect(lambda message: self._on_missing(self._clean_when_ready, message))
        self.listener.arrived.connect(self._on_listener)
        self.listener.failed.connect(lambda message: self._on_missing(self._listen_when_ready, message))

    # ----- the list -----

    def find(self, voice_id: str) -> voices.Voice | None:
        """The voice as it is now, or None if it was deleted in the meantime."""
        return next((voice for voice in [*self.voices, self.draft] if voice and voice.id == voice_id), None)

    def source_of(self, run: results.Run) -> voices.Voice | None:
        """The voice that samples were made with, if it is still here."""
        if run.voice_id:
            return self.find(run.voice_id)
        name = run.voice.removesuffix(", cleaned")  # made before runs knew more than the name
        return next((voice for voice in self.voices if voice.name == name), None)

    def choose(self, voice: voices.Voice | None) -> None:
        self.voice = voice
        self.listed.emit()

    def rename(self, voice: voices.Voice, name: str) -> None:
        if name.strip() and name != voice.name:
            voice.name = name
            self._store(voice)
            self.listed.emit()

    def set_words(self, voice: voices.Voice, words: str) -> None:
        words = " ".join(words.split())
        if words != voice.transcript:
            voice.transcript = words
            self._store(voice)
            self.updated.emit(voice.id)

    def mark_used(self, voice: voices.Voice) -> None:
        voice.used = time.time()
        self._store(voice)
        self.updated.emit(voice.id)

    def delete(self, voice: voices.Voice) -> None:
        voices.delete(voice)
        self.voices = [other for other in self.voices if other.id != voice.id]
        if self.voice is voice:
            self.voice = next(iter(self.voices), None)
        self.listed.emit()

    def _store(self, voice: voices.Voice) -> None:
        if voice is not self.draft:
            voices.save(voice)

    # ----- adding a voice -----

    def start_draft(self, samples: np.ndarray, rate: int, name: str, words: str) -> audio.Reference:
        """Make a new voice to look over first. Raises AudioError when the recording cannot be used."""
        reference = audio.prepare_reference(samples, rate)
        if reference.shortened:
            words = ""  # they no longer match the shorter clip
        self.drop_draft()
        voice = self.draft = voices.draft(voices.free_name(name), words, reference)
        if self.is_noisy(voice) and not self.cleaner.missing:
            self._clean_up(voice)
        if not words and not self.listener.missing:
            self.fill_in(voice)
        return reference

    def keep_draft(self, name: str) -> None:
        voice, self.draft = self.draft, None
        voice.name = name
        self._add(voice)

    def drop_draft(self) -> None:
        voice, self.draft = self.draft, None
        if voice is not None:
            voices.delete(voice)

    def add_built_in(self) -> None:
        """For hearing the models before recording anything."""
        reference = audio.prepare_reference(*audio.read_audio(BUILT_IN.with_suffix(".wav")))
        words = BUILT_IN.with_suffix(".txt").read_text(encoding="utf-8")
        self._add(voices.create(voices.free_name("Built-in voice"), words, reference))

    def _add(self, voice: voices.Voice) -> None:
        voices.save(voice)
        self.voices.insert(0, voice)
        self.choose(voice)

    # ----- about the recording -----

    def is_noisy(self, voice: voices.Voice) -> bool:
        if voice.id not in self._noisy:
            try:
                self._noisy[voice.id] = bool(cleanup.is_noisy(*audio.read_audio(voice.original)))
            except (audio.AudioError, OSError):
                self._noisy[voice.id] = False
        return self._noisy[voice.id]

    def advice(self, voice: voices.Voice) -> list[str]:
        """What could make the samples worse."""
        # An earlier version kept this with the warnings, but it is no reason to record again.
        found = [warning for warning in voice.warnings if not warning.startswith("Only the first ")]
        if voice.wav == voice.original and not self.is_cleaning(voice) and self.is_noisy(voice):
            found.append("There is noise behind the voice. The samples will have it too, unless you clean it up.")
        return found

    def shape(self, voice: voices.Voice) -> np.ndarray:
        """Eight bars that stand for the voice next to its name: the liveliest part of its waveform."""
        if voice.id not in self._shapes:
            try:
                samples, _ = audio.read_audio(voice.original)
            except (audio.AudioError, OSError):
                samples = np.zeros(0, np.float32)
            bars = audio.waveform_bars(samples, 90)
            start = max(range(len(bars) - 7), key=lambda place: np.abs(np.diff(bars[place : place + 8])).sum())
            self._shapes[voice.id] = bars[start : start + 8] / max(0.01, bars[start : start + 8].max())
        return self._shapes[voice.id]

    # ----- cleaning -----

    def is_cleaning(self, voice: voices.Voice) -> bool:
        """Whether its clip is about to change."""
        return voice.id in self._cleaning

    def wants_clean(self, voice: voices.Voice) -> bool:
        return voice.clean or self.is_cleaning(voice) or voice.id in self._clean_when_ready

    def clean(self, voice: voices.Voice, wanted: bool) -> None:
        """Copy the voice from the recording without its noise, or from the recording as it is."""
        self._clean_when_ready.discard(voice.id)
        if not wanted or voice.cleaned.is_file():
            self._use_cleaned(voice, wanted)
        elif self.cleaner.missing:
            self._clean_when_ready.add(voice.id)
            self.cleaner.fetch()
            self.updated.emit(voice.id)
        else:
            self._clean_up(voice)

    def _use_cleaned(self, voice: voices.Voice, wanted: bool) -> None:
        voice.clean = wanted
        self._store(voice)
        self.updated.emit(voice.id)

    def _clean_up(self, voice: voices.Voice) -> None:
        self._cleaning.add(voice.id)
        self.updated.emit(voice.id)

        def cleaned(seconds):
            self._cleaning.discard(voice.id)
            if now := self.find(voice.id):
                self._use_cleaned(now, seconds is not None)
                if seconds is None:
                    self.problem.emit(voice.id, "This recording could not be cleaned. It is used as it is.")

        processes.listen(self, "clean", voice.original, voice.cleaned, then=cleaned)

    def _on_cleaner(self) -> None:
        waiting, self._clean_when_ready = self._clean_when_ready, set()
        for voice in filter(None, map(self.find, waiting)):
            self._clean_up(voice)

    # ----- writing down the words -----

    def is_listening(self, voice: voices.Voice) -> bool:
        return voice.id in self._listening

    def fill_in(self, voice: voices.Voice) -> None:
        """Write down what is said in the clip."""
        if self.listener.missing:
            self._listen_when_ready.add(voice.id)
            self.listener.fetch()
            return
        self._listening.add(voice.id)
        self.updated.emit(voice.id)

        def heard(words):
            self._listening.discard(voice.id)
            if now := self.find(voice.id):
                self.set_words(now, words or now.transcript)
                self.updated.emit(voice.id)
                if not words:
                    self.problem.emit(voice.id, "No words could be made out in this clip. Type them in instead.")

        processes.listen(self, "transcribe", voice.wav, then=heard)

    def _on_listener(self) -> None:
        waiting, self._listen_when_ready = self._listen_when_ready, set()
        for voice in filter(None, map(self.find, waiting)):
            if not voice.transcript:  # nobody typed them in the meantime
                self.fill_in(voice)

    def _on_missing(self, waiting: set[str], message: str) -> None:
        """A download that voices were waiting for has failed."""
        ids = list(waiting)
        waiting.clear()
        for voice_id in ids:
            self.updated.emit(voice_id)
            self.problem.emit(voice_id, message)
