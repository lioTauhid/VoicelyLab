"""The first start: what is not on this computer yet, how big it is, and fetching it.

The app comes without the runtime and the models, because they are far bigger than all the rest of it. This window
stands before the main one for as long as nothing can speak without them.
"""

import shutil
import time
from collections import deque

from PySide6.QtCore import QEvent, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QPainter
from PySide6.QtWidgets import QApplication, QGridLayout, QWidget

from .. import APP_NAME, catalog, downloads, paths, runtime
from ..plan import Plan
from . import processes, theme, widgets
from .options import Options
from .widgets import Button, Check, Icon, OneLine, column, label, line, panel, row, set_tone, strip

FIRST_CHOICE = "omnivoice"  # the best one in Bangla, and good in English


def needed(plan: Plan) -> bool:
    """Whether something must be fetched before the app is of any use."""
    return not (runtime.ready() and catalog.ready(plan))


def _of(done: float, total: float) -> str:
    """Such as "1.2 of 3.3 GB"."""
    return f"{done / 1e9:.1f} of {total / 1e9:.1f} GB" if total >= 1e9 else f"{done / 1e6:.0f} of {total / 1e6:.0f} MB"


class Pace:
    """How fast a download goes: by its last seconds, so it follows a connection that changes."""

    SECONDS = 30

    def __init__(self):
        self._seen: deque[tuple[float, float]] = deque()  # when, and how many bytes there were
        self.words = "Connecting…"

    def see(self, done: float, total: float) -> None:
        now = time.monotonic()
        if self._seen and now - self._seen[-1][0] < 1:  # figures that change all the time cannot be read
            return
        self._seen.append((now, done))
        while now - self._seen[0][0] > self.SECONDS:
            self._seen.popleft()
        spent, came = now - self._seen[0][0], done - self._seen[0][1]
        if came > 0 and spent > 3:
            minutes = (total - done) * spent / came / 60
            left = f"{max(1, round(minutes))} min" if minutes < 90 else f"{round(minutes / 60)} h"
            self.words = f"{came / spent / 1e6:.1f} MB a second, about {left} left"
        elif came > 0:
            self.words = "Working out how long it takes…"
        elif spent > self.SECONDS - 5:
            self.words = "Waiting for the connection"


class Part(QWidget):
    """One thing to fetch: what it is, how big, and how far it has come."""

    AFTERWARDS = 0  # what is left to do once it has arrived, as so many bytes more

    def __init__(self, package: processes.Package, name: str, about: str, ticked: bool):
        super().__init__()
        self.package = package
        self.total = self._first = 0  # bytes in all, and how many of them were here before
        self.tick = Check(name, strong=True)
        self.tick.setChecked(ticked)
        self._icon = Icon("save", "ink_muted")
        self._under_way = strip(self._icon, (OneLine(name, "label"), 1), gap=10)
        self.words = label(role="label")
        self.bar = widgets.progress_bar(f"Downloading {name}")
        self.below = column(margins=(30, 0, 0, 0), gap=6)
        self.below.addWidget(label(about, "caption", wrap=True))
        self.below.addWidget(self.bar)
        top = row((self.tick, 1), (self._under_way, 1), self.words)
        top.addStrut(28)  # nothing jumps when one takes the place of the other
        layout = column(self, (16, 10, 16, 14))
        layout.addLayout(top)
        layout.addLayout(self.below)

    def missing(self) -> set[downloads.RemoteFile]:
        return set(downloads.missing(self.package.files, self.package.root))

    def count(self, files: set[downloads.RemoteFile]) -> None:
        """These files are what it takes. Those that another part brings along are not among them."""
        self.total = sum(file.size for file in files)
        self._first = self.total - downloads.left(files, self.package.root)

    @property
    def left(self) -> int:
        """How many bytes were still to come when they were counted."""
        return self.total - self._first

    @property
    def here(self) -> float:
        """How many bytes there are by now."""
        if self.package.state == "downloading" and self.package.total:
            return self.package.done
        return self.total if self.package.complete or self.package.state == "installing" else self._first

    @property
    def done(self) -> float:
        """Out of `total` and AFTERWARDS."""
        return self.here

    def _progress(self) -> tuple[str, float]:
        """In words, and as a share."""
        if self.package.state == "waiting":
            return "Waiting", 0.0
        return _of(self.here, self.total), self.package.share

    def refresh(self, under_way: bool) -> None:
        ready, busy = self.package.complete, self.package.state in ("downloading", "installing")
        self.tick.setVisible(not under_way)
        self._under_way.setVisible(under_way)
        self.bar.setVisible(under_way and busy)
        words, share = self._progress()
        self.bar.setValue(int(share * 1000))
        self._icon.change("check" if ready else "save", "primary_text" if ready or busy else "ink_muted")
        if not under_way:
            words = widgets.size(self.left) if self.left else "Downloaded"
        self.words.setText("Ready" if under_way and ready else words)
        set_tone(self.words, "good" if under_way and ready else "muted")


