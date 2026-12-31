"""Resumable, verified downloads.

Model files are 200 MB to 2 GB. Each one is fetched in 8 MB pieces, finished pieces are
remembered on disk, and the whole file is checked against its pinned SHA-256 before the
app will use it. A dropped connection continues from the last byte received.
"""

import hashlib
import shutil
import threading
import time
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter

PIECE = 8 * 1024 * 1024
WORKERS = 16  # many connections: on a weak link each one is slow, together they are not
TRIES = 12
SLOW_AFTER = 20  # seconds; a connection that brought less than SLOW_BYTES in this time is replaced
SLOW_BYTES = 400_000
SPARE_DISK = 500 * 1024 * 1024


class Cancelled(Exception):
    pass


class DownloadError(Exception):
    """Carries a message that can be shown to the user as it is."""


@dataclass(frozen=True)
class RemoteFile:
    repo: str  # on Hugging Face, or the full address of one on GitHub or of another folder on the web
    revision: str
    path: str
    size: int
    sha256: str
    folder: str  # folder inside the models directory, or inside the one of the runtime

    @property
    def url(self) -> str:
        if self.repo.startswith("https://github.com/"):
            return f"{self.repo}/releases/download/{self.revision}/{self.path}"
        if self.repo.startswith("https://"):
            return f"{self.repo}/{self.path}"
        return f"https://huggingface.co/{self.repo}/resolve/{self.revision}/{self.path}"

    def local(self, root: Path) -> Path:
        return root / self.folder / self.path

    def present(self, root: Path) -> bool:
        target = self.local(root)
        return target.is_file() and target.stat().st_size == self.size


def missing(files: Iterable[RemoteFile], root: Path) -> list[RemoteFile]:
    return [f for f in files if not f.present(root)]


def left(files: Iterable[RemoteFile], root: Path) -> int:
    """How many bytes are still to come. Pieces that arrived before a download was stopped do not come again."""
    return sum(file.size - _FileJob(file, root, make=False).bytes_done() for file in missing(files, root))


def _sha256(path: Path, stop: threading.Event) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while block := handle.read(8 * 1024 * 1024):
            if stop.is_set():
                raise Cancelled
            digest.update(block)
    return digest.hexdigest()


class _FileJob:
    """One file: which pieces are done, and how to fetch the rest."""

    def __init__(self, file: RemoteFile, root: Path, make: bool = True):
        self.file = file
        self.target = file.local(root)
        self.part = self.target.with_name(self.target.name + ".part")
        self.ledger = self.target.with_name(self.target.name + ".pieces")
        self.lock = threading.Lock()
        self.count = max(1, -(-file.size // PIECE))
        self.done: set[int] = set()
        if self.part.exists() and self.part.stat().st_size == file.size and self.ledger.exists():
            self.done = {int(n) for n in self.ledger.read_text().split() if int(n) < self.count}
        elif make:
            self.target.parent.mkdir(parents=True, exist_ok=True)
            self.ledger.unlink(missing_ok=True)
            with open(self.part, "wb") as handle:
                handle.truncate(file.size)

    def span(self, index: int) -> tuple[int, int]:
        start = index * PIECE
        return start, min(self.file.size, start + PIECE)

    def bytes_done(self) -> int:
        return sum(end - start for start, end in map(self.span, self.done))

    def fetch(self, index: int, session: requests.Session, stop: threading.Event, add: Callable[[int], None]):
        start, end = self.span(index)
        position, failures = start, 0
        while position < end:
            before = position
            try:
                headers = {"Range": f"bytes={position}-{end - 1}"}
                with session.get(self.file.url, headers=headers, stream=True, timeout=(15, 20)) as reply:
                    reply.raise_for_status()
                    if reply.status_code != 206 and (position > 0 or end < self.file.size):
                        raise OSError("server ignored the range request")
                    with open(self.part, "r+b") as handle:
                        handle.seek(position)
                        checked, reached = time.monotonic(), position
                        for block in reply.iter_content(16 * 1024):
                            if stop.is_set():
                                raise Cancelled
                            block = block[: end - position]
                            handle.write(block)
                            position += len(block)
                            add(len(block))
                            if time.monotonic() - checked > SLOW_AFTER:
                                if position - reached < SLOW_BYTES:
                                    raise OSError("the connection became too slow")
                                checked, reached = time.monotonic(), position
            except (requests.RequestException, OSError) as error:
                # Carry on from the last byte received; only give up when nothing arrives at all.
                failures = 0 if position > before else failures + 1
                if failures >= TRIES:
                    raise DownloadError(
                        f"The connection kept failing while downloading {Path(self.file.path).name}. "
                        "What has arrived so far is kept, so you can press Download again to continue."
                    ) from error
                if stop.wait(min(20, 1.5**failures) if failures else 0):
                    raise Cancelled from None
        with self.lock:
            self.done.add(index)
            with open(self.ledger, "a") as handle:
                handle.write(f"{index}\n")

    def finish(self, stop: threading.Event):
        if _sha256(self.part, stop) != self.file.sha256:
            self.part.unlink(missing_ok=True)
            self.ledger.unlink(missing_ok=True)
            raise DownloadError(
                f"{Path(self.file.path).name} arrived damaged and was removed. Press Download to fetch it again."
            )
        self.part.replace(self.target)
        self.ledger.unlink(missing_ok=True)


def download(
    files: Iterable[RemoteFile],
    root: Path,
    on_progress: Callable[[int, int], None] = lambda done, total: None,
    stop: threading.Event | None = None,
) -> None:
    """Fetch every file that is not on disk yet. Raises DownloadError or Cancelled."""
    stop = stop or threading.Event()
    todo = missing(files, root)
    if not todo:
        return
    root.mkdir(parents=True, exist_ok=True)
    jobs = [_FileJob(f, root) for f in todo]
    total = sum(f.size for f in todo)
    done = sum(job.bytes_done() for job in jobs)

    free = shutil.disk_usage(root).free
    if free < total - done + SPARE_DISK:
        raise DownloadError(
            f"Not enough disk space: this needs {(total - done + SPARE_DISK) / 1e9:.1f} GB "
            f"and {free / 1e9:.1f} GB is free."
        )

    lock = threading.Lock()
    last = 0.0

    def add(count: int):
        nonlocal done, last
        with lock:
            done += count
            now = time.monotonic()
            if now - last < 0.2 and done < total:
                return
            last = now
            on_progress(done, total)

    on_progress(done, total)
    with requests.Session() as session, ThreadPoolExecutor(WORKERS) as pool:
        session.mount("https://", HTTPAdapter(pool_maxsize=WORKERS))  # each keeps its connection for the next piece
        for job in jobs:
            todo_pieces = [i for i in range(job.count) if i not in job.done]
            futures = [pool.submit(job.fetch, i, session, stop, add) for i in todo_pieces]
            try:
                for future in as_completed(futures):
                    future.result()
            except BaseException:
                stop.set()
                for future in futures:
                    future.cancel()
                raise
            job.finish(stop)
    on_progress(total, total)
