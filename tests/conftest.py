import hashlib
import os
import time
import zipfile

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


@pytest.fixture
def wheel():
    """A small library for the runtime, as if it had just been downloaded."""
    from kontholab import paths, runtime

    def make(name: str, version: str, files: dict[str, str]) -> runtime.Library:
        about = f"{name}-{version}.dist-info"
        files = files | {f"{about}/METADATA": f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n"}
        files[f"{about}/RECORD"] = "".join(f"{file},,\n" for file in (*files, f"{about}/RECORD"))
        target = paths.runtime_dir() / "wheels" / f"{name}-{version}-py3-none-any.whl"
        target.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(target, "w") as archive:
            for file, text in files.items():
                entry = zipfile.ZipInfo(file)
                entry.external_attr = (0o755 if file.endswith("tool") else 0o644) << 16
                archive.writestr(entry, text)
        data, unpacked = target.read_bytes(), sum(map(len, files.values()))
        url = f"https://files.example/{target.name}"
        return runtime.Library(name, version, url, len(data), hashlib.sha256(data).hexdigest(), unpacked)

    return make


@pytest.fixture
def stand_ins(monkeypatch):
    """Every model is here, and small stand-ins speak and listen in their place."""
    from kontholab import downloads
    from kontholab.ui import processes

    start = processes._start
    places = {"kontholab.worker": "tests.fake_worker", "kontholab.listen": "tests.fake_listen"}

    def start_stand_in(parent, module, *arguments, log):
        return start(parent, places[module], *arguments, log=log)

    monkeypatch.setattr(processes, "_start", start_stand_in)
    monkeypatch.setattr(downloads, "missing", lambda files, root: [])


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
