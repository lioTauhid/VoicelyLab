"""All models: what each one is for, its licence, and downloading or deleting it."""

from PySide6.QtWidgets import QHBoxLayout, QWidget

from .. import catalog
from . import widgets
from .models import Models, progress_words
from .widgets import Button, Confirm, IconButton, Segmented, column, head, label, panel, strip

SHOWN = {
    "All": lambda model: True,
    "Bangla": lambda model: model.speaks("bn"),
    "Commercial use": lambda model: model.commercial,
}


class ModelLine(QWidget):
    def __init__(self, model: catalog.Model, models: Models):
        super().__init__()
        self.model = model
        self._models, self._package = models, models.packages[model.id]
        self._size = widgets.size(sum(file.size for file in model.files))

        about, rights = column(), column()
        about.addStretch(1)
        about.addWidget(label(model.name, "label", wrap=True))
        about.addWidget(label(model.short, "caption", wrap=True))
        about.addStretch(1)
        rights.addStretch(1)
        rights.addWidget(label(model.licence, "caption", wrap=True))
        rights.addWidget(
            label("Commercial use allowed", "caption", wrap=True)
            if model.commercial
            else label("Not for commercial use", "caption", "warn", wrap=True)
        )
        rights.addStretch(1)
        self.download = Button("", icon="save")
        self.download.clicked.connect(lambda: models.fetch(model))
        self._bar = widgets.progress_bar(f"Downloading {model.name}")
        self._state = label(role="caption", wrap=True)
        self._cancel = Button("Cancel", "link")
        self._cancel.setAccessibleName(f"Cancel the download of {model.name}")
        self._cancel.clicked.connect(self._package.cancel)
        self.delete = IconButton("trash", f"Delete {model.name}")
        self.delete.clicked.connect(self._ask_first)
        self._here = label("Downloaded", "caption", "good")
        action = QWidget()
        action.setFixedWidth(196)
        steps = column(action, gap=4)
        steps.addWidget(self.download)
        steps.addWidget(self._bar)
        words = column()
        words.addWidget(self._here)
        words.addWidget(self._state)
        self._end = strip(gap=4)
        self._end.layout().addLayout(words, 1)
        self._end.layout().addWidget(self._cancel)
        self._end.layout().addWidget(self.delete)
        steps.addWidget(self._end)

        self._facts = QWidget()
        table = QHBoxLayout(self._facts)
        table.setContentsMargins(0, 0, 0, 0)
        table.setSpacing(16)
        table.addLayout(about, 17)
        table.addWidget(label(model.language_note, "caption", wrap=True), 10)
        table.addLayout(rights, 11)
        table.addWidget(action)
        self.ask = Confirm()
        self.ask.hide()
        self.ask.answered.connect(self._answered)
        self.problem = label(role="caption", tone="bad", wrap=True)
        layout = column(self, (16, 13, 16, 13), 4)
        layout.addWidget(self._facts)
        layout.addWidget(self.ask)
        layout.addWidget(self.problem)
        self.refresh()

    def refresh(self) -> None:
        package = self._package
        missing, state = package.missing, package.state
        locked, name = self._models.is_locked(self.model), self.model.name
        self.download.setVisible(not state and (locked or bool(missing) and self.model.downloadable))
        self.download.set_icon("lock" if locked else "save")
        self.download.setText("Needs Pro" if locked else f"Download {widgets.size(missing)}")
        self.download.setAccessibleName(f"{name} needs Pro" if locked else f"Download {name}, {widgets.size(missing)}")
        self._bar.setVisible(state == "downloading")
        self._bar.setValue(int(package.share * 1000))
        self._end.setVisible(bool(state) or not missing)
        self._cancel.setVisible(bool(state))
        self._here.setVisible(not missing)
        self._state.setText(progress_words(package) if state else self._size)
        self.delete.setVisible(not missing and not state)
        if not missing:
            freed = self._models.freed(self.model)
            self.delete.setEnabled(freed > 0)
            self.delete.set_name(f"Delete {self.model.name}" if freed else "Another model uses the same files")
        self.problem.setText(package.problem)
        self.problem.setVisible(bool(package.problem) and not state)

    def _ask_first(self) -> None:
        size = widgets.size(self._models.freed(self.model))
        after = f"To use it again you would download {size}." if self.model.downloadable else "You cannot get it back."
        self._facts.hide()
        self.ask.ask(f"Delete {self.model.name}? {after}")

    def _answered(self, yes: bool) -> None:
        self.ask.hide()
        self._facts.show()
        if yes:
            self._models.delete(self.model)


class ModelsScreen(QWidget):
    def __init__(self, models: Models):
        super().__init__()
        self.show_only = Segmented("Show", list(SHOWN))
        layout = column(self)
        layout.addWidget(head(label("Models", "title"), 1, self.show_only))
        self.lines = {model.id: ModelLine(model, models) for model in models.all}
        self._rules = {name: widgets.line() for name in self.lines}
        table = panel()
        rows = column(table, (1, 1, 1, 1))
        for name, model_line in self.lines.items():
            rows.addWidget(self._rules[name])
            rows.addWidget(model_line)
        content = QWidget()
        inside = column(content, (24, 0, 24, 24))
        inside.addWidget(table)
        inside.addStretch(1)
        layout.addWidget(widgets.scroll(content), 1)
        self.show_only.changed.connect(self._filter)
        models.changed.connect(self._refresh)
        self._filter("All")

    def _refresh(self) -> None:
        for model_line in self.lines.values():
            model_line.refresh()

    def _filter(self, wanted: str) -> None:
        shown = 0
        for name, model_line in self.lines.items():
            fits = SHOWN[wanted](model_line.model)
            model_line.setVisible(fits)
            self._rules[name].setVisible(fits and shown > 0)
            shown += fits
