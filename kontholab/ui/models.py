"""The voice models: which are on this computer, which are ticked, and the panel beside the text."""

import shutil

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QWidget

from .. import acting, catalog, paths, plan
from ..plan import Plan
from . import widgets
from .options import Options
from .processes import Downloader, Package, Runner
from .widgets import Button, Check, OneLine, column, label, row, strip


class Models(QObject):
    changed = Signal()
    refused = Signal(str, str)  # the plan does not open what was asked for: a title, and what there is instead

    def __init__(self, downloader: Downloader, runner: Runner, options: Options, allowed: Plan):
        super().__init__(downloader.parent())
        self.plan = allowed
        self._runner, self._options = runner, options
        self.all = catalog.offered()
        self.packages = {model.id: Package(downloader, model.id, model.download) for model in self.all}
        self.acting = Package(downloader, "acting", acting.files())  # what a voice needs to have feelings
        for package in (*self.packages.values(), self.acting):
            package.changed.connect(self.changed)

    def set_plan(self, allowed: Plan) -> None:
        self.plan = allowed
        self.changed.emit()

    def is_locked(self, model: catalog.Model) -> bool:
        return not self.plan.opens(model.id)

    def offer(self, model: catalog.Model) -> None:
        self.refused.emit(*plan.about_model(model.name))

    def fetch(self, model: catalog.Model) -> None:
        if self.is_locked(model):
            self.offer(model)
        else:
            self.packages[model.id].fetch()

    def is_ready(self, model: catalog.Model) -> bool:
        return not self.packages[model.id].missing

    def is_ticked(self, model: catalog.Model) -> bool:
        return model.id not in self._options.get("unticked").split()

    def tick(self, model: catalog.Model, wanted: bool) -> None:
        others = [name for name in self._options.get("unticked").split() if name != model.id]
        self._options.put("unticked", " ".join(others if wanted else [*others, model.id]))
        self.changed.emit()

    def _own_packages(self, model: catalog.Model) -> list[str]:
        return catalog.only_needed_by(model, [other for other in self.all if self.is_ready(other)])

    def freed(self, model: catalog.Model) -> int:
        """How many bytes deleting it gives back; 0 when other models use all of its files."""
        return sum(file.size for package in self._own_packages(model) for file in catalog.files_of(package))

    def delete(self, model: catalog.Model) -> None:
        package = self.packages[model.id]
        if self._runner.busy:
            package.problem = "Samples are being made now. Delete it when they are ready."
        else:
            self._runner.unload()  # it may be the one in memory
            try:
                for name in self._own_packages(model):
                    shutil.rmtree(paths.models_dir() / name)
                package.problem = ""
            except OSError as error:
                package.problem = f"It could not be deleted: {error.strerror or error}"
        self.changed.emit()


def progress_words(package: Package) -> str:
    if package.state == "waiting":
        return "Waiting for the other download"
    left = package.time_left
    return f"{package.share:.0%}, {left}" if left else f"{package.share:.0%} of {widgets.size(package.total)}"


