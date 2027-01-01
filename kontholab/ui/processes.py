"""Everything that runs outside the window: models, listening tools and downloads."""

import json
import os
import sys
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, Signal

from .. import catalog, downloads, paths, runtime

UNLOAD_AFTER_MINUTES = 5
RELOAD_ABOVE_MB = 10_000  # on the Apple GPU, Chatterbox keeps about 150 MB more after every clip


def python() -> str:
    """What runs the app's other processes."""
    if sys.platform == "win32":  # the app itself runs in VoicelyLab.exe or pythonw.exe, without standard output
        return str(Path(sys.executable).with_name("python.exe"))
    return sys.executable


def _start(parent: QObject, module: str, *arguments: str, log: str) -> QProcess:
    environment = QProcessEnvironment.systemEnvironment()
    environment.insert("PYTHONUTF8", "1")
    places = [paths.PROJECT_ROOT, *([runtime.folder()] if runtime.used() else [])]
    environment.insert("PYTHONPATH", os.pathsep.join(map(str, places)))
    process = QProcess(parent)
    process.setProcessEnvironment(environment)
    process.setStandardErrorFile(str(paths.logs_dir() / f"{log}.log"))
    process.start(python(), ["-m", module, *arguments])
    return process


def _discard(process: QProcess) -> None:
    process.blockSignals(True)
    process.kill()
    process.waitForFinished(3000)
    process.deleteLater()


def end_all(window: QObject) -> None:
    """The window is closing: nothing that it started goes on without it."""
    for process in window.findChildren(QProcess):
        _discard(process)


@dataclass(frozen=True, eq=False)
class Job:
    model: catalog.Model
    device: str
    request: dict  # text, language, reference, transcript, output; see kontholab.worker for the rest


class Runner(QObject):
    """Works through a list of jobs with at most one model in memory."""

    loading = Signal(object)  # job
    progress = Signal(object, float, str)  # job, 0..1, the feeling that the voice is learning first or ""
    done = Signal(object, dict)  # job, measurements
    failed = Signal(object, str, str)  # job, message, technical details
    finished = Signal()

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._queue: deque[Job] = deque()
        self._job: Job | None = None
        self._process: QProcess | None = None
        self._loaded: tuple[str, str] | None = None
        self._idle = QTimer(self, singleShot=True, interval=UNLOAD_AFTER_MINUTES * 60_000)
        self._idle.timeout.connect(self.unload)

    @property
    def busy(self) -> bool:
        return self._job is not None

    def start(self, jobs: list[Job]) -> None:
        self._queue.extend(jobs)
        if not self.busy:
            self._next()

    def cancel(self) -> None:
        self._queue.clear()
        if self.busy:
            self._job = None
            self.unload()
            self.finished.emit()

    def unload(self) -> None:
        """Stop the model process, which gives all of its memory back."""
        process, self._process, self._loaded = self._process, None, None
        if process is not None:
            _discard(process)

    def _next(self) -> None:
        self._idle.stop()
        if not self._queue:
            self._job = None
            self._idle.start()
            self.finished.emit()
            return
        self._job = self._queue.popleft()
        wanted = (self._job.model.id, self._job.device)
        if self._loaded == wanted:
            self._send()
            return
        self.unload()
        self.loading.emit(self._job)
        self._process = _start(self, "kontholab.worker", *wanted, log=self._job.model.id)
        self._process.readyReadStandardOutput.connect(self._read)
        self._process.finished.connect(self._ended)
        self._process.errorOccurred.connect(self._not_started)

    def _send(self) -> None:
        self.progress.emit(self._job, 0.0, "")
        self._process.write((json.dumps(self._job.request) + "\n").encode())

    def _read(self) -> None:
        while self._process is not None and self._process.canReadLine():
            message = json.loads(bytes(self._process.readLine().data()))
            event, job = message["event"], self._job
            if event == "ready":
                self._loaded = (job.model.id, job.device)
                self._send()
            elif event == "progress":
                self.progress.emit(job, message["fraction"], message["learning"])
            elif event == "done":
                self.done.emit(job, message)
                if message["peak_mb"] > RELOAD_ABOVE_MB:
                    self.unload()
                self._next()
            elif event == "failed":
                if self._loaded is None:  # it could not load, so the process is ending
                    self.unload()
                self.failed.emit(job, message["message"], message["detail"])
                self._next()

    def _ended(self, code: int, status) -> None:
        self._read()
        job = self._job
        self.unload()
        if job is not None:
            log = paths.logs_dir() / f"{job.model.id}.log"
            tail = log.read_text(encoding="utf-8", errors="replace")[-4000:] if log.is_file() else ""
            self.failed.emit(
                job,
                "The model stopped suddenly. The usual cause is too little free memory: "
                "close other programs and try again.",
                f"Exit code {code}\n{tail}",
            )
            self._next()

    def _not_started(self, error) -> None:
        if error == QProcess.ProcessError.FailedToStart:
            self._ended(-1, None)


