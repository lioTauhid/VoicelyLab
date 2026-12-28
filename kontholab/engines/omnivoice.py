"""OmniVoice (k2-fsa): a 0.6B diffusion language model that speaks 600+ languages."""

from types import SimpleNamespace

import numpy as np
import torch
from omnivoice import OmniVoice

from .. import paths

STEPS = 32  # the authors' quality setting; 16 is their faster one
CODES = {"ar": "arb"}  # where this model names a language differently


class Engine:
    def __init__(self, device: str):
        self.device = device
        self._model = OmniVoice.from_pretrained(
            str(paths.models_dir() / "omnivoice"),
            device_map=device,
            dtype=torch.float16 if device == "mps" else torch.float32,
        ).eval()
        self.rate = self._model.sampling_rate
        self._prompt = None
        self._calls = 0
        self._tick = lambda fraction: None
        self._padded = self._model.forward
        self._model.forward = self._unpadded

    def _unpadded(self, input_ids, audio_mask, attention_mask):
        """One step of the model, with the same answer in about two thirds of the time.

        Every step asks the model twice: with the voice sample and without it. The original
        does both as one batch, which fills the short half up to the length of the long one.
        """
        longest, answers = input_ids.shape[-1], []
        for row in range(len(input_ids)):
            size = int(attention_mask[row, 0, 0].sum())
            logits = self._padded(
                input_ids=input_ids[row : row + 1, :, :size],
                audio_mask=audio_mask[row : row + 1, :size],
                attention_mask=attention_mask[row : row + 1, :, :size, :size],
            ).logits
            answers.append(torch.nn.functional.pad(logits, (0, 0, 0, longest - size)))
        self._calls += 1
        self._tick(min(1.0, self._calls / STEPS))
        return SimpleNamespace(logits=torch.cat(answers))

    @torch.inference_mode()
    def set_voice(self, wav: str, transcript: str) -> None:
        if not transcript:
            raise ValueError("OmniVoice needs the words spoken in the voice sample.")
        self._prompt = self._model.create_voice_clone_prompt(ref_audio=wav, ref_text=transcript)

    @torch.inference_mode()
    def say(self, text: str, language: str, tick) -> np.ndarray:
        self._calls, self._tick = 0, tick
        audio = self._model.generate(
            text=text,
            language=CODES.get(language, language),
            voice_clone_prompt=self._prompt,
            num_step=STEPS,
        )
        return np.asarray(audio[0], dtype=np.float32)
