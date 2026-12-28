"""Chatterbox (Resemble AI): expressive English voice cloning, 0.5B parameters."""

from contextlib import contextmanager
from functools import partialmethod

import numpy as np
import torch
from chatterbox.tts import ChatterboxTTS

from .. import paths


@contextmanager
def weights_in_place():
    """Let models use their weights straight from the mapped file, not from a second copy in memory."""
    original = torch.nn.Module.load_state_dict
    torch.nn.Module.load_state_dict = partialmethod(original, assign=True)
    try:
        yield
    finally:
        torch.nn.Module.load_state_dict = original


class Engine:
    settings = dict(cfg_weight=0.5, exaggeration=0.5)
    letters_per_second = 14

    def __init__(self, device: str):
        self.device = device
        self._tts = self._load(device)
        self.rate = self._tts.sr
        self._tokens, self._expected = 0, 1.0
        self._tick = lambda fraction: None
        self._stop = self._tts.t3.hp.stop_speech_token
        self._tts.t3.tfmr.register_forward_hook(self._after_token)
        self._tts.t3.speech_head.register_forward_hook(self._watch_the_end)

    def _load(self, device: str) -> ChatterboxTTS:
        with weights_in_place():
            return ChatterboxTTS.from_local(paths.models_dir() / "chatterbox", device)

    def _text(self, text: str) -> str:
        return text

    def _after_token(self, *_):
        # The model decides when to stop, so this is an estimate that slows down near the end.
        self._tokens += 1
        done = self._tokens / self._expected
        self._tick(0.8 * (done if done < 0.8 else 1 - 0.16 / done))

    def _watch_the_end(self, _layer, _inputs, scores):
        # With some voices the model stops before it has said anything, or talks on without end.
        if self._tokens < 0.4 * self._expected:
            scores[..., self._stop] = -1e4
        elif self._tokens > 3 * self._expected:
            scores[..., self._stop] = 1e4
        return scores

    def set_voice(self, wav: str, transcript: str) -> None:
        self._tts.prepare_conditionals(wav, exaggeration=self.settings["exaggeration"])

    def say(self, text: str, language: str, tick) -> np.ndarray:
        self._tokens, self._tick = 0, tick
        self._expected = max(25.0, 25 * len(text) / self.letters_per_second)  # 25 speech tokens a second
        with torch.inference_mode():
            audio = self._tts.generate(self._text(text), **self.settings)
        if self.device == "mps":
            torch.mps.empty_cache()  # or the memory in use grows with every clip
        return audio.squeeze(0).cpu().numpy().astype(np.float32)
