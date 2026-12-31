"""Write down which libraries the app downloads at its first start: kontholab/runtime_files.json.

    uv run python packaging/pin_runtime.py

Those are the ones in uv.lock that the group "runtime" needs and the window does not. Run it after every change
there. It asks the web for what uv.lock does not say: how big each library is once it is unpacked.
"""

import io
import json
import sys
import tomllib
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import unquote

import requests
from packaging import tags
from packaging.markers import Marker
from packaging.utils import parse_wheel_filename

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))

from kontholab import runtime  # noqa: E402

TARGET = PROJECT / "kontholab" / "runtime_files.json"
PYTHON = (3, 12)
BLOCK = 4096  # bytes; a file takes up whole blocks of a disk
SYSTEMS = {  # what the conditions in uv.lock ask for, and the kinds of file that fit, the best one first
    "darwin": (
        {"sys_platform": "darwin", "platform_system": "Darwin", "platform_machine": "arm64", "os_name": "posix"},
        list(tags.mac_platforms((14, 0), "arm64")),  # Qt needs macOS 14 too
    ),
    "win32": (
        {"sys_platform": "win32", "platform_system": "Windows", "platform_machine": "AMD64", "os_name": "nt"},
        ["win_amd64"],
    ),
    "linux": (
        {"sys_platform": "linux", "platform_system": "Linux", "platform_machine": "x86_64", "os_name": "posix"},
        [f"manylinux_2_{minor}_x86_64" for minor in range(39, 16, -1)] + ["manylinux2014_x86_64"],
    ),
}


def _needed(packages: list[dict], first: list[dict], system: dict) -> dict[str, dict]:
    """The packages that these ask for on such a system, with all that those ask for in turn."""

    def fits(condition: str) -> bool:
        return Marker(condition).evaluate(system)

    found, todo = {}, list(first)
    while todo:
        wanted = todo.pop()
        if wanted["name"] in found or not fits(wanted.get("marker", "python_version > '3'")):
            continue
        assert "extra" not in wanted, "none had any when this was written"
        (package,) = (
            one
            for one in packages
            if one["name"] == wanted["name"]
            and one["version"] == wanted.get("version", one["version"])
            and any(map(fits, one.get("resolution-markers", ["python_version > '3'"])))
        )
        found[package["name"]] = package
        todo += package.get("dependencies", [])
    return found


def _best_wheel(package: dict, platforms: list[str]) -> dict:
    order = [*tags.cpython_tags(PYTHON, platforms=platforms), *tags.compatible_tags(PYTHON, "cp312", platforms)]
    place = {tag: number for number, tag in enumerate(order)}

    def rank(wheel: dict) -> int:
        kinds = parse_wheel_filename(unquote(wheel["url"].rpartition("/")[2]))[3]
        return min(place.get(kind, len(order)) for kind in kinds)

    best = min(package["wheels"], key=rank)
    assert rank(best) < len(order), f"{package['name']} has no file for this system"
    return best


def locked(name: str) -> list[tuple[str, str, str, str]]:
    """Name, version, address and checksum of every library that the runtime has on a system."""
    packages = tomllib.loads((PROJECT / "uv.lock").read_text(encoding="utf-8"))["package"]
    app = next(package for package in packages if package["source"] == {"virtual": "."})
    system, platforms = SYSTEMS[name]
    window = _needed(packages, app["dependencies"], system)
    models = _needed(packages, app["dev-dependencies"]["runtime"], system)
    wheels = {one: _best_wheel(models[one], platforms) for one in sorted(models.keys() - window.keys())}
    return [
        (one, models[one]["version"], wheel["url"], wheel["hash"].removeprefix("sha256:"))
        for one, wheel in wheels.items()
    ]


class _OnTheWeb(io.RawIOBase):
    """A file on the web that is read in places, not as a whole."""

    def __init__(self, url: str):
        self._url, self._at = url, 0
        self.size = int(requests.head(url, allow_redirects=True, timeout=30).headers["Content-Length"])

    def seekable(self):
        return True

    readable = seekable

    def seek(self, offset, whence=io.SEEK_SET):
        self._at = offset + {io.SEEK_SET: 0, io.SEEK_CUR: self._at, io.SEEK_END: self.size}[whence]
        return self._at

    def readinto(self, buffer):
        end = min(self._at + len(buffer), self.size)
        if end <= self._at:
            return 0
        reply = requests.get(self._url, headers={"Range": f"bytes={self._at}-{end - 1}"}, timeout=30)
        assert reply.status_code == 206, self._url
        buffer[: len(reply.content)] = reply.content
        self._at += len(reply.content)
        return len(reply.content)


def _sizes(url: str) -> tuple[int, int]:
    """Of the file, and of what the app unpacks from it."""
    file = _OnTheWeb(url)
    with zipfile.ZipFile(io.BufferedReader(file, 256 * 1024)) as wheel:
        kept = (one.file_size for one in wheel.infolist() if runtime.place_of(one.filename))
        return file.size, sum(-(-size // BLOCK) * BLOCK for size in kept)


def main() -> None:
    pins = {}
    for system in SYSTEMS:
        libraries = locked(system)
        with ThreadPoolExecutor(12) as pool:
            sizes = list(pool.map(_sizes, (url for _, _, url, _ in libraries)))
        pins[system] = [
            [name, version, url, size, sha256, unpacked]
            for (name, version, url, sha256), (size, unpacked) in zip(libraries, sizes)
        ]
        download, unpacked = (sum(sizes) / 1e6 for sizes in zip(*sizes))
        print(f"{system}: {len(libraries)} libraries, {download:.0f} MB to download, {unpacked:.0f} MB on disk")
    lines = (
        f' "{system}": [\n' + ",\n".join(f"  {json.dumps(pin)}" for pin in libraries) + "\n ]"
        for system, libraries in pins.items()
    )
    TARGET.write_text("{\n" + ",\n".join(lines) + "\n}\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
