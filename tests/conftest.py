import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pytest


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    """Every test gets its own empty app folder; the user's voices are never touched."""
    folder = tmp_path / "home"
    folder.mkdir()
    monkeypatch.setenv("KONTHO_HOME", str(folder))
    return folder


@pytest.fixture
def speech():
    """Something with the rhythm of speech: bursts of a buzzing tone with short gaps."""

    def make(seconds: float, rate: int = 24_000, level: float = 0.2, noise: float = 0.0005) -> np.ndarray:
        t = np.arange(int(seconds * rate)) / rate
        tone = sum(np.sin(2 * np.pi * 140 * k * t) / k for k in range(1, 12))
        envelope = np.clip(np.sin(2 * np.pi * 2.3 * t) + 0.35, 0, 1)
        return (level * tone * envelope / 2 + np.random.default_rng(1).normal(0, noise, len(t))).astype(np.float32)

    return make


@pytest.fixture(scope="session")
def app():
    from PySide6.QtWidgets import QApplication

    from kontholab.ui import theme

    application = QApplication.instance() or QApplication([])
    application.setStyle("Fusion")
    theme.apply(application)
    return application


@pytest.fixture
def until(app):
    """Keep the window alive until something becomes true."""

    def wait(condition, seconds: float = 20):
        end = time.monotonic() + seconds
        while not condition():
            assert time.monotonic() < end, "took too long"
            app.processEvents()
            time.sleep(0.005)

    return wait
