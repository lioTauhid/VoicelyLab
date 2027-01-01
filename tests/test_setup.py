"""The first start, driven like a user would, with small stand-ins for the libraries and the web."""

import json
import threading
import time
from collections import namedtuple
from dataclasses import astuple

import pytest
from PySide6.QtCore import QEvent, QProcess
from PySide6.QtWidgets import QApplication, QScrollArea

from kontholab import catalog, downloads, paths, runtime
from kontholab.plan import FREE, PRO
from kontholab.ui import processes, setup_screen, widgets

Disk = namedtuple("Disk", "total used free")


class Web:
    """Files arrive at once, but the last half of those in `held` waits. With a `problem` they do not come."""

    def __init__(self):
        self.held, self.problem, self.stash = set(), "", {}

    def download(self, files, root, on_progress, stop: threading.Event):
        todo = downloads.missing(files, root)
        done, total = 0, sum(file.size for file in todo)
        for file in todo:
            on_progress(done + file.size // 2, total)
            while file.folder in self.held:
                if stop.wait(0.005):
                    raise downloads.Cancelled
            if self.problem:
                raise downloads.DownloadError(self.problem)
            target = file.local(root)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(self.stash.get(file.path, b""))
            done += file.size
            on_progress(done, total)


@pytest.fixture
def web(monkeypatch):
    """The files of the models are empty, so being there is all that counts."""
    web = Web()
    monkeypatch.setattr(downloads, "download", web.download)
    monkeypatch.setattr(downloads.RemoteFile, "present", lambda file, root: file.local(root).is_file())
    return web


@pytest.fixture
def first_start(app, web, wheel, monkeypatch):
    """A computer that has nothing yet. Gives a function that opens the window on it."""
    libraries = tuple(wheel(name, "1.0", {f"{name}.py": "x = 1"}) for name in ("alpha", "beta", "gamma"))
    for one in libraries:
        file = one.wheel.local(paths.runtime_dir())
        web.stash[file.name] = file.read_bytes()
        file.unlink()
    monkeypatch.setattr(runtime, "libraries", lambda: libraries)
    monkeypatch.setattr(runtime, "_pythons_own", frozenset)
    monkeypatch.setenv("FAKE_LIBRARIES", json.dumps([astuple(one) for one in libraries]))
    start = processes._start
    monkeypatch.setattr(processes, "_start", lambda parent, _, log: start(parent, "tests.fake_runtime", log=log))
    monkeypatch.setattr(setup_screen.shutil, "disk_usage", lambda folder: Disk(500e9, 400e9, 100e9))
    opened = []

    def open_window(plan=PRO):
        opened.append(setup_screen.Setup(plan))
        opened[-1].show()
        return opened[-1]

    yield open_window
    for window in opened:
        window.close()


def part(window, item):
    return next(part for part in window.parts if part.package.item == item)


def shown(window):
    return [part.package.item for part in window.parts if part.isVisible()]


def size_of(*models, more=()):
    """In bytes, with every file counted once."""
    files = {file for name in models for file in catalog.model(name).download} | set(more)
    return sum(file.size for file in files)


EARS = catalog.listening_files() + catalog.files_of(catalog.CLEANER) + catalog.files_of(catalog.SPEAKER_CHECK)


# ----- what is missing -----


def test_it_says_what_is_missing_and_how_big_it_is(first_start):
    window = first_start()
    assert setup_screen.needed(PRO)
    assert shown(window) == ["runtime", "omnivoice", "listening"]
    assert all(part(window, item).tick.isChecked() for item in shown(window))
    assert part(window, "runtime").tick.text() == "Runtime (PyTorch and 2 more libraries)"
    assert part(window, "omnivoice").words.text() == widgets.size(size_of("omnivoice"))
    wheels = sum(one.size for one in runtime.libraries())
    everything = widgets.size(wheels + size_of("omnivoice", more=EARS))
    assert window.sum.text() == f"{everything} to download" and window.fetch.text() == f"Download {everything}"
    assert window.fetch.isEnabled() and "100.0 GB is free" in window.note.text()
    assert not window.stop.isVisible() and not window.skip.isVisible() and not window.bar.isVisible()


def test_the_libraries_can_be_seen_one_by_one(first_start):
    row = part(first_start(), "runtime")
    names = [label.text() for label in row._names.findChildren(widgets.QLabel)]
    assert sorted(names) == ["alpha 1.0, under 1 MB", "beta 1.0, under 1 MB", "gamma 1.0, under 1 MB"]
    assert row._names.isHidden()
    row.more.click()
    assert row._names.isVisible() and row.more.text() == "Hide the libraries"
    row.tick.click()
    assert row.tick.isChecked()  # nothing works without them


def test_other_models_can_be_chosen(first_start):
    window = first_start()
    others = [model.id for model in catalog.offered() if model.id != "omnivoice"]
    assert window.more.text() == f"{len(others)} more voice models"
    window.more.click()
    assert shown(window) == ["runtime", "omnivoice", *others, "listening"]
    part(window, "omnivoice").tick.click()
    assert not window.fetch.isEnabled() and window.note.text() == "Tick at least one voice model."
    for name in ("chatterbox-bn", "chatterbox-en"):
        part(window, name).tick.click()
    part(window, "listening").tick.click()
    wheels = sum(one.size for one in runtime.libraries())
    assert window.fetch.isEnabled()  # what these two share is counted once
    assert window.fetch.text() == f"Download {widgets.size(wheels + size_of('chatterbox-bn', 'chatterbox-en'))}"
    window.more.click()
    assert shown(window) == ["runtime", "omnivoice", "listening"] and window.more.text().endswith(", 2 ticked")


def test_too_little_room_is_said_before_the_download(first_start, monkeypatch):
    free = [1e9]
    monkeypatch.setattr(setup_screen.shutil, "disk_usage", lambda folder: Disk(500e9, 0, free[0]))
    window = first_start()
    unpacked = sum(one.unpacked for one in runtime.libraries())
    needed = sum(part.left for part in window.chosen) + unpacked + downloads.SPARE_DISK
    more = widgets.size(needed - 1e9 + 1e6)
    assert window.note.text() == f"Needs {widgets.size(needed)} of free disk space. Make room for {more} more."
    assert not window.fetch.isEnabled()

    def come_back(room):
        free[0] = room
        QApplication.sendEvent(window, QEvent(QEvent.Type.ActivationChange))

    monkeypatch.setattr(window, "isActiveWindow", lambda: True)
    come_back(needed - 4e6)  # as good as enough, but not quite
    assert window.note.text().endswith("Make room for 5 MB more.") and not window.fetch.isEnabled()
    come_back(needed + 1)
    assert window.fetch.isEnabled()


def test_only_what_is_missing_is_asked_for(first_start):
    for file in catalog.model("pocket").download:
        file.local(paths.models_dir()).parent.mkdir(parents=True, exist_ok=True)
        file.local(paths.models_dir()).touch()
    window = first_start()
    assert shown(window) == ["runtime", "listening"]  # there is a voice model, so none is suggested
    assert window._there.text() == "Already on this computer: Pocket TTS." and window.fetch.isEnabled()


# ----- fetching it -----


def test_the_whole_first_start(first_start, web, until):
    window, finished, shares = first_start(), [], []
    window.done.connect(lambda: finished.append(window.isVisible()))
    window.bar.valueChanged.connect(shares.append)
    web.held = {"wheels", "omnivoice"}
    window.fetch.click()
    until(lambda: part(window, "runtime").package.total)
    assert window.bar.isVisible() and not window.fetch.isVisible() and not window.more.isVisible()
    assert " of " in part(window, "runtime").words.text() and part(window, "runtime").bar.isVisible()
    assert part(window, "omnivoice").words.text() == part(window, "listening").words.text() == "Waiting"
    assert part(window, "runtime").tick.isHidden()
    web.held = {"omnivoice"}
    until(lambda: part(window, "runtime").words.text() == "Ready")  # while the model is still on its way
    assert part(window, "omnivoice").package.state == "downloading"
    whole = size_of("omnivoice", more=EARS)
    assert window.sum.text().endswith(f" of {whole / 1e9:.1f} GB downloaded")
    web.held = set()
    until(lambda: finished)
    assert finished == [True] and not window.isVisible()  # the main window is there before this one goes
    assert shares == sorted(shares) and not setup_screen.needed(PRO)


def test_stopping_keeps_what_has_arrived(first_start, web, until):
    window = first_start()
    web.held = {"omnivoice"}
    window.fetch.click()
    assert window.stop.isVisible() and not window.stop.isEnabled()  # a double click on Download must not stop it
    until(lambda: part(window, "runtime").package.complete and window.stop.isEnabled())
    window.stop.click()
    until(lambda: window.fetch.isEnabled())
    assert shown(window) == ["omnivoice", "listening"] and window._there.text().endswith(": the runtime.")
    assert window.fetch.text() == f"Download {widgets.size(size_of('omnivoice', more=EARS))}"
    assert not window.skip.isVisible() and not window.problem.isVisible()
    web.held = set()
    window.fetch.click()
    until(lambda: not window.isVisible())
    assert not setup_screen.needed(PRO)


def test_stopping_while_the_runtime_is_tried_out(first_start, web, until, monkeypatch):
    monkeypatch.setenv("FAKE_TASK", "slow")
    window = first_start()
    part(window, "listening").tick.click()
    window.fetch.click()
    until(lambda: part(window, "runtime").words.text().startswith("Trying it out, "))
    until(lambda: part(window, "omnivoice").package.complete and window.stop.isEnabled())
    assert window.sum.text() == "Everything has arrived"
    process = window.runtime._process
    window.stop.click()
    assert process.state() == QProcess.ProcessState.NotRunning and not runtime.ready()
    assert part(window, "runtime").words.text() == "Downloaded"
    assert window.fetch.text() == "Finish setup" and window.fetch.isEnabled()
    monkeypatch.setenv("FAKE_TASK", "")
    window.fetch.click()
    until(lambda: not window.isVisible())
    assert not setup_screen.needed(PRO)


def test_stopping_in_the_moment_when_the_libraries_arrive(first_start, until):
    window = first_start()
    window.fetch.click()
    end = time.monotonic() + 10
    while not all(one.wheel.present(paths.runtime_dir()) for one in runtime.libraries()):
        assert time.monotonic() < end
    time.sleep(0.05)  # everything has been fetched, but the window has not heard of it yet
    window.stop.setEnabled(True)
    window.stop.click()
    until(lambda: window.fetch.isEnabled())
    assert not window.findChildren(QProcess) and window.runtime.state == ""


def test_what_is_only_useful_can_be_left_for_later(first_start, web, until):
    window, finished = first_start(), []
    window.done.connect(lambda: finished.append(True))
    web.held = {catalog.TRANSCRIBER}
    window.fetch.click()
    until(lambda: part(window, "listening").package.state == "downloading" and window.runtime.complete)
    until(window.stop.isEnabled)
    assert not window.skip.isVisible()
    window.stop.click()
    until(lambda: window.skip.isVisible() and window.skip.isEnabled())
    assert shown(window) == ["listening"] and window.fetch.isVisible()
    window.skip.click()
    assert finished == [True] and not window.isVisible()


# ----- when something goes wrong -----


def test_a_lost_connection_is_explained(first_start, web, until):
    window = first_start()
    web.problem = "The connection kept failing while downloading one.whl."
    window.fetch.click()
    until(lambda: window.problem.isVisible())
    assert window.problem.text() == web.problem and not window.remedy.isVisible()
    until(lambda: window.fetch.isEnabled())
    assert not any(part.package.state for part in window.parts)  # the others do not go on by themselves
    web.problem = ""
    window.fetch.click()
    assert not window.problem.isVisible()
    until(lambda: not window.isVisible())


@pytest.mark.parametrize(
    "task, words", [("broken", "Visual C++ Redistributable"), ("crash", "stopped while it was tried out")]
)
def test_a_runtime_that_does_not_work_is_explained(first_start, until, monkeypatch, task, words):
    opened = []
    monkeypatch.setattr(setup_screen.QDesktopServices, "openUrl", lambda url: opened.append(url.toString()))
    monkeypatch.setenv("FAKE_TASK", task)
    window = first_start()
    window.fetch.click()
    until(lambda: window.problem.isVisible())
    assert words in window.problem.text() and window.remedy.isVisible() == (task == "broken")
    if task == "broken":
        window.remedy.click()
        assert opened == [runtime.WINDOWS_PART]
    until(lambda: window.fetch.isEnabled())
    monkeypatch.setenv("FAKE_TASK", "")
    window.fetch.click()
    until(lambda: not window.isVisible())
    assert not setup_screen.needed(PRO)


def test_closing_the_window_ends_everything(first_start, web, until, monkeypatch):
    asked = []
    monkeypatch.setattr(setup_screen.QApplication, "quit", lambda: asked.append(True))
    monkeypatch.setenv("FAKE_TASK", "slow")
    web.held = {"omnivoice"}
    window = first_start()
    window.fetch.click()
    until(lambda: window.runtime.state == "installing" and part(window, "omnivoice").package.state == "downloading")
    process = window.runtime._process
    window.close()
    assert not asked and process.state() == QProcess.ProcessState.NotRunning
    until(lambda: asked)
    until(lambda: not window._downloader.state("omnivoice"))


# ----- how it looks -----


def test_nothing_is_cut_off_in_the_smallest_window(first_start, web, until, monkeypatch):
    monkeypatch.setenv("FAKE_TASK", "slow")
    web.held = {"omnivoice"}
    window = first_start()
    window.resize(window.minimumSize())

    def check():
        until(lambda: window.width() == window.minimumWidth())
        area = window.findChild(QScrollArea)
        room = area.width() - area.verticalScrollBar().sizeHint().width()
        assert area.widget().minimumSizeHint().width() <= room
        for label in (window.sum, *(part.words for part in window.parts if part.isVisible())):
            assert label.width() >= label.sizeHint().width(), label.text()

    check()
    window.more.click()
    part(window, "runtime").more.click()
    check()
    window.fetch.click()
    until(lambda: window.runtime.state == "installing" and part(window, "omnivoice").package.total)
    check()


def test_the_pace_follows_the_connection(monkeypatch):
    now = [0.0]
    monkeypatch.setattr(setup_screen.time, "monotonic", lambda: now[0])
    pace, here = setup_screen.Pace(), 0.0

    def go_on(seconds, speed):
        nonlocal here
        for _ in range(seconds * 5):
            pace.see(here, 4e9)
            now[0], here = now[0] + 0.2, here + speed / 5
        return pace.words

    assert pace.words == "Connecting…"
    assert go_on(2, 10e6) == "Working out how long it takes…"
    assert go_on(18, 10e6) == "10.0 MB a second, about 6 min left"
    assert go_on(40, 1e6) == "1.0 MB a second, about 63 min left"
    assert go_on(40, 0) == "Waiting for the connection"
    assert go_on(5, 10e6).endswith("left")


def test_free_is_set_up_with_the_one_model_it_opens(first_start, web, until):
    window = first_start(FREE)
    assert [part.package.item for part in window.models] == ["omnivoice"] and not window._more_line.isVisible()
    assert window.locked.isVisible() and f"{len(catalog.offered()) - 1} more voice models" in window.locked.text()
    window.fetch.click()
    until(lambda: not window.isVisible())
    assert not setup_screen.needed(FREE) and not setup_screen.needed(PRO)


def test_what_only_pro_opens_is_not_enough_for_free(first_start, web, until):
    """An account that was on Pro and had only another model has to fetch OmniVoice."""
    window = first_start()
    for part in window.models:
        part.tick.setChecked(part.package.item == "chatterbox-en")
    window.fetch.click()
    until(lambda: not window.isVisible())
    assert setup_screen.needed(FREE) and not setup_screen.needed(PRO)
    again = first_start(FREE)
    assert [part.package.item for part in again.chosen][:1] == ["omnivoice"] and not again.skip.isVisible()
    assert not first_start().locked.isVisible()
