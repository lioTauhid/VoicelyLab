"""The runtime: the libraries that only the voice models need, such as PyTorch.

    python -m kontholab.runtime     unpacks what was downloaded, and tries it out

They are too big to come with the app, so it brings only what its window needs and fetches these at its first
start, like the models. runtime_files.json pins every file, so each computer gets exactly the versions this app
was tested with. They are put into a folder of their own, and every process that runs a model looks there first.

Whoever works on the app itself has all of them in Python already. Then nothing of this is used.
"""

import contextlib
import errno
import importlib
import json
import shutil
import sys
import threading
import traceback
import zipfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from functools import cache
from importlib import metadata
from pathlib import Path

from . import paths
from .downloads import RemoteFile

# Only a compiler reads these. They are two files in five, and on Windows half of all the space.
UNNEEDED = (".h", ".hpp", ".cuh", ".lib")
UNPACKING = 0.2  # of the time it takes to install all this; the rest goes into trying it out
MODULES = 4000  # so many are loaded when it is tried out, which tells how far that is
WINDOWS_PART = "https://aka.ms/vs/17/release/vc_redist.x64.exe"  # the Visual C++ Redistributable, from Microsoft


@dataclass(frozen=True)
class Library:
    name: str
    version: str
    url: str
    size: int  # bytes to download
    sha256: str
    unpacked: int  # bytes on disk

    @property
    def wheel(self) -> RemoteFile:
        """The file to download."""
        address, _, file = self.url.rpartition("/")
        return RemoteFile(address, "", file, self.size, self.sha256, "wheels")


@cache
def libraries() -> tuple[Library, ...]:
    """All of them, for this kind of computer."""
    pins = json.loads(Path(__file__).with_name("runtime_files.json").read_text(encoding="utf-8"))
    return tuple(Library(*pin) for pin in pins.get(sys.platform, ()))


def folder() -> Path:
    """Where they are once they are unpacked."""
    return paths.runtime_dir() / "libraries"


# ----- what is there -----


