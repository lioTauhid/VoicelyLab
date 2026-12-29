"""Kulfi (Sutanshu Raj): Qwen3-TTS, trained further in Bangla and ten more languages of South Asia."""

import unicodedata

from . import qwen3_tts


def _as_learned(text: str) -> str:
    """Bangla has two spellings of three letters in Unicode. The model learned only the one with two characters,
    which is the standard form. It reads the others, those with a single character, as something else."""
    return unicodedata.normalize("NFC", text)


class Engine(qwen3_tts.Engine):
    folder = "qwen3-tts-bangla"
    model, helper = "kulfi-qwen3-tts-1-7b-Q8_0.gguf", "mmproj-kulfi-qwen3-tts-1-7b-F16.gguf"

    def set_voice(self, wav: str, transcript: str) -> None:
        super().set_voice(wav, _as_learned(transcript))

    def say(self, text: str, language: str, tick):
        # llama.cpp only knows the languages of the original. This model sees from the letters which one it is.
        return super().say(_as_learned(text), "en", tick)
