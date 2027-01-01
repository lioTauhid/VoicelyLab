"""Colours, type, styles and icons: the design system in design/voicelylab, for Qt.

Every colour has the name it has there. Dark is the first theme; light uses the same names.
"""

import struct
import sys
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path
from string import Template

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QPainter, QPalette, QPen
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication


def _mix(ground: str, other: str, share: float) -> str:
    """`ground` with a share of another colour in it."""
    a, b = QColor(ground), QColor(other)
    parts = (round(x + (y - x) * share) for x, y in zip(a.getRgb()[:3], b.getRgb()[:3]))
    return "#{:02x}{:02x}{:02x}".format(*parts)


@dataclass(frozen=True)
class Colours:
    canvas: str  # behind everything
    surface: str  # the sidebar, panels and fields
    raised: str  # quiet buttons, and the empty part of a progress bar
    thumb: str  # the chosen one of a few options
    stage: str  # the one deep green field, which holds the chosen voice
    line: str  # hairlines; never the only edge of a control
    line_strong: str  # the edge of a field or a tick box
    ink: str
    ink_muted: str
    primary: str  # fills only; words on it are on_primary, never white
    primary_hover: str
    on_primary: str
    primary_text: str  # green words and icons
    primary_soft: str  # the chosen row, and good news
    wave_source: str  # an original recording
    wave_clone: str  # a voice the app holds or made
    record: str  # the microphone, and nothing else
    on_record: str
    warning: str
    danger: str
    speaker_2: str  # a second person
    focus_ring: str

    @property
    def raised_hover(self) -> str:
        return _mix(self.raised, self.ink, 0.09)

    @property
    def stage_raised(self) -> str:
        return _mix(self.stage, self.ink, 0.11)

    @property
    def stage_hover(self) -> str:
        return _mix(self.stage, self.ink, 0.19)

    @property
    def record_hover(self) -> str:
        return _mix(self.record, self.ink, 0.14)


DARK = Colours(
    canvas="#141917",
    surface="#1a241f",
    raised="#24302a",
    thumb="#42544a",
    stage="#0c3328",
    line="#2e3a34",
    line_strong="#73837b",
    ink="#e9f4ee",
    ink_muted="#a6b2ab",
    primary="#00c091",
    primary_hover="#22d3a6",
    on_primary="#05231a",
    primary_text="#22c99d",
    primary_soft="#173a2e",
    wave_source="#a6b2ab",
    wave_clone="#00c091",
    record="#f56a74",
    on_record="#2a070a",
    warning="#e5b45f",
    danger="#f2918a",
    speaker_2="#8db9e8",
    focus_ring="#e9f4ee",
)
LIGHT = Colours(
    canvas="#f5f7f5",
    surface="#ffffff",
    raised="#eaf0ec",
    thumb="#ffffff",
    stage="#d7efe5",
    line="#d5dcd7",
    line_strong="#74827a",
    ink="#1a211d",
    ink_muted="#4f5b54",
    primary="#00c091",
    primary_hover="#00ad83",
    on_primary="#05231a",
    primary_text="#006b50",
    primary_soft="#dcf3ea",
    wave_source="#66736c",
    wave_clone="#008561",
    record="#c22f38",
    on_record="#ffffff",
    warning="#7d4a00",
    danger="#b3261e",
    speaker_2="#2b5f93",
    focus_ring="#1a211d",
)

# Size in pixels and weight. Those from "script" on are for words that are spoken; LINES gives them room
# for the signs above and below Bangla letters. All other lines are LINE times as tall as their letters.
TYPE = {
    "display": (40, 600),
    "title": (24, 600),
    "heading": (17, 600),
    "body": (15, 400),
    "label": (15, 500),
    "name": (15, 600),
    "caption": (13, 400),
    "script": (30, 500),
    "script_medium": (26, 500),
    "script_small": (22, 500),
    "script_least": (18, 500),
    "composer": (20, 400),
    "transcript": (17, 400),
}
LINES = {
    "script": 48,
    "script_medium": 42,
    "script_small": 35,
    "script_least": 29,
    "composer": 34,
    "transcript": 28,
}
LINE = 1.38

