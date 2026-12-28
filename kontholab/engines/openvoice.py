"""OpenVoice V2 (MyShell): a ready-made voice reads the text, then its sound is exchanged for the clip's.

The reader is MeloTTS, MyShell's own, through sherpa-onnx. It knows English words from a list and
nothing else, so numbers are written out for it, and unknown words are given as sounds.
"""

import os
import re
import tempfile
from pathlib import Path

import numpy as np
import sherpa_onnx
import torch

from .. import audio, english, paths
from .openvoice_net import Converter, Marker

SPEAKER = 4  # "EN-Default": of the five, the one whose words stay clearest
OWN = "qz"  # no English word starts like this, so these can stand for single sounds in the word list
STRESS = {"0": ("a", 8), "1": ("b", 9), "2": ("c", 10)}  # letter in our name, number in the word list


def _name(sound: str) -> str:
    """The word that stands for a sound: AO1 is "qzaob"."""
    return OWN + (sound[:-1].lower() + STRESS[sound[-1]][0] if sound[-1] in STRESS else sound.lower())


def _entry(sound: str) -> str:
    plain, tone = (sound[:-1], STRESS[sound[-1]][1]) if sound[-1] in STRESS else (sound, 7)
    return f"{_name(sound)} {plain.lower()} {tone}\n"


def readable(text: str, known: set[str]) -> str:
    """The text in words that are `known`, and in names of sounds for all other words."""

    def word(match: re.Match) -> str:
        stem, ending = match.group(1), match.group(2) or ""
        if (stem + ending).lower() in known or (stem.isupper() and len(stem) < 5):  # GPT is said letter by letter
            return stem + ending
        return " ".join(map(_name, english.sounds_of(stem.lower()) + (("Z",) if ending == "'s" else ())))

    text = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", english.speakable(text))  # YouTube, ChatGPT
    return re.sub(r"([A-Za-z]+)('[A-Za-z]+)?", word, text)


class Engine:
    rate = 22_050
    speed = 1.0  # the reader's own: any change made to the speech later would destroy the mark

    def __init__(self, device: str):
        self.device = "cpu"  # a few seconds of work: the Apple GPU would save next to nothing
        folder = paths.models_dir()
        self._reader = self._load_reader(folder / "melo-tts-en")
        self._readers_voice = torch.load(folder / "openvoice-v2/base_speakers/ses/en-default.pth", weights_only=True)
        self._converter = Converter(folder / "openvoice-v2/converter")
        self._marker = Marker(next((folder / "wavmark").glob("*.pkl")))

    def _load_reader(self, folder: Path) -> sherpa_onnx.OfflineTts:
        words = (folder / "lexicon.txt").read_text(encoding="utf-8")
        self._known = {line.split(" ", 1)[0] for line in words.splitlines()}
        with tempfile.TemporaryDirectory() as own:
            lexicon = Path(own) / "lexicon.txt"
            words = words.rstrip("\n") + "\n" + "".join(map(_entry, english.SOUNDS))
            lexicon.write_text(words, encoding="utf-8", newline="\n")
            config = sherpa_onnx.OfflineTtsConfig(
                model=sherpa_onnx.OfflineTtsModelConfig(
                    vits=sherpa_onnx.OfflineTtsVitsModelConfig(
                        model=str(folder / "model.onnx"), lexicon=str(lexicon), tokens=str(folder / "tokens.txt")
                    ),
                    num_threads=min(4, os.cpu_count() or 2),
                    provider="cpu",
                )
            )
            if not config.validate():
                raise RuntimeError("OpenVoice V2 files are incomplete.")
            return sherpa_onnx.OfflineTts(config)

    def set_voice(self, wav: str, transcript: str) -> None:
        self._voice = self._converter.voice_of(*audio.read_audio(wav))

    def say(self, text: str, language: str, tick) -> np.ndarray:
        text = readable(text, self._known)
        if not re.search("[A-Za-z]", text):  # only dots, or another alphabet
            return np.zeros(0, np.float32)
        spoken = self._reader.generate(text, sid=SPEAKER, speed=self.speed)
        samples = np.asarray(spoken.samples, np.float32)
        tick(0.7)
        samples = self._converter.convert(samples, spoken.sample_rate, self._readers_voice, self._voice)
        # The mark can only be found again at the very start, so what the app trims must go first.
        return self._marker.mark(audio.trimmed(samples, self.rate))
