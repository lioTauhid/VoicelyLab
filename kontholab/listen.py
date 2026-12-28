"""The ears of the app: which words are spoken in a clip, and how alike two voices are.

    python -m kontholab.listen match <reference.wav> <result.wav>   how alike the two voices are
    python -m kontholab.listen transcribe <clip.wav>                the words spoken in a clip
    python -m kontholab.listen clean <recording.wav> <new.wav>      a copy without noise and long pauses

A model process also listens to its own work with Checker, and speaks a piece again when words are wrong.
"""

import json
import os
import re
import sys
import unicodedata
from dataclasses import dataclass

import numpy as np

from . import audio, bangla, catalog, cleanup, downloads, english, paths, text

RATE = 16_000  # what every model here listens at
THREADS = min(4, os.cpu_count() or 2)
LONGEST = 12.0  # seconds; longer clips are heard in parts
PAUSE = 0.3  # seconds of quiet between two phrases
SILENCE = np.zeros(RATE // 2, np.float32)  # without some around the speech, the first word gets lost


def _load(path: str) -> np.ndarray:
    samples, rate = audio.read_audio(path)
    return audio.resample(samples, rate, RATE)


def installed(item: str) -> bool:
    return not downloads.missing(catalog.files_of(item), paths.models_dir())


# ----- voices -----


class Voices:
    """Compares voices with a speaker recognition model."""

    def __init__(self):
        import sherpa_onnx

        model = paths.models_dir() / catalog.SPEAKER_CHECK / "wespeaker_en_voxceleb_resnet34_LM.onnx"
        self._extractor = sherpa_onnx.SpeakerEmbeddingExtractor(
            sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(model), num_threads=THREADS)
        )

    def print_of(self, samples: np.ndarray) -> np.ndarray:
        stream = self._extractor.create_stream()
        stream.accept_waveform(RATE, samples)
        stream.input_finished()
        vector = np.array(self._extractor.compute(stream))
        return vector / np.linalg.norm(vector)


def voice_match(first: str, second: str) -> float:
    """Cosine similarity of two speaker embeddings (1.0 is identical)."""
    voices = Voices()
    return float(voices.print_of(_load(first)) @ voices.print_of(_load(second)))


# ----- words -----


class _AnyLanguage:
    """Omnilingual ASR: 1600 languages, each written in its own letters."""

    def __init__(self):
        import sherpa_onnx

        folder = paths.models_dir() / catalog.TRANSCRIBER
        self._recognizer = sherpa_onnx.OfflineRecognizer.from_omnilingual_asr_ctc(
            model=str(folder / "model.int8.onnx"), tokens=str(folder / "tokens.txt"), num_threads=THREADS
        )

    def hear(self, samples: np.ndarray) -> str:
        return _joined(map(self._hear, _short(samples)))

    def timed(self, samples: np.ndarray) -> list[tuple[str, float]]:
        return _timed(self._hear, _short(samples))

    def _hear(self, samples: np.ndarray):
        stream = self._recognizer.create_stream()
        stream.accept_waveform(RATE, np.concatenate([SILENCE, samples, SILENCE]))
        self._recognizer.decode_stream(stream)
        return stream.result


class _Bangla:
    """Vosk's small Bangla model: fewer wrong letters in Bangla than the one above, and much faster."""

    def __init__(self):
        import sherpa_onnx

        folder = paths.models_dir() / catalog.TRANSCRIBER_BN
        self._recognizer = sherpa_onnx.OnlineRecognizer.from_transducer(
            tokens=str(folder / "tokens.txt"),
            encoder=str(folder / "encoder.onnx"),
            decoder=str(folder / "decoder.onnx"),
            joiner=str(folder / "joiner.onnx"),
            decoding_method="modified_beam_search",
            num_threads=THREADS,
        )

    def hear(self, samples: np.ndarray, noisy: bool = False) -> str:
        return _joined(map(self._hear, self._parts(samples, noisy)))

    def timed(self, samples: np.ndarray) -> list[tuple[str, float]]:
        return _timed(self._hear, self._parts(samples, noisy=True))

    def _parts(self, samples: np.ndarray, noisy: bool) -> list[np.ndarray]:
        # After a long pause it can miss a whole sentence, so it hears one phrase at a time.
        return [part for phrase in _phrases(samples, noisy) for part in _short(phrase)]

    def _hear(self, samples: np.ndarray):
        stream = self._recognizer.create_stream()
        stream.accept_waveform(RATE, np.concatenate([SILENCE, samples, SILENCE, SILENCE]))
        stream.input_finished()
        while self._recognizer.is_ready(stream):
            self._recognizer.decode_stream(stream)
        return self._recognizer.get_result_all(stream)