def listen(parent: QObject, task: str, *files: Path | str, then: Callable[[object], None]) -> None:
    """Run one of the kontholab.listen tools; `then` gets its answer, or None if it failed."""
    process = _start(parent, "kontholab.listen", task, *map(str, files), log=f"listen-{task}")

    def ended(*_):
        lines = bytes(process.readAllStandardOutput().data()).decode("utf-8", "replace").strip().splitlines()
        process.deleteLater()
        try:
            then(json.loads(lines[-1]))
        except (IndexError, ValueError):
            then(None)

    process.finished.connect(ended)


class Downloader(QObject):
    """Downloads one item at a time; the others wait their turn."""

    changed = Signal(str)  # an item joined or left the queue
    progress = Signal(str, float, float)  # item, bytes done, bytes in total
    done = Signal(str)
    failed = Signal(str, str)  # item, message for the user

    _ended = Signal(str, str)  # item, message ("" when complete, "cancelled" when stopped)

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._queue: deque[tuple[str, list[downloads.RemoteFile], Path]] = deque()
        self._current: str | None = None
        self._stop = threading.Event()
        self._ended.connect(self._finish)

    def state(self, item: str) -> str:
        if item == self._current:
            return "downloading"
        return "waiting" if any(item == name for name, *_ in self._queue) else ""

    def start(self, item: str, files: list[downloads.RemoteFile], root: Path) -> None:
        if not self.state(item):
            self._queue.append((item, files, root))
            self._next()
            self.changed.emit(item)

    def cancel(self, item: str) -> None:
        self._queue = deque(entry for entry in self._queue if entry[0] != item)
        if item == self._current:
            self._stop.set()
        self.changed.emit(item)

    def stop_all(self) -> None:
        self._queue.clear()
        self._stop.set()

    def _next(self) -> None:
        if self._current is None and self._queue:
            self._current, files, root = self._queue.popleft()
            self._stop = threading.Event()
            threading.Thread(target=self._work, args=(self._current, files, root, self._stop), daemon=True).start()

    def _work(self, item: str, files: list[downloads.RemoteFile], root: Path, stop: threading.Event) -> None:
        message = ""
        try:
            # Sizes go over 2 GB, so they travel as floats: a Qt int would overflow.
            downloads.download(files, root, lambda done, total: self.progress.emit(item, done, total), stop)
        except downloads.Cancelled:
            message = "cancelled"
        except downloads.DownloadError as error:
            message = str(error)
        except OSError as error:
            message = f"The files could not be saved: {error.strerror or error}"
        self._ended.emit(item, message)

    def _finish(self, item: str, message: str) -> None:
        self._current = None
        if not message:
            self.done.emit(item)
        elif message != "cancelled":
            self.failed.emit(item, message)
        self._next()
        self.changed.emit(item)


