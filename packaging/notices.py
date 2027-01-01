"""What others made that is inside the app, with their licenses: THIRD_PARTY_NOTICES.txt in every build."""

import sys
from importlib import metadata
from pathlib import Path

from kontholab import APP_NAME

NAME = "THIRD_PARTY_NOTICES.txt"
LICENSES = Path(__file__).resolve().parent / "licenses"
LINE = "=" * 100
# What a library brings along that is under a license of its own.
INSIDE = {
    "av": "It holds FFmpeg (https://ffmpeg.org) with the encoders x264 and x265, which together are under the GNU GPL, "
    "version 3. How it was built, with the sources: https://github.com/PyAV-Org/pyav-ffmpeg",
    "cryptography": "It holds OpenSSL (https://www.openssl.org), under the Apache License, version 2.0.",
    "soundfile": "It holds libsndfile (https://github.com/libsndfile/libsndfile), under the GNU LGPL, version 2.1 or later.",
    "sounddevice": "It holds PortAudio (https://www.portaudio.com) on macOS and Windows, under the MIT License.",
    "pyside6-essentials": "It is Qt for Python, used here under the GNU LGPL, version 3. Sources of Qt: "
    "https://download.qt.io/official_releases/qt/ and of Qt for Python: https://code.qt.io/cgit/pyside/pyside-setup.git/",
    "shiboken6": "It is a part of Qt for Python, used here under the GNU LGPL, version 3.",
}


def _license(about: metadata.PackageMetadata) -> str:
    kinds = [kind.rpartition(" :: ")[2] for kind in about.get_all("Classifier", []) if kind.startswith("License ::")]
    short = (about.get("License") or "").strip().partition("\n")[0]
    return about.get("License-Expression") or short or ", ".join(kinds) or "see its page"


def _page(about: metadata.PackageMetadata) -> str:
    links = dict(link.split(", ", 1) for link in about.get_all("Project-URL", []))
    named = {name.lower(): link for name, link in links.items()}
    return about.get("Home-page") or next(
        (named[key] for key in ("homepage", "source", "repository") if key in named), ""
    )


def text(libraries: Path, python_license: Path, version: str) -> str:
    """For the app whose libraries are in this folder."""
    parts = [
        f"{APP_NAME} {version} holds the software below, which others made. Each part is under its own license.\n"
        "The voice models and the libraries they need are not in here: the app downloads them from their makers."
    ]
    title = f"Python {sys.version.split()[0]}\nhttps://www.python.org"
    parts.append(f"{title}\n\n{python_license.read_text(encoding='utf-8')}")
    for one in sorted(metadata.distributions(path=[str(libraries)]), key=lambda one: one.name.lower()):
        name = one.name.lower().replace("_", "-")
        about = "\n".join(filter(None, (f"{one.name} {one.version}", _page(one.metadata), _license(one.metadata))))
        files = [file for file in one.files or () if ".dist-info" in str(file.parent)]
        named = [file for file in files if file.name.upper().startswith(("LICEN", "COPYING", "NOTICE", "AUTHORS"))]
        texts = [file.read_text(encoding="utf-8") for file in named if Path(file.locate()).is_file()]
        parts.append("\n\n".join(filter(None, (about, INSIDE.get(name), *texts))))
    for title, file in (
        ("GNU Lesser General Public License, version 3", "LGPL-3.0.txt"),
        ("GNU General Public License, version 3", "GPL-3.0.txt"),
        ("What Qt itself holds that others made", "qt-6.12.1.txt"),
    ):
        parts.append(f"{title}\n\n{(LICENSES / file).read_text(encoding='utf-8')}")
    return f"\n\n{LINE}\n".join(part.strip() for part in parts) + "\n"