class ModelRow(QWidget):
    """One model beside the text: tick it for a sample, or download it first."""

    def __init__(self, model: catalog.Model, models: Models):
        super().__init__()
        self.model = model
        self._models, self._package = models, models.packages[model.id]
        self.ready = False
        self.speaks = True

        self.tick = Check(model.name, strong=True)
        self.tick.setToolTip(model.summary)
        self.tick.setChecked(models.is_ticked(model))
        self.tick.toggled.connect(lambda wanted: models.tick(model, wanted))
        self._name = OneLine(model.name, "label")
        self._name.setContentsMargins(30, 0, 0, 0)
        self._name.setToolTip(model.summary)
        self.download = Button("", icon="save")
        self.download.clicked.connect(lambda: models.fetch(model))
        self._bar = widgets.progress_bar(f"Downloading {model.name}")
        self._state = label(role="caption", wrap=True)
        self._cancel = Button("Cancel", "link")
        self._cancel.setAccessibleName(f"Cancel the download of {model.name}")
        self._cancel.clicked.connect(self._package.cancel)
        self.problem = label(role="caption", tone="bad", wrap=True)

        layout = column(self, (0, 12, 0, 12), 4)
        layout.addLayout(row((self.tick, 1), (self._name, 1), self.download))
        below = column(margins=(30, 0, 0, 0), gap=4)
        below.addWidget(label(model.short, "caption", wrap=True))
        if not model.commercial:
            below.addWidget(label("Not for commercial use", "caption"))
        below.addWidget(self._bar)
        self._under_way = strip((self._state, 1), self._cancel)
        below.addWidget(self._under_way)
        below.addWidget(self.problem)
        layout.addLayout(below)
        self.refresh()

    @property
    def usable(self) -> bool:
        return self.ready and self.speaks

    @property
    def chosen(self) -> bool:
        return self.usable and self.tick.isChecked()

    def refresh(self) -> None:
        package = self._package
        missing, state = package.missing, package.state
        locked = self._models.is_locked(self.model)
        self.ready = not missing and not locked
        self.tick.setVisible(self.ready)
        self._name.setVisible(not self.ready)
        self.download.setVisible(not self.ready and not state and (locked or self.model.downloadable))
        self.download.set_icon("lock" if locked else "save")
        self.download.setText("Pro" if locked else widgets.size(missing))
        name = self.model.name
        self.download.setAccessibleName(f"{name} needs Pro" if locked else f"Download {name}, {widgets.size(missing)}")
        self.download.setToolTip(self.download.accessibleName())
        self._bar.setVisible(state == "downloading")
        self._bar.setValue(int(package.share * 1000))
        self._under_way.setVisible(bool(state))
        self._state.setText(progress_words(package))
        self.problem.setText(package.problem)
        self.problem.setVisible(bool(package.problem) and not state)


class ModelsPanel(QWidget):
    """The models that speak the language of the text. The others are one line that opens."""

    def __init__(self, models: Models):
        super().__init__()
        self.rows = {model.id: ModelRow(model, models) for model in models.all}
        self._lines = {}
        self._language = label(role="caption")
        self._more = Button("", "link")
        self._more.clicked.connect(lambda: self._open(self._others.isHidden()))
        self._others = label(role="caption", wrap=True)
        self._others.setContentsMargins(8, 4, 0, 0)
        self._others.hide()

        around = column(self, (8, 20, 16, 16))
        layout = column(margins=(8, 0, 0, 0))
        layout.addLayout(row((label("Models", "heading"), 1), self._language))
        layout.addSpacing(2)
        layout.addWidget(label("Each ticked model makes one sample.", "caption", wrap=True))
        for name, model_row in self.rows.items():
            self._lines[name] = widgets.line()
            layout.addWidget(self._lines[name])
            layout.addWidget(model_row)
        self._last = widgets.line()
        layout.addWidget(self._last)
        layout.addSpacing(8)
        around.addLayout(layout)
        around.addLayout(row(self._more, 1))  # its own padding hangs out to the left, so its words stand in line
        around.addWidget(self._others)
        around.addStretch(1)
        models.changed.connect(self._refresh)

    def _refresh(self) -> None:
        for model_row in self.rows.values():
            model_row.refresh()

    def set_language(self, language: str) -> None:
        name = catalog.LANGUAGES[language]
        self._language.setText(f"for {name}")
        shown, silent = 0, []
        for model_id, model_row in self.rows.items():
            model_row.speaks = model_row.model.speaks(language)
            model_row.setVisible(model_row.speaks)
            self._lines[model_id].setVisible(model_row.speaks and shown > 0)
            shown += model_row.speaks
            if not model_row.speaks:
                silent.append(model_row.model)
        self._silent = silent, name
        self._others.setText("\n".join(f"{model.name} · {model.language_note}" for model in silent))
        for widget in (self._last, self._more):
            widget.setVisible(bool(silent))
        self._open(bool(silent) and not self._others.isHidden())

    def _open(self, wanted: bool) -> None:
        silent, name = self._silent
        self._others.setVisible(wanted)
        self._more.setText(f"{len(silent)} {'that' if wanted else 'more'} do not speak {name}")
