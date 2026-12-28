"""Stands in for a voice model: the real worker process around an engine that only hums."""

import os
import time

import numpy as np

from kontholab import engines, worker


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
    worker.main()
