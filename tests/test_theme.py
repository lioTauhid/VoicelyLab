"""The font that comes with the app: the weights it is used in, and the height of its lines."""

from pathlib import Path

import pytest
from PySide6.QtGui import QFontInfo, QFontMetricsF

from kontholab.ui import theme, widgets


def test_the_app_brings_its_own_font(app):
    for role, (size, weight) in theme.TYPE.items():
        used = QFontInfo(theme.font(role))  # what is really drawn, which may be a stand-in
        assert (used.family(), used.pixelSize(), used.weight()) == ("Anek Bangla", size, weight)


def test_the_licence_of_the_font_is_beside_it():
    folder = Path(theme.__file__).with_name("fonts")
    assert len(list(folder.glob("*.ttf"))) == 1
    licence = (folder / "AnekBangla.LICENSE").read_text(encoding="utf-8")
    assert "The Anek Project Authors" in licence and "SIL OPEN FONT LICENSE" in licence


def test_lines_are_as_tall_as_in_the_design(app):
    """By itself the font would make them a third taller."""
    for role, tall in {"title": 32, "heading": 24, "body": 22, "label": 20, "caption": 18}.items():
        assert QFontMetricsF(theme.font(role)).height() == pytest.approx(tall, abs=1.5), role
    notice = widgets.label("one\ntwo\nthree", "caption")
    notice.ensurePolished()
    assert notice.sizeHint().height() == 3 * 18


def test_a_time_that_counts_does_not_shake(app):
    time = widgets.label("0:11", "caption")
    time.ensurePolished()
    assert time.sizeHint() == widgets.label("0:00", "caption").sizeHint()
    for font in (time.font(), theme.font("caption")):
        assert len({QFontMetricsF(font).horizontalAdvance(figure) for figure in "0123456789"}) == 1