def _notes() -> dict:
    """What was unpacked, as {"libraries": {name: file}, "works": whether it was tried out since}."""
    try:
        return json.loads((paths.runtime_dir() / "installed.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"libraries": {}, "works": False}


def _note(notes: dict) -> None:
    unfinished = paths.runtime_dir() / "installed.part"
    unfinished.write_text(json.dumps(notes, indent=1), encoding="utf-8")
    unfinished.replace(unfinished.with_suffix(".json"))


def _is_in(places: list[str], library: Library) -> bool:
    """Whether these folders have it, in exactly this version."""
    found = next(iter(metadata.distributions(name=library.name, path=places)), None)
    return found is not None and found.version == library.version


@cache
def _pythons_own() -> frozenset[Library]:
    """Those that Python has without the folder."""
    places = [place for place in sys.path if Path(place) != folder()]
    return frozenset(one for one in libraries() if _is_in(places, one))


def used() -> bool:
    """Whether the folder is needed. When it is not, no process may look there: it could hold older versions."""
    return len(_pythons_own()) < len(libraries())


def missing() -> list[Library]:
    """Those that a model would not find now, or not in this version."""
    if not used():
        return []
    unpacked = _notes()["libraries"]

    def is_there(one: Library) -> bool:
        if one.name in unpacked:
            return unpacked[one.name] == one.wheel.path and _is_in([str(folder())], one)
        return one in _pythons_own()

    return [one for one in libraries() if not is_there(one)]


def ready() -> bool:
    """Whether the models can run. What was unpacked counts only once it was seen to work."""
    return not used() or (not missing() and _notes()["works"])


# ----- putting it there -----


def place_of(name: str) -> str | None:
    """Where a file inside a wheel goes, or None when the app has no use for it."""
    if name.endswith(("/", *UNNEEDED)):
        return None
    top, _, rest = name.partition("/")
    if top.endswith(".data"):  # commands and manuals are in here too, but those are for a terminal
        kind, _, rest = rest.partition("/")
        return rest if kind in ("purelib", "platlib") else None
    return name


def _unpack(wheel: Path) -> Iterator[int]:
    """Gives the size of every file once it is there."""
    with zipfile.ZipFile(wheel) as archive:
        for entry in archive.infolist():
            place = place_of(entry.filename)
            if place is not None:
                runs = entry.external_attr >> 16 & 0o111
                entry.filename = place
                file = Path(archive.extract(entry, folder()))
                if runs:
                    file.chmod(0o755)
                yield entry.file_size


def _remove(name: str) -> None:
    """Take out a library in whatever version it is there. Files of two versions side by side would mix."""
    for found in list(metadata.distributions(name=name, path=[str(folder())])):
        for file in found.files or ():
            place = Path(file.locate())
            place.unlink(missing_ok=True)
            for compiled in (place.parent / "__pycache__").glob(f"{place.stem}.*.pyc"):
                compiled.unlink()
            with contextlib.suppress(OSError):  # it is not empty yet
                for parent in (place.parent / "__pycache__", *place.parents):
                    if parent == folder():
                        break
                    if parent.exists():
                        parent.rmdir()


def _try_out(report: Callable[[float], None]) -> None:
    """Load all that a model can ask for. That also compiles it, so the first model is not slow to start."""
    from . import catalog, engines

    importlib.invalidate_caches()  # the folder was empty when this process began
    finished, before = threading.Event(), len(sys.modules)

    def watch():
        while not finished.wait(0.3):
            report(min(0.99, (len(sys.modules) - before) / MODULES))

    watcher = threading.Thread(target=watch, daemon=True)
    watcher.start()
    try:
        for model in catalog.MODELS:
            engines.module(model.id)
        importlib.import_module("chatterbox.vc")  # for feelings, see acting.py
    finally:
        finished.set()
        watcher.join()


def install(report: Callable[[str, float], None]) -> None:
    """Unpack what has arrived and see whether it works. `report` gets "unpacking" or "trying", and how much of all
    this is done.

    What is unpacked is noted after every library, so it goes on from there when the app is closed in between."""
    notes, todo = _notes(), missing()
    for name in set(notes["libraries"]) - {one.name for one in libraries()}:  # this version does without it
        _remove(name)
        del notes["libraries"][name]
    folder().mkdir(parents=True, exist_ok=True)
    before, total = 0, sum(one.unpacked for one in todo)
    for one in todo:
        notes["works"] = False
        notes["libraries"].pop(one.name, None)
        _note(notes)
        _remove(one.name)
        wheel, done = one.wheel.local(paths.runtime_dir()), 0
        for size in _unpack(wheel):
            done += size
            report("unpacking", UNPACKING * min(1.0, (before + done) / total))
        before += one.unpacked
        notes["libraries"][one.name] = one.wheel.path
        _note(notes)
        wheel.unlink()
    shutil.rmtree(paths.runtime_dir() / "wheels", ignore_errors=True)
    report("trying", UNPACKING)
    _try_out(lambda share: report("trying", UNPACKING + (1 - UNPACKING) * share))
    notes["works"] = True
    _note(notes)


def _why(error: Exception) -> tuple[str, str]:
    """What went wrong, for the user, and where to get what is missing or ""."""
    if isinstance(error, OSError) and error.errno == errno.ENOSPC:
        return "The disk is full. Make some room, then try again.", ""
    # PyTorch finds no such library at all, or one that is too old for it.
    if getattr(error, "winerror", None) in (126, 1114) or "DLL load failed" in str(error):
        missing_part = "Windows is missing a part that PyTorch needs: the Visual C++ Redistributable from Microsoft."
        return f"{missing_part} Install it, then try again.", WINDOWS_PART
    return f"The runtime could not be set up: {str(error) or type(error).__name__}", ""


def main() -> None:
    from .worker import claim_stdout

    channel, last = claim_stdout(), (None, 0.0)

    def send(event: str, **data):
        channel.write(json.dumps({"event": event, **data}) + "\n")

    def report(step: str, share: float):
        nonlocal last
        if step != last[0] or share - last[1] >= 0.01:
            last = step, share
            send("progress", step=step, share=share)

    try:
        install(report)
        send("done")
    except Exception as error:
        traceback.print_exc()
        message, remedy = _why(error)
        send("failed", message=message, remedy=remedy)


if __name__ == "__main__":
    main()