_LABELS = "\n".join(
    f'QLabel[role="{role}"] {{ font-size: {size}px; font-weight: {weight}; }}' for role, (size, weight) in TYPE.items()
)
_SHEET = Template(
    """
* { font-size: 15px; color: $ink; }
QMainWindow, QScrollArea, QWidget#page { background: $canvas; border: none; }
QLabel { background: transparent; }
"""
    + _LABELS
    + """
QLabel[role="caption"], QLabel[tone="muted"] { color: $ink_muted; }
QLabel[tone="good"] { color: $primary_text; }
QLabel[tone="warn"] { color: $warning; }
QLabel[tone="bad"] { color: $danger; }
QFrame#panel { background: $surface; border: 1px solid $line; border-radius: 16px; }
QFrame#stage { background: $stage; border: none; border-radius: 16px; }
QFrame#ground { background: $stage; border: none; }
QFrame#line { background: $line; border: none; }
QFrame#side { background: $surface; border: none; border-right: 1px solid $line; }
QFrame#inspector { background: $surface; border: none; border-left: 1px solid $line; }
QWidget#onsurface { background: $surface; }
QLineEdit, QTextEdit {
    background: $surface; border: 1px solid $line_strong; border-radius: 10px;
    selection-background-color: $primary; selection-color: $on_primary;
}
QLineEdit { padding: 0 11px; min-height: 38px; }
QTextEdit { padding: 7px 11px; }
QLineEdit:focus, QTextEdit:focus { border-color: $primary_text; }
QTextEdit#bare { background: transparent; border: none; border-radius: 0; padding: 0; }
QProgressBar { background: $raised; border: none; border-radius: 3px; max-height: 6px; min-height: 6px; }
QProgressBar::chunk { background: $primary; border-radius: 3px; }
QToolTip { background: $surface; color: $ink; border: 1px solid $line; padding: 6px 8px; font-size: 13px; }
QMenu { background: $surface; border: 1px solid $line; border-radius: 10px; padding: 6px; }
QMenu::item { padding: 8px 28px 8px 10px; border-radius: 6px; font-weight: 500; }
QMenu::item:selected { background: $raised; }
QMenu[tone="bad"]::item:default { color: $danger; }
QComboBox { combobox-popup: 0; }
QComboBox QAbstractItemView {
    background: $surface; border: 1px solid $line; border-radius: 10px; padding: 6px; outline: none;
}
QComboBox QAbstractItemView::item { min-height: 34px; padding: 0 10px; border-radius: 6px; }
QComboBox QAbstractItemView::item:selected { background: $primary_soft; color: $ink; }
QScrollBar:vertical { background: transparent; border: none; width: 12px; margin: 0; }
QScrollBar::handle:vertical { background: $thumb_bar; border-radius: 3px; min-height: 40px; margin: 3px; }
QScrollBar::handle:vertical:hover { background: $line_strong; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
"""
)

