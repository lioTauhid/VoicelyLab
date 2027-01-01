"""The app checks itself: VoicelyLab --self-check

packaging/build_app.py asks that of every app it has made, before it is handed on. It finds what is missing inside:
a library, a font, a part of Python. Nothing is downloaded, and the user's own files are not touched.

The answer goes into the file that KONTHO_CHECK names, because a Windows app has no terminal to print to.
"""

import importlib
import os
import pkgutil
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path


def _python() -> str:
    """Parts of Python that need a library of their own. The models' libraries ask for all of them."""
    parts = ("asyncio", "bz2", "ctypes", "decimal", "hashlib", "lzma", "multiprocessing", "sqlite3", "ssl", "uuid")
    for name in (*parts, "xml.parsers.expat", "zoneinfo"):
        importlib.import_module(name)
    return f"Python {sys.version.split()[0]}"


def _sources() -> str:
    import kontholab

    names = [found.name for found in pkgutil.walk_packages(kontholab.__path__, "kontholab.")]
    own = [name for name in names if not name.startswith("kontholab.engines.") and not name.endswith("__main__")]
    for name in own:
        importlib.import_module(name)
    return f"{len(own)} parts of the app"


def _window() -> str:
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtWidgets import QApplication

    from .ui import theme

    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setStyle("Fusion")
    theme.apply(app)
    assert theme.families()[0] == "Anek Bangla", "the font is missing"
    picture = QImage(28, 28, QImage.Format.Format_ARGB32)
    picture.fill(0)
    painter = QPainter(picture)
    theme.draw_mark(painter, QRectF(0, 0, 28, 28))
    painter.end()
    assert picture.pixelColor(14, 14).alpha() == 255, "the logo is missing"
    return f"a window on {app.platformName()}"


def _sound() -> str:
    import av
    import sounddevice

    from . import audio
    from .ui.library import BUILT_IN

    sounddevice.query_devices()
    voice = BUILT_IN.with_suffix(".wav")
    samples, rate = audio.read_audio(voice)
    assert len(audio.resample(samples, rate, 16_000)) > 16_000, "the built-in voice is too short"
    with av.open(str(voice)) as file:  # reads what comes from phones and videos
        assert next(file.decode(audio=0)).samples, "the built-in voice is silent"
    return "sound"


def _web() -> str:
    import ssl

    import requests

    assert ssl.create_default_context(cafile=requests.certs.where()).cert_store_stats()["x509_ca"] > 50
    return "secure downloads"


def _account() -> str:
    from . import paths
    from .account import Account, Session
    from .vault import Vault

    vault, session = Vault(paths.account_dir()), Session("name@example.com", "token")
    Account(vault).sign_in(session)
    assert Account(vault).restore() == session, "a saved sign-in cannot be opened"
    return "a sealed sign-in"


def _runtime() -> str:
    from . import runtime

    assert runtime.libraries(), "there is no list of libraries for this system"
    return f"{len(runtime.libraries())} libraries to download" if runtime.used() else "the models' libraries"


def _processes() -> str:
    """Models run in processes of their own, which start in another way than the window does."""
    from . import paths
    from .ui import processes

    code = "import kontholab.worker; print('works')"
    environment = os.environ | {"PYTHONPATH": str(paths.PROJECT_ROOT), "PYTHONUTF8": "1"}
    command = [processes.python(), "-c", code]
    with tempfile.TemporaryDirectory() as elsewhere:
        done = subprocess.run(command, env=environment, cwd=elsewhere, capture_output=True, text=True, timeout=120)
    assert done.stdout.strip() == "works", done.stderr[-1000:]
    return "processes for the models"


def main() -> int:
    from . import APP_NAME, __version__

    works, answer = True, [f"{APP_NAME} {__version__}"]
    with tempfile.TemporaryDirectory() as home:
        os.environ["KONTHO_HOME"] = home
        for check in (_python, _sources, _window, _sound, _web, _account, _runtime, _processes):
            try:
                answer.append(f"  works: {check()}")
            except Exception:
                works = False
                answer.append(f"  FAILS: {check.__name__.strip('_')}\n{traceback.format_exc()}")
    text = "\n".join(answer) + "\n"
    if "KONTHO_CHECK" in os.environ:
        Path(os.environ["KONTHO_CHECK"]).write_text(text, encoding="utf-8")
    else:
        print(text, end="")
    return 0 if works else 1
