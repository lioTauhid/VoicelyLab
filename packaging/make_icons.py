"""Draw icon.svg at every size the systems want. Run from the project folder after changing the picture:

    uv run python packaging/make_icons.py
"""

import subprocess
import tempfile
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

HERE = Path(__file__).parent
app = QGuiApplication(["", "-platform", "offscreen"])
renderer = QSvgRenderer(str(HERE / "icon.svg"))


def draw(size: int, target: Path) -> None:
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    renderer.render(painter)
    painter.end()
    assert image.save(str(target)), target


draw(256, HERE.parent / "kontholab" / "ui" / "icon.png")
draw(256, HERE / "icon.ico")
with tempfile.TemporaryDirectory(suffix=".iconset") as folder:
    for size in (16, 32, 128, 256, 512):
        draw(size, Path(folder) / f"icon_{size}x{size}.png")
        draw(size * 2, Path(folder) / f"icon_{size}x{size}@2x.png")
    subprocess.run(["iconutil", "-c", "icns", folder, "-o", str(HERE / "icon.icns")], check=True)