# 20 by 20, lines of 1.5 with round ends. "currentColor" becomes the colour asked for.
_ICONS = {
    "play": '<path fill="currentColor" stroke="none" d="M7 4.6v10.8c0 .5.5.8 1 .5l8-5.4c.4-.2.4-.8 0-1L8 '
    '4.1c-.5-.3-1 0-1 .5z"/>',
    "stop": '<rect fill="currentColor" stroke="none" x="5.5" y="5.5" width="9" height="9" rx="1.6"/>',
    "mic": '<rect x="7.5" y="2.8" width="5" height="9" rx="2.5"/><path d="M4.5 9.5a5.5 5.5 0 0 0 11 0M10 15v2.5"/>',
    "file": '<path d="M10 13V4M6.5 7.5 10 4l3.5 3.5M3.5 13v3h13v-3"/>',
    "save": '<path d="M10 4v9M6.5 9.5 10 13l3.5-3.5M3.5 13v3h13v-3"/>',
    "again": '<path d="M15.8 8A6.2 6.2 0 1 0 16 11.5M16 4v4h-4"/>',
    "plus": '<path d="M10 4v12M4 10h12"/>',
    "check": '<path d="m4.5 10.5 3.5 3.5 7.5-8"/>',
    "back": '<path d="m12 5-5 5 5 5"/>',
    "down": '<path d="m6 8 4 4 4-4"/>',
    "more": '<path d="M5 10h.01M10 10h.01M15 10h.01" stroke-width="2.4"/>',
    "trash": '<path d="M4 6h12M8 6V4.2h4V6M5.7 6l.7 9.8h7.2l.7-9.8M8.5 9v4M11.5 9v4"/>',
    "warn": '<path d="M10 3.5 17.5 16h-15zM10 8v3.5M10 13.7v.1"/>',
    "clone": '<path d="M3 8v4M6 5v8M9 7v4M12 9v5M15 6.5v9M18 9v4"/>',
    "speak": '<path d="M3.5 5h9M3.5 9h6M3.5 13h4M12 10.5v5M14.7 8.5v9M17.4 11v4"/>',
    "dub": '<rect x="2.8" y="4" width="14.4" height="12" rx="2"/><path d="M2.8 12.5h14.4M7 8.2v.01M9 6.8v2.8M11 '
    '7.5v1.4M13 6.8v2.8"/>',
    "transcribe": '<path d="M3 7v6M5.7 5v10M8.4 8v4M11.5 6h5.5M11.5 10h5.5M11.5 14h3.5"/>',
    "voices": '<circle cx="7.5" cy="7" r="2.7"/><path d="M2.8 16c.4-2.9 2.2-4.4 4.7-4.4s4.3 1.5 4.7 4.4M14 '
    '6.5v5M16.7 5v8"/>',
    "lock": '<rect x="4.5" y="9" width="11" height="7.5" rx="2"/><path d="M7 9V6.6a3 3 0 0 1 6 0V9"/>',
    "person": '<circle cx="10" cy="7" r="3.2"/><path d="M4 16.5c.6-3 2.9-4.7 6-4.7s5.4 1.7 6 4.7"/>',
    "eye": '<path d="M2.5 10S5.2 5 10 5s7.5 5 7.5 5-2.7 5-7.5 5-7.5-5-7.5-5z"/><circle cx="10" cy="10" r="2.3"/>',
    "eye_off": '<path d="M8.2 5.2C8.8 5 9.4 5 10 5c4.8 0 7.5 5 7.5 5s-.8 1.5-2.3 2.9M5.3 6.7C3.5 8.1 '
    '2.5 10 2.5 10s2.7 5 7.5 5c1.2 0 2.3-.3 3.2-.8M8.3 8.4a2.3 2.3 0 0 0 3.2 3.2M3.5 3.5l13 13"/>',
    "models": '<path d="M10 3 17 6.5 10 10 3 6.5zM3 10l7 3.5L17 10M3 13.5 10 17l7-3.5"/>',
    "settings": '<path d="M3 6h7M14 6h3M3 14h3M10 14h7"/><circle cx="12" cy="6" r="2"/><circle cx="8" cy="14" '
    'r="2"/>',
}

_chosen: Colours | None = None  # None: whatever the computer is set to


def colours() -> Colours:
    if _chosen is not None:
        return _chosen
    return LIGHT if QGuiApplication.styleHints().colorScheme() == Qt.ColorScheme.Light else DARK


def set_appearance(name: str) -> None:
    """Dark, Light, or Automatic, which follows the computer. File dialogs and the title bar come along."""
    global _chosen
    _chosen = {"Dark": DARK, "Light": LIGHT}.get(name)
    hints = QGuiApplication.styleHints()
    if _chosen is None:
        hints.unsetColorScheme()
    else:
        hints.setColorScheme(Qt.ColorScheme.Dark if _chosen is DARK else Qt.ColorScheme.Light)
    apply(QApplication.instance())


def _closer_lines(font: bytes) -> bytes:
    """The same font file with lines of LINE times the size. Anek Bangla asks for 1.87, enough for its
    tallest and its deepest letter at once, and only the font itself can tell Qt how tall a line is."""
    count = struct.unpack_from(">H", font, 4)[0]
    at = dict(struct.unpack_from(">4s4xL", font, 12 + 16 * place) for place in range(count))
    size = struct.unpack_from(">H", font, at[b"head"] + 18)[0]
    up, down = struct.unpack_from(">hh", font, at[b"hhea"] + 4)
    cut = round((up - down - LINE * size) / 2)  # as much above as below, so words stay in the middle
    up, down = up - cut, down + cut
    closer = bytearray(font)
    struct.pack_into(">hh", closer, at[b"hhea"] + 4, up, down)  # a Mac reads these
    struct.pack_into(">hh2xHH", closer, at[b"OS/2"] + 68, up, down, up, -down)  # and Windows these
    return bytes(closer)


