"""Pocket TTS (Kyutai) through sherpa-onnx. CPU only; no PyTorch needed."""

import os

import numpy as np
import sherpa_onnx

from .. import audio, paths


class Engine:
    rate = 24_000

    def __init__(self, device: str):
        self.device = "cpu"
        folder = paths.models_dir() / "pocket-tts"
        files = {
            "lm_flow": "lm_flow.onnx",
            "lm_main": "lm_main.onnx",
            "encoder": "encoder.onnx",
            "decoder": "decoder.onnx",
            "text_conditioner": "text_conditioner.onnx",
            "vocab_json": "vocab.json",
            "token_scores_json": "token_scores.json",
        }
        config = sherpa_onnx.OfflineTtsConfig(
            model=sherpa_onnx.OfflineTtsModelConfig(
                pocket=sherpa_onnx.OfflineTtsPocketModelConfig(**{k: str(folder / v) for k, v in files.items()}),
                num_threads=min(4, os.cpu_count() or 2),
                provider="cpu",
            )
        )
        if not config.validate():
            raise RuntimeError("Pocket TTS files are incomplete.")
        self._tts = sherpa_onnx.OfflineTts(config)
        self._options = sherpa_onnx.GenerationConfig()
        self._options.num_steps = 5
        self._options.extra = {"max_reference_audio_len": str(int(audio.MAX_REFERENCE))}

    def set_voice(self, wav: str, transcript: str) -> None:
        self._options.reference_audio, self._options.reference_sample_rate = audio.read_audio(wav)

    def say(self, text: str, language: str, tick) -> np.ndarray:
        def on_audio(samples, progress):
            tick(progress)
            return 1

        result = self._tts.generate(text, self._options, on_audio)
        return np.asarray(result.samples, dtype=np.float32)