def _joined(results) -> str:
    return " ".join(filter(None, (result.text.strip() for result in results)))


def _timed(hear, parts: list[np.ndarray]) -> list[tuple[str, float]]:
    """Every bit of a word that is heard, and at which second of the clip."""
    found, start = [], -len(SILENCE)
    for part in parts:
        result = hear(part)
        found += [(token, start / RATE + at) for token, at in zip(result.tokens, result.timestamps)]
        start += len(part)
    return found


def _phrases(samples: np.ndarray, noisy: bool = False) -> list[np.ndarray]:
    """The clip cut in the middle of every pause, into phrases of at least one second.

    With noise behind the voice no moment is really quiet. `noisy` also takes for a pause what is hardly
    louder than the quietest moments, and so finds some that are none."""
    levels = audio.frame_levels(samples, RATE)
    step = int(RATE * 0.02)
    lowest, loudest = np.percentile(levels, (5, 95))
    limit = max(loudest - 25, min(lowest + 6, loudest - 12)) if noisy else loudest - 25
    quiet = np.concatenate([[False], levels < limit, [False]])
    edges = np.flatnonzero(np.diff(quiet.astype(int))).reshape(-1, 2)  # where each quiet stretch starts, ends
    phrases, start = [], 0
    for first, last in edges:
        cut = (first + last) // 2 * step
        if (last - first) * step >= PAUSE * RATE and cut - start >= RATE:
            phrases.append(samples[start:cut])
            start = cut
    return [*phrases, samples[start:]]