@lru_cache
def families() -> list[str]:
    """Anek Bangla draws both scripts. Without its file in the fonts folder, the system's own fonts do."""
    for file in sorted(Path(__file__).with_name("fonts").glob("*.ttf")):
        QFontDatabase.addApplicationFontFromData(_closer_lines(file.read_bytes()))
    system = QFontDatabase.systemFont(QFontDatabase.SystemFont.GeneralFont).family()
    if sys.platform == "darwin":
        system = ".AppleSystemUIFont"
    bangla = ("Kohinoor Bangla", "Nirmala UI", "Noto Sans Bengali")
    return [name for name in ("Anek Bangla", system, *bangla) if name == system or QFontDatabase.hasFamily(name)]


def font(role: str) -> QFont:
    size, weight = TYPE[role]
    made = QFont(families())
    made.setPixelSize(size)
    made.setWeight(QFont.Weight(weight))
    if role == "caption":
        made.setFeature(QFont.Tag("tnum"), 1)  # figures of one width: a time that counts does not shake
    return made


def apply(app: QApplication) -> None:
    c = colours()
    palette = QPalette()
    for role, value in {
        QPalette.ColorRole.Window: c.canvas,
        QPalette.ColorRole.Base: c.surface,
        QPalette.ColorRole.AlternateBase: c.raised,
        QPalette.ColorRole.Button: c.raised,
        QPalette.ColorRole.WindowText: c.ink,
        QPalette.ColorRole.Text: c.ink,
        QPalette.ColorRole.ButtonText: c.ink,
        QPalette.ColorRole.PlaceholderText: c.ink_muted,
        QPalette.ColorRole.ToolTipBase: c.surface,
        QPalette.ColorRole.ToolTipText: c.ink,
        QPalette.ColorRole.Highlight: c.primary,
        QPalette.ColorRole.HighlightedText: c.on_primary,
        QPalette.ColorRole.Accent: c.primary,
    }.items():
        palette.setColor(role, QColor(value))
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText, QPalette.ColorRole.WindowText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(c.ink_muted))
    app.setFont(font("body"))
    app.setPalette(palette)
    app.setStyleSheet(_SHEET.substitute(asdict(c), thumb_bar=_mix(c.canvas, c.ink, 0.24)))


@lru_cache(maxsize=256)
def _drawing(name: str, colour: str) -> QSvgRenderer:
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20" fill="none" '
        f'stroke="{colour}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">'
        f'{_ICONS[name].replace("currentColor", colour)}</svg>'
    )
    return QSvgRenderer(QByteArray(svg.encode()))


def draw_icon(painter: QPainter, name: str, box: QRectF, colour: str) -> None:
    _drawing(name, colour).render(painter, box)


@lru_cache
def _mark() -> QSvgRenderer:
    drawing = QSvgRenderer(str(Path(__file__).with_name("icon.svg")))
    drawing.setViewBox(QRectF(100, 100, 824, 824))  # without the empty edge that an icon has around it
    return drawing


def draw_mark(painter: QPainter, box: QRectF) -> None:
    """The app icon: a V whose second arm is sound."""
    _mark().render(painter, box)


def calm() -> bool:
    """Whether the computer asks for less motion."""
    hints = QGuiApplication.styleHints()
    wishes = hints.accessibility()  # in two steps: Qt deletes this one together with `hints`
    return wishes.motionPreference() == Qt.MotionPreference.ReducedMotion


def fill(painter: QPainter, box: QRectF, radius: float, colour: str) -> None:
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(colour))
    painter.drawRoundedRect(box, radius, radius)


def outline(painter: QPainter, box: QRectF, radius: float, colour: str, width: float) -> None:
    """A line along the inside of the box."""
    half = width / 2
    painter.setPen(QPen(QColor(colour), width))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawRoundedRect(box.adjusted(half, half, -half, -half), radius - half, radius - half)
