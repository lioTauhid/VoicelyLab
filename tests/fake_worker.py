"""Stands in for a voice model: the real worker process around an engine that only hums."""

import os
import time

import numpy as np
import soundfile as sf
import torch

from kontholab import acting, engines, worker


class Changer:
    """Stands in for the voice changer: hums for as long as the clip it is given."""

    sr = 24_000

    def set_target_voice(self, wav):
        assert os.path.isfile(wav)

    def generate(self, wav):
        time.sleep(0.05)
        return torch.from_numpy(0.2 * np.sin(np.arange(int(sf.info(wav).duration * self.sr)) * 0.05)).float()[None]


class Engine:
    rate = 24_000

    def __init__(self, device):
        self.device = device
        print("a library that prints to standard output")

    def set_voice(self, wav, transcript):
        assert os.path.isfile(wav)

    def say(self, text, language, tick):
        if "crash" in text:
            os._exit(9)
        if "error" in text:
            raise RuntimeError("this text cannot be spoken")
        if "nothing" in text:
            return np.zeros(0, np.float32)
        for step in range(5):
            time.sleep(1 if "slow" in text else 0.01)
            tick((step + 1) / 5)
        return (0.3 * np.sin(np.arange(24_000) * 0.05)).astype(np.float32)


if __name__ == "__main__":
    engines.create = lambda model_id, device: Engine(device)
    acting._changer = lambda device: Changer()
    worker.main()
