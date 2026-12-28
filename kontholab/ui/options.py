"""The user's choices, kept in settings.ini."""

import platform
import sys

from PySide6.QtCore import QObject, QSettings, Signal

from .. import paths

# Further from normal than this, the voice itself begins to suffer (see pace.py).
SPEEDS = {"Slow": 0.8, "A little slower": 0.9, "Normal": 1.0, "A little faster": 1.1, "Fast": 1.2}
DEVICES = {"cpu": "CPU"}
if sys.platform == "darwin" and platform.machine() == "arm64":
    DEVICES = {"mps": "Apple GPU"} | DEVICES


class Options(QObject):
    """A choice can stand on more than one screen, so each of them follows `changed`."""

    changed = Signal(str)  # the name of the choice

    _AT_FIRST = {"appearance": "Automatic", "device": "cpu", "speed": "Normal", "finish": "yes", "check": "yes"}

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.file = QSettings(str(paths.data_dir() / "settings.ini"), QSettings.Format.IniFormat, self)

    def get(self, name: str) -> str:
        return self.file.value(name) or self._AT_FIRST.get(name, "")

    def on(self, name: str) -> bool:
        return self.get(name) == "yes"

    def put(self, name: str, value: str | bool) -> None:
        if isinstance(value, bool):
            value = "yes" if value else "no"
        if value != self.get(name):
            self.file.setValue(name, value)
            self.changed.emit(name)