def _short(samples: np.ndarray) -> list[np.ndarray]:
    """The clip in parts of at most LONGEST seconds, each cut in the quietest moment of its second half."""
    parts, size, around = [], int(LONGEST * RATE), RATE // 5
    while len(samples) > size:
        power = np.convolve(samples[size // 2 : size] ** 2, np.ones(around), mode="valid")
        cut = size // 2 + int(power.argmin()) + around // 2
        parts.append(samples[:cut])
        samples = samples[cut:]
    return [*parts, samples]


def transcribe(path: str) -> str:
    samples = _load(path)
    words = _AnyLanguage().hear(samples)
    if text.guess_language(words) == "bn" and installed(catalog.TRANSCRIBER_BN):
        return _Bangla().hear(samples) or words
    return words


# ----- a clip and its words -----


def only_its_words(samples: np.ndarray, rate: int, words: str) -> np.ndarray:
    """The clip without anything that is said before or after `words`.

    A recording is cut after 15 seconds, often a word or two into the next sentence. A model that is told the
    words of its clip then takes the first words of the new text for those, and leaves them out."""
    language = text.guess_language(words)
    if not can_check(language):
        return samples
    recognizer = _Bangla() if language == "bn" else _AnyLanguage()
    tokens = recognizer.timed(audio.resample(samples, rate, RATE))
    heard = [(letter, at) for token, at in tokens for letter in letters(token, language)]
    wanted, spoken = letters(words, language), "".join(letter for letter, _ in heard)
    late = _too_much(wanted, spoken)
    early = _too_much(wanted[::-1], spoken[::-1])
    if late:
        samples = _ended(samples[: _gap(samples, rate, heard[-late - 1][1], heard[-late][1])], rate)
    if early:
        samples = samples[_gap(samples, rate, heard[early - 1][1], heard[early][1]) :]
    return samples


def _too_much(wanted: str, heard: str) -> int:
    """How many letters were heard after the end of the wanted text: none, or at least a short word.

    Only when that end itself was clearly heard. Else the rest may be the wanted words, heard wrongly."""
    wrong = _wrong_so_far(wanted, heard)
    fits = min(range(len(wrong)), key=lambda count: (wrong[count], -count))
    extra = len(heard) - fits
    ending = wrong_letters(wanted[-8:], heard[max(0, fits - 8) : fits])
    return extra if extra >= 3 and ending <= 2 < fits else 0


def _gap(samples: np.ndarray, rate: int, before: float, after: float) -> int:
    """Where it is quietest between two moments."""
    first, last = int(before * rate), int((after + 0.05) * rate)
    size = int(rate * 0.04)
    power = np.convolve(samples[first:last] ** 2, np.ones(size), mode="valid")
    return first + size // 2 + int(power.argmin()) if len(power) else last


def _ended(samples: np.ndarray, rate: int) -> np.ndarray:
    """The clip with a last word that fades out into a moment of silence, as at the end of a sentence."""
    fade = np.linspace(1, 0, int(rate * 0.02), dtype=np.float32)
    samples = samples.copy()
    samples[-len(fade) :] *= fade
    return np.concatenate([samples, np.zeros(rate // 5, np.float32)])


# ----- checking the app's own speech -----

# So many letters, and one more per hundred, may be heard differently in a part that still counts as right.
# Measured on short sentences of about 66 letters: with every word right it was at most 1 in Bangla and 2 in
# English, where the recogniser is less sure; with one word wrong it was at least 2 and 3.
SPARE = {"bn": 1, "en": 2}
ANYTHING = "*"  # stands for a word in other letters, which a recogniser writes its own way
OTHER_LETTERS = {"bn": re.compile("[^\u0980-\u09ff]+"), "en": re.compile("[^a-z0-9]+")}


@dataclass(frozen=True)
class Heard:
    wrong: int  # letters heard differently
    letters: int  # letters in the text
    right: bool
    match: float  # how alike the voice is

    @property
    def score(self) -> float:
        """For choosing between two parts with wrong words: 2 letters in 100 count as much as 0.1 of voice match."""
        return self.match - 5 * self.wrong / max(1, self.letters)


def can_check(language: str) -> bool:
    """Only languages whose numbers can be written out as words: others would look wrong when they are right."""
    needed = (catalog.TRANSCRIBER_BN if language == "bn" else catalog.TRANSCRIBER, catalog.SPEAKER_CHECK)
    return language in SPARE and all(map(installed, needed))


def letters(words: str, language: str) -> str:
    """Only what can be heard: no signs, no capitals, numbers as words."""
    words = (bangla if language == "bn" else english).speakable(words)
    kept = (c for c in unicodedata.normalize("NFC", words.lower()) if unicodedata.category(c)[0] in "LMN")
    return OTHER_LETTERS[language].sub(ANYTHING, "".join(kept))


def wrong_letters(wanted: str, heard: str) -> int:
    """How many letters must change to get from what was heard to what was wanted."""
    return _wrong_so_far(wanted, heard)[-1]


def _wrong_so_far(wanted: str, heard: str) -> list[int]:
    """The same for the first 0, 1, 2... letters of what was heard, up to all of them."""
    row = list(range(len(heard) + 1))
    for letter in wanted:
        anything = letter == ANYTHING
        last, row[0] = row[0], row[0] + (not anything)
        for j, other in enumerate(heard, 1):
            if anything:
                row[j] = min(row[j], row[j - 1])
            else:
                last, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, last + (letter != other))
    return row


class Checker:
    """Tells whether a spoken part has the right words, and how alike its voice is."""

    def __init__(self, reference: str, language: str):
        self._language = language
        self._recognizer = _Bangla() if language == "bn" else _AnyLanguage()
        self._voices = Voices()
        self._wanted = self._voices.print_of(_load(reference))

    def check(self, samples: np.ndarray, rate: int, words: str) -> Heard:
        wanted = letters(words, self._language)
        count = len(wanted.replace(ANYTHING, ""))
        # Trimmed as in the finished result: from a breath at the very end the recogniser makes a word.
        samples = audio.resample(audio.trimmed(samples, rate), rate, RATE)
        if len(samples) < RATE // 5:
            return Heard(count, count, count == 0, 0.0)
        limit = SPARE[self._language] + count / 100
        wrong = wrong_letters(wanted, letters(self._recognizer.hear(samples), self._language))
        if wrong > limit and self._language == "bn":  # perhaps a pause full of noise hid a sentence
            again = self._recognizer.hear(samples, noisy=True)
            wrong = min(wrong, wrong_letters(wanted, letters(again, self._language)))
        match = float(self._voices.print_of(samples) @ self._wanted)
        return Heard(wrong, count, wrong <= limit, match)


if __name__ == "__main__":
    task, *files = sys.argv[1:]
    print(json.dumps({"match": voice_match, "transcribe": transcribe, "clean": cleanup.clean}[task](*files)))