class Package(QObject):
    """Files that are fetched when first wanted: a model, the noise cleaner, or the listening models."""

    changed = Signal()  # anything below may say something else now
    arrived = Signal()
    failed = Signal(str)  # message for the user

    def __init__(
        self, downloader: Downloader, item: str, files: list[downloads.RemoteFile], root: Path | None = None
    ):
        super().__init__(downloader)
        self.item, self.files, self.problem = item, files, ""
        self.root = root or paths.models_dir()
        self.done = self.total = 0.0  # bytes, while downloading
        self._start: tuple[float, float] | None = None  # when this download went on, and from how many bytes
        self._downloader = downloader
        downloader.changed.connect(lambda _: self.changed.emit())
        downloader.progress.connect(self._on_progress)
        downloader.done.connect(self._on_done)
        downloader.failed.connect(self._on_failed)

    @property
    def missing(self) -> int:
        """How many bytes are not on this computer yet."""
        return sum(file.size for file in downloads.missing(self.files, self.root))

    @property
    def left(self) -> int:
        """The same without the pieces of a file that is not complete yet."""
        return downloads.left(self.files, self.root)

    @property
    def complete(self) -> bool:
        return not self.state and not self.missing

    @property
    def state(self) -> str:
        """ "downloading", "waiting" for another download, or ""."""
        return self._downloader.state(self.item)

    @property
    def share(self) -> float:
        return self.done / self.total if self.total else 0.0

    @property
    def time_left(self) -> str:
        """Such as "about 4 min left", once the speed is known."""
        if self._start is None:
            return ""
        started, already = self._start
        spent = time.monotonic() - started
        if spent < 5 or self.done <= already:
            return ""
        minutes = (self.total - self.done) * spent / (self.done - already) / 60
        return f"about {max(1, round(minutes))} min left" if minutes < 90 else f"about {round(minutes / 60)} h left"

    @property
    def note(self) -> str:
        """Why it cannot be used yet, in a few words; "" when it can."""
        if self.state:
            return f"downloading, {self.share:.0%}" if self.state == "downloading" else "waiting for the download"
        missing = self.missing
        return f"{missing / 1e6:.0f} MB download" if missing else ""

    def fetch(self) -> None:
        self.problem, self.done, self.total, self._start = "", 0.0, 0.0, None
        self._downloader.start(self.item, self.files, self.root)

    def cancel(self) -> None:
        self._downloader.cancel(self.item)

    def _on_progress(self, item: str, done: float, total: float) -> None:
        if item == self.item:
            self.done, self.total = done, total
            self._start = self._start or (time.monotonic(), done)
            self.changed.emit()

    def _on_done(self, item: str) -> None:
        if item == self.item:
            self.arrived.emit()
        self.changed.emit()  # another item can bring files that this one needs too

    def _on_failed(self, item: str, message: str) -> None:
        if item == self.item:
            self.problem = message
            self.failed.emit(message)
            self.changed.emit()


class Runtime(Package):
    """The libraries that every model runs on, see kontholab/runtime.py. Once they have arrived, a process of its
    own unpacks them and tries them out, and only then are they complete."""

    def __init__(self, downloader: Downloader):
        self.libraries = runtime.missing()
        super().__init__(downloader, "runtime", [one.wheel for one in self.libraries], paths.runtime_dir())
        self.step, self.installed = "", 0.0  # "unpacking" or "trying", and how much of that is done
        self.remedy = ""  # after a problem: where to get what is missing on this computer
        self._ready = runtime.ready()
        self._wanted = False
        self._process: QProcess | None = None

    @property
    def complete(self) -> bool:
        return self._ready

    @property
    def state(self) -> str:
        """Also "installing"."""
        return "installing" if self._process is not None else super().state

    def fetch(self) -> None:
        self.step, self.installed, self.remedy, self._wanted = "", 0.0, "", True
        super().fetch()

    def cancel(self) -> None:
        self._wanted = False
        process, self._process = self._process, None
        if process is not None:
            _discard(process)
            self._look_again()
        super().cancel()

    def _on_done(self, item: str) -> None:
        if item == self.item and self._wanted:  # it can be stopped in the moment when the last piece arrives
            self._process = _start(self, "kontholab.runtime", log="runtime")
            self._process.readyReadStandardOutput.connect(self._read)
            self._process.finished.connect(self._ended)
            self._process.errorOccurred.connect(self._not_started)
        self.changed.emit()

    def _read(self) -> None:
        while self._process.canReadLine():
            message = json.loads(bytes(self._process.readLine().data()))
            if message["event"] == "progress":
                self.step, self.installed = message["step"], message["share"]
                self.changed.emit()
            elif message["event"] == "failed":
                self.problem, self.remedy = message["message"], message["remedy"]

    def _ended(self, *_) -> None:
        self._read()
        self._process.deleteLater()
        self._process = None
        self._look_again()
        if self._ready:
            self.arrived.emit()
        else:
            self.problem = self.problem or "The runtime stopped while it was tried out. Try again."
            self.failed.emit(self.problem)
        self.changed.emit()

    def _not_started(self, error) -> None:
        if error == QProcess.ProcessError.FailedToStart:
            self._ended()

    def _look_again(self) -> None:
        """What is unpacked needs no download any more."""
        self.libraries, self._ready = runtime.missing(), runtime.ready()
        self.files = [one.wheel for one in self.libraries]