class RuntimePart(Part):
    """The libraries that the models run on. It can name each of them, and it has to be installed as well."""

    AFTERWARDS = 200_000_000

    def __init__(self, package: processes.Runtime):
        libraries = runtime.libraries()
        room = widgets.size(sum(one.unpacked for one in libraries))
        super().__init__(
            package,
            f"Runtime (PyTorch and {len(libraries) - 1} more libraries)",
            f"Runs the voice models on this computer. Takes about {room} on disk.",
            ticked=True,
        )
        self.tick.set_note("needed")
        self.tick.clicked.connect(lambda: self.tick.setChecked(True))
        self._names = QWidget()
        table = QGridLayout(self._names)
        table.setContentsMargins(0, 4, 0, 0)
        table.setHorizontalSpacing(24)
        table.setVerticalSpacing(0)
        table.setColumnStretch(1, 1)
        for place, one in enumerate(sorted(package.libraries, key=lambda one: -one.size)):
            size = widgets.size(one.size) if one.size >= 1e6 else "under 1 MB"
            column_, row_ = divmod(place, (len(package.libraries) + 1) // 2)
            table.addWidget(label(f"{one.name} {one.version}, {size}", "caption"), row_, column_)
        self.more = Button("", "link")
        self.more.clicked.connect(lambda: self._name_them(self._names.isHidden()))
        self._more_line = strip(self.more, 1)
        self._more_line.layout().setContentsMargins(22, 0, 0, 0)  # its words stand in line with those above
        self.below.addWidget(self._names)
        self.layout().addWidget(self._more_line)
        self._name_them(False)

    def _name_them(self, wanted: bool) -> None:
        self._names.setVisible(wanted)
        self.more.setText("Hide the libraries" if wanted else "Show every library")

    @property
    def done(self) -> float:
        return self.here + self.AFTERWARDS * self.package.installed

    def _progress(self) -> tuple[str, float]:
        if self.package.state != "installing":
            return super()._progress()
        share = self.package.installed
        return f"{'Trying it out' if self.package.step == 'trying' else 'Unpacking'}, {share:.0%}", share

    def refresh(self, under_way: bool) -> None:
        super().refresh(under_way)
        names = not under_way and bool(self.package.libraries)
        self._more_line.setVisible(names)
        self.layout().setContentsMargins(16, 10, 16, 5 if names else 14)
        if under_way:
            self._name_them(False)


class _Mark(QWidget):
    """The app icon."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(56, 56)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        theme.draw_mark(painter, QRectF(self.rect()))


class Setup(QWidget):
    done = Signal()  # the app can be used now; this window closes itself after that

    def __init__(self, plan: Plan):
        super().__init__()
        self._plan = plan
        self.setObjectName("page")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(600, 480)
        theme.set_appearance(Options(self).get("appearance"))
        self.under_way = False
        self._left = False  # for the main window, not just closed
        self._pace = Pace()
        self._clock = QTimer(self, interval=1000, timeout=self._refresh)  # time goes on when nothing arrives too
        self._downloader = processes.Downloader(self)
        self._collect()

        content = QWidget()
        inside = column(content, (32, 0, 32, 24), 14)
        inside.addWidget(self._build_list())
        self._there = label(role="caption", wrap=True)
        inside.addWidget(self._there)
        locked = len(catalog.offered()) - len(self._offered)
        more = f"Pro adds {locked} more voice models, and they can be downloaded later."
        self.locked = label(more, "caption", wrap=True)
        self.locked.setVisible(locked > 0)
        inside.addWidget(self.locked)
        inside.addStretch(1)
        layout = column(self)
        layout.addWidget(self._build_head())
        layout.addWidget(widgets.scroll(content), 1)
        layout.addWidget(line())
        layout.addWidget(self._build_foot())

        for part in self.parts:
            part.tick.toggled.connect(self._count)
            part.package.changed.connect(self._look)
            part.package.failed.connect(self._fail)
        self._count()
        area = self.screen().availableGeometry()
        self.resize(min(760, area.width() - 40), min(640, area.height() - 60))

    # ----- layout -----

    def _collect(self) -> None:
        """What is missing, the most important first. A model is suggested only while there is none."""
        self._offered = [model for model in catalog.offered() if self._plan.opens(model.id)]
        self.runtime = processes.Runtime(self._downloader)
        self.parts: list[Part] = [] if self.runtime.complete else [RuntimePart(self.runtime)]
        self.models: list[Part] = []
        self.others: list[Part] = []  # the models that are not suggested
        suggest = not catalog.ready(self._plan)
        for model in self._offered:
            package = processes.Package(self._downloader, model.id, model.download)
            if package.complete:
                continue
            first = suggest and model.id == FIRST_CHOICE
            about = f"{model.short}. Speaks {model.language_note}."
            about += "" if model.commercial else " Not for commercial use."
            part = Part(package, f"Voice model ({model.name})" if first else model.name, about, ticked=first)
            self.models.append(part)
            (self.parts if first else self.others).append(part)
        self.parts += self.others
        ears = catalog.listening_files() + catalog.files_of(catalog.CLEANER) + catalog.files_of(catalog.SPEAKER_CHECK)
        self.listening = processes.Package(self._downloader, "listening", ears)
        if not self.listening.complete:
            about = "Write down the words of your recording, check every sample, and take out noise."
            self.parts.append(Part(self.listening, "Listening tools", about, ticked=True))

    def _build_head(self) -> QWidget:
        words = column(gap=4)
        words.addWidget(label(f"Set up {APP_NAME}", "title"))
        about = "What makes the voices is too big to come with the app, so it is downloaded once. "
        about += "After that every voice is made on this computer, without the internet."
        words.addWidget(label(about, wrap=True))
        head, mark = QWidget(), _Mark()
        inside = row(mark, gap=20, margins=(32, 28, 32, 22))
        inside.setAlignment(mark, Qt.AlignmentFlag.AlignTop)
        inside.addLayout(words, 1)
        head.setLayout(inside)
        return head

    def _build_list(self) -> QWidget:
        """All parts, one below the other. The models that are not suggested are behind one line."""
        self._open = False
        self.more = Button("", "link")
        self.more.clicked.connect(self._open_others)
        self._more_line = strip(self.more, 1)
        self._more_line.layout().setContentsMargins(38, 6, 16, 6)
        frame = panel()
        rows = column(frame, (1, 1, 1, 1))
        self._rules: dict[QWidget, QWidget] = {}  # the line above each of them
        for part in self.parts:
            for widget in (self._more_line, part) if part in self.others[:1] else (part,):
                self._rules[widget] = line()
                rows.addWidget(self._rules[widget])
                rows.addWidget(widget)
        return frame

    def _build_foot(self) -> QWidget:
        self.problem = label(tone="bad", wrap=True)
        self.remedy = Button("Get it from Microsoft")
        self.remedy.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(self.runtime.remedy)))
        self.bar = widgets.progress_bar("Setting up")
        self.sum = label(role="heading")
        self.note = label(role="caption", wrap=True)
        self.skip = Button(f"Open {APP_NAME}", large=True)
        self.skip.clicked.connect(self._leave)
        self.fetch = Button("", "primary", large=True)
        self.fetch.clicked.connect(self._start)
        self.stop = Button("Stop", icon="stop", large=True)
        self.stop.clicked.connect(self._stop)
        words = column(gap=2)
        words.addWidget(self.sum)
        words.addWidget(self.note)
        last = row(gap=12)
        last.addLayout(words, 1)
        for button in (self.skip, self.fetch, self.stop):
            last.addWidget(button)
        foot = QWidget()
        layout = column(foot, (32, 18, 32, 22), 14)
        layout.addWidget(self.problem)
        layout.addWidget(self.remedy, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self.bar)
        layout.addLayout(last)
        return foot

    # ----- what to fetch -----

    @property
    def chosen(self) -> list[Part]:
        return [part for part in self.parts if part.tick.isChecked()]

    def _count(self, *_) -> None:
        """Find out how much is still to come. Some models share files, and those are counted once."""
        taken: set[downloads.RemoteFile] = set()
        for part in self.chosen:
            part.count(part.missing() - taken)
            taken |= part.missing()
        for part in self.parts:
            if part not in self.chosen:
                part.count(part.missing() - taken)
        self._refresh()

    def _open_others(self) -> None:
        self._open = not self._open
        self._refresh()

    def _start(self) -> None:
        self.problem.setText("")
        self._count()
        self.under_way, self._pace = True, Pace()
        self._clock.start()
        for part in self.chosen:
            if not part.package.complete:
                part.package.fetch()
        # It stands where the other button was: the second half of a double click must not press it.
        self.stop.setEnabled(False)
        QTimer.singleShot(600, lambda: self.stop.setEnabled(True))
        self._refresh()

    def _stop(self) -> None:
        """What has arrived stays, and the next start goes on from there."""
        self.under_way = False
        self._clock.stop()
        for part in self.parts:
            part.package.cancel()
        self._count()

    def _fail(self, message: str) -> None:
        if self.under_way:
            self.problem.setText(message)
            self._stop()

    def _look(self) -> None:
        """Something has changed about a part."""
        if not self.under_way:
            self._count()  # it was stopped, and a little more had arrived by then
        elif all(part.package.complete for part in self.chosen):
            QTimer.singleShot(0, self._leave)  # whoever told about it is not finished yet
        self._refresh()

    def _leave(self) -> None:
        if not self._left:
            self._left = True
            self.done.emit()
            self.close()

    # ----- what is on the screen -----

    def _refresh(self) -> None:
        above = False  # whether a line must part the next one from those above it
        for widget, rule in self._rules.items():
            if widget is self._more_line:
                shown = not self.under_way
            elif self.under_way:
                shown = widget in self.chosen
            else:
                shown = not widget.package.complete and (self._open or widget not in self.others)
            widget.setVisible(shown)
            rule.setVisible(shown and above)
            above = above or shown
        for part in self.parts:
            part.refresh(self.under_way)
        ticked = sum(part.tick.isChecked() for part in self.others)
        count = f"{len(self.others)} more voice model{'s' * (len(self.others) != 1)}"
        self.more.setText("Show fewer models" if self._open else count + f", {ticked} ticked" * (ticked > 0))
        self._show_what_is_there()
        self.problem.setVisible(bool(self.problem.text()))
        self.remedy.setVisible(bool(self.problem.text() and self.runtime.remedy))
        self.bar.setVisible(self.under_way)
        self.stop.setVisible(self.under_way)
        if self.under_way:
            self.fetch.hide()
            self.skip.hide()
            self._show_progress()
        else:
            self._show_sum()

    def _show_what_is_there(self) -> None:
        missing = {part.package.item for part in self.parts if not part.package.complete}
        there = ["the runtime"] if "runtime" not in missing else []
        there += [model.name for model in self._offered if model.id not in missing]
        there += ["the listening tools"] if "listening" not in missing else []
        self._there.setText(f"Already on this computer: {', '.join(there)}.")
        self._there.setVisible(bool(there) and not self.under_way)

    def _show_sum(self) -> None:
        """How much there is to download, and whether it fits on the disk."""
        wanted = [part for part in self.chosen if not part.package.complete]
        left = sum(part.left for part in wanted)
        unpacked = sum(one.unpacked for one in self.runtime.libraries)
        packed = sum(part.left for part in wanted if part.package is self.runtime)  # goes once it is unpacked
        peak, free = left + unpacked + downloads.SPARE_DISK, shutil.disk_usage(paths.models_dir()).free
        speaks = catalog.ready(self._plan) or any(part.tick.isChecked() for part in self.models)
        stopping = any(part.package.state for part in self.parts)
        fits = peak < free
        if stopping:
            note = "Stopping…"
        elif not speaks:
            note = "Tick at least one voice model."
        elif not fits:
            more = widgets.size(peak - free + 1e6)  # rounded, but never to nothing
            note = f"Needs {widgets.size(peak)} of free disk space. Make room for {more} more."
        elif left:
            note = f"Takes about {widgets.size(left - packed + unpacked)} on disk. {widgets.size(free)} is free."
        else:
            note = "The runtime still has to be unpacked and tried out." if wanted else ""
        self.sum.setText(f"{widgets.size(left)} to download" if left else "Nothing left to download")
        self.note.setText(note)
        set_tone(self.note, "bad" if speaks and not fits and not stopping else "")
        self.fetch.setText(f"Download {widgets.size(left)}" if left else "Finish setup")
        self.fetch.setEnabled(bool(wanted) and speaks and fits and not stopping)
        usable = self.runtime.complete and catalog.ready(self._plan)
        self.fetch.setVisible(bool(wanted) or not usable)
        self.skip.setVisible(usable)
        self.skip.setEnabled(not stopping)

    def _show_progress(self) -> None:
        here, total = sum(part.here for part in self.chosen), sum(part.total for part in self.chosen)
        effort = total + sum(part.AFTERWARDS for part in self.chosen)
        self.bar.setValue(int(1000 * sum(part.done for part in self.chosen) / effort) if effort else 1000)
        if here < total:
            self._pace.see(here, total)
            self.sum.setText(f"{_of(here, total)} downloaded")
            self.note.setText(self._pace.words)
        else:
            self.sum.setText("Everything has arrived")
            self.note.setText("The runtime is being unpacked and tried out.")

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow() and not self.under_way:
            self._count()  # perhaps the user made some room on the disk

    def closeEvent(self, event):
        self._clock.stop()
        self._downloader.stop_all()
        processes.end_all(self)
        event.accept()
        if not self._left:
            QTimer.singleShot(0, QApplication.quit)  # not at once, see Window.closeEvent
