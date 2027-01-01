"""Draw kontholab/ui/icon.svg at every size the systems want. After changing the picture:

    make icons

The .icns needs a Mac, because Apple's iconutil makes it.
"""

import struct
import subprocess
import tempfile
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

HERE = Path(__file__).resolve().parent
UI = HERE.parent / "kontholab" / "ui"
ICO_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)  # what Windows shows, on ordinary and on sharp screens
app = QGuiApplication(["", "-platform", "offscreen"])
renderer = QSvgRenderer(str(UI / "icon.svg"))


def drawn(size: int) -> QImage:
    """The picture, drawn for this size. Smaller ones are not shrunk from it: their edges would blur."""
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter)
    painter.end()
    return image


def save(size: int, target: Path) -> None:
    assert drawn(size).save(str(target)), target


def save_ico(target: Path) -> None:
    """All the sizes in one file, each as a PNG."""
    pictures = []
    for size in ICO_SIZES:
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        assert drawn(size).save(buffer, "PNG"), target
        pictures.append(bytes(buffer.data()))
    place, entries = 6 + 16 * len(pictures), b""
    for size, picture in zip(ICO_SIZES, pictures):  # 256 is written as 0
        entries += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(picture), place)
        place += len(picture)
    target.write_bytes(struct.pack("<HHH", 0, 1, len(pictures)) + entries + b"".join(pictures))


assert renderer.isValid()
save(512, UI / "icon.png")
save_ico(HERE / "icon.ico")
with tempfile.TemporaryDirectory(suffix=".iconset") as folder:
    for size in (16, 32, 128, 256, 512):
        save(size, Path(folder) / f"icon_{size}x{size}.png")
        save(size * 2, Path(folder) / f"icon_{size}x{size}@2x.png")
    subprocess.run(["iconutil", "-c", "icns", folder, "-o", str(HERE / "icon.icns")], check=True)
