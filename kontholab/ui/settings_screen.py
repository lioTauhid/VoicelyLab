"""Settings: how the app looks, where it works, and what is done to every new sample."""

from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QWidget

from .. import paths
from . import theme, widgets
from .library import Library
from .options import DEVICES, Options
from .widgets import Button, Check, Segmented, Select, column, head, label, panel, row, set_tone


def open_folder(folder: Path) -> None:
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))


class OptionCheck(Check):
    """A box for one yes-or-no choice, wherever it stands."""

    def __init__(self, options: Options, name: str, words: str):
        super().__init__(words)
        self._options, self._name = options, name
        self.clicked.connect(self._clicked)
        options.changed.connect(lambda _: self.refresh())
        self.refresh()

    def _clicked(self, wanted: bool) -> None:
        self._options.put(self._name, wanted)

    def refresh(self) -> None:
        self.setChecked(self._options.on(self._name))


class FinishCheck(OptionCheck):
    def __init__(self, options: Options, words: str):
        super().__init__(options, "finish", words)
        self.setToolTip(
            "Evens out the loudness and adds a little warmth and clarity to every sample.\n"
            "Untick it to hear exactly what each model made."
        )


class WordsCheck(QWidget):
    """Listening to every new sample. It needs its own models, which are fetched when it is first ticked."""

    def __init__(self, options: Options, library: Library, words: str):
        super().__init__()
        self._options, self._listener = options, library.listener
        self.box = Check(words)
        self.box.setToolTip(
            "Listens to each part once it is spoken. If words are wrong, the part is spoken again,\n"
            "up to 3 times, and the best one is kept. For Bangla and English. Takes a little longer."
        )
        self.box.clicked.connect(self._clicked)
        self.note = label(role="caption", wrap=True)
        self.note.setContentsMargins(30, 0, 0, 0)
        layout = column(self)
        layout.addWidget(self.box)
        layout.addWidget(self.note)
        options.changed.connect(lambda _: self.refresh())
        self._listener.changed.connect(self.refresh)
        self.refresh()

    def _clicked(self, wanted: bool) -> None:
        self._options.put("check", wanted)
        if wanted and self._listener.missing:
            self._listener.fetch()
        self.refresh()

    def refresh(self) -> None:
        listener = self._listener
        note = listener.note
        problem = listener.problem if note and not listener.state else ""
        set_tone(self.note, "bad" if problem else "")
        self.note.setText(problem or note[:1].upper() + note[1:])
        self.note.setVisible(bool(note))
        # Without its files it would do nothing, so it is not ticked before they are on their way.
        self.box.setChecked(self._options.on("check") and (not listener.missing or bool(listener.state)))


class SettingsScreen(QWidget):
    def __init__(self, options: Options, library: Library):
        super().__init__()
        self.appearance = Segmented("Appearance", ["Dark", "Light", "Automatic"])
        self.appearance.choose(options.get("appearance"))
        self.appearance.changed.connect(lambda look: options.put("appearance", look))
        options.changed.connect(lambda name: theme.set_appearance(options.get(name)) if name == "appearance" else None)
        self.device = Select("Run on")
        for code, name in DEVICES.items():
            self.device.addItem(name, code)
        self.device.setCurrentIndex(max(0, self.device.findData(options.get("device"))))
        self.device.currentIndexChanged.connect(lambda _: options.put("device", self.device.currentData()))
        self.finish = FinishCheck(options, "On for new samples")
        self.check = WordsCheck(options, library, "On for new samples")
        samples, models = Button("Open folder"), Button("Open folder")
        samples.setAccessibleName("Open the folder of samples")
        models.setAccessibleName("Open the folder of models")
        samples.clicked.connect(lambda: open_folder(paths.results_dir()))
        models.clicked.connect(lambda: open_folder(paths.models_dir()))

        looks = [("Appearance", "Automatic follows your computer’s setting", self.appearance)]
        if len(DEVICES) > 1:
            fast = "The Apple GPU is the fastest choice on this Mac, but it needs more memory"
            looks.append(("Run on", fast, self.device))
        layout = column(self)
        layout.addWidget(head(label("Settings", "title"), 1))
        content = QWidget()
        content.setMaximumWidth(760 + 48)
        inside = column(content, (24, 0, 24, 24), 16)
        inside.addWidget(self._group(looks))
        inside.addWidget(
            self._group(
                [
                    ("Studio finish", "Evens out the loudness and adds a little warmth", self.finish),
                    ("Check the words", "Speaks a part again when words are unclear", self.check),
                ]
            )
        )
        inside.addWidget(
            self._group(
                [
                    ("Samples folder", "Where finished samples are kept", samples),
                    ("Models folder", "Where downloaded models are kept", models),
                ]
            )
        )
        inside.addStretch(1)
        layout.addWidget(widgets.scroll(content), 1)

    @staticmethod
    def _group(choices: list[tuple[str, str, QWidget]]) -> QWidget:
        frame = panel()
        layout = column(frame, (1, 1, 1, 1))
        for place, (name, about, control) in enumerate(choices):
            if place:
                layout.addWidget(widgets.line())
            words = column()
            words.addWidget(label(name, "label"))
            words.addWidget(label(about, "caption", wrap=True))
            choice = row(gap=24, margins=(16, 15, 16, 15))
            choice.addLayout(words, 1)
            choice.addWidget(control)
            layout.addLayout(choice)
        return frame
