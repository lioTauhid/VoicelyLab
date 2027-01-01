"""The building blocks of every screen: words, buttons, choices, and a sound you can see and play.

They are drawn here instead of by the system, so the app looks the same on every computer.
"""

from collections.abc import Callable
from pathlib import Path

import numpy as np
from PySide6.QtCore import QObject, QPoint, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen, QTextBlockFormat, QTextCursor
from PySide6.QtWidgets import (
    QAbstractButton,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QProgressBar,
    QScrollArea,
    QSizePolicy,
    QStyledItemDelegate,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .. import audio
from . import theme

# ----- words -----


def _dress(widget: QLabel, role: str, tone: str = "") -> None:
    """The style sheet in theme.py knows both. The font is set too: it has figures a sheet cannot ask for."""
    widget.setProperty("role", role)
    widget.setProperty("tone", tone)
    widget.setFont(theme.font(role))
    widget.setTextFormat(Qt.TextFormat.PlainText)


def label(text: str = "", role: str = "body", tone: str = "", wrap: bool = False) -> QLabel:
    """`role` is a size from theme.TYPE; `tone` is "", "muted", "good", "warn" or "bad"."""
    widget = QLabel(text)
    _dress(widget, role, tone)
    if wrap:
        widget.setWordWrap(True)
        as_wide_as_there_is_room = QSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        as_wide_as_there_is_room.setHeightForWidth(True)
        widget.setSizePolicy(as_wide_as_there_is_room)
    return widget


def set_tone(widget: QLabel, tone: str) -> None:
    if widget.property("tone") != tone:
        widget.setProperty("tone", tone)
        widget.style().unpolish(widget)
        widget.style().polish(widget)


class OneLine(QLabel):
    """Words that end in … when there is no room for them; the rest is in the tooltip.

    `own` says that they are the user's. Those get room around their line: some Bangla letters, as in
    অদ্ভুত, reach out of it, and would be cut off."""

    def __init__(self, text: str = "", role: str = "body", tone: str = "", own: bool = False):
        super().__init__()
        _dress(self, role, tone)
        if own:
            self.setContentsMargins(0, 1, 0, theme.TYPE[role][0] // 4 + 1)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self._shortened = False
        self.setText(text)

    def setText(self, text: str) -> None:
        super().setText(" ".join(text.split()))  # a text of several lines too is one line here

    def minimumSizeHint(self) -> QSize:
        return QSize(40, super().minimumSizeHint().height())

    def paintEvent(self, event):
        painter, place = QPainter(self), self.contentsRect()
        painter.setPen(self.palette().color(self.foregroundRole()))
        shown = self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, place.width())
        painter.drawText(place, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, shown)
        before, self._shortened = self._shortened, shown != self.text()
        if before or self._shortened:  # a tooltip that was given to it stays while all words are shown
            self.setToolTip(self.text() if self._shortened else "")


def clock(seconds: float) -> str:
    whole = int(seconds + 0.001)
    return f"{whole // 60}:{whole % 60:02d}"


def duration(seconds: float) -> str:
    if seconds < 60:
        return f"{seconds:.1f} s" if seconds < 10 else f"{seconds:.0f} s"
    minutes, rest = divmod(round(seconds), 60)
    return f"{minutes} min {rest:02d} s" if minutes < 60 else f"{minutes // 60} h {minutes % 60:02d} min"


def size(count: float) -> str:
    return f"{count / 1e9:.1f} GB" if count >= 1e9 else f"{count / 1e6:.0f} MB"


# ----- surfaces -----


def panel(name: str = "panel") -> QFrame:
    frame = QFrame()
    frame.setObjectName(name)
    return frame


def line() -> QFrame:
    frame = panel("line")
    frame.setFixedHeight(1)
    return frame


Margins = tuple[int, int, int, int]  # left, top, right, bottom


def column(parent: QWidget | None = None, margins: Margins = (0, 0, 0, 0), gap: int = 0) -> QVBoxLayout:
    layout = QVBoxLayout(parent) if parent is not None else QVBoxLayout()
    layout.setContentsMargins(*margins)
    layout.setSpacing(gap)
    return layout


def row(*parts, gap: int = 8, margins: Margins = (0, 0, 0, 0)) -> QHBoxLayout:
    """Widgets side by side. A number is empty space that takes up what is left; (widget, 1) grows."""
    layout = QHBoxLayout()
    layout.setContentsMargins(*margins)
    layout.setSpacing(gap)
    for part in parts:
        if isinstance(part, int):
            layout.addStretch(part)
        elif isinstance(part, tuple):
            layout.addWidget(*part)
        else:
            layout.addWidget(part)
    return layout


def strip(*parts, gap: int = 8) -> QWidget:
    """A row that is hidden as a whole. Hiding only its parts would leave an empty layout, and that
    makes Qt measure the text around it for a much narrower place."""
    widget = QWidget()
    widget.setLayout(row(*parts, gap=gap))
    return widget


def scroll(content: QWidget, name: str = "page") -> QScrollArea:
    """`name` picks the ground in theme.py: "page" is the canvas, "onsurface" a panel."""
    area = QScrollArea()
    for ground in (content, area):
        ground.setObjectName(name)
        ground.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
    area.setWidget(content)
    area.setWidgetResizable(True)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    return area


def head(*parts) -> QWidget:
    """The top of a screen: its name, and what belongs to all of it on the right."""
    widget = QWidget()
    widget.setFixedHeight(72)
    widget.setLayout(row(*parts, gap=12, margins=(24, 18, 24, 14)))
    return widget


class DropBox(QWidget):
    """A dashed frame around a place that something will come to."""

    def __init__(self, gap: int = 10):
        super().__init__()
        self.lit = False
        self.layout_ = column(self, (24, 24, 24, 24), gap)
        self.layout_.setAlignment(Qt.AlignmentFlag.AlignCenter)

    def add(self, *widgets: QWidget) -> None:
        for widget in widgets:
            self.layout_.addWidget(widget, alignment=Qt.AlignmentFlag.AlignHCenter)

    def paintEvent(self, event):
        c = theme.colours()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self.lit:
            theme.fill(painter, QRectF(self.rect()), 16, c.primary_soft)
        pen = QPen(QColor(c.primary_text if self.lit else c.line_strong), 1.5)
        pen.setDashPattern([4, 3])
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 15, 15)


class Icon(QWidget):
    """An icon beside words; the words say the same, so it has no name of its own."""

    def __init__(self, name: str, tone: str = "ink", size: int = 20):
        super().__init__()
        self._name, self._tone = name, tone
        self.setFixedSize(size, size)

    def change(self, name: str, tone: str) -> None:
        self._name, self._tone = name, tone
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        theme.draw_icon(painter, self._name, QRectF(self.rect()), getattr(theme.colours(), self._tone))


def progress_bar(name: str) -> QProgressBar:
    bar = QProgressBar()
    bar.setAccessibleName(name)
    bar.setTextVisible(False)
    bar.setRange(0, 1000)
    return bar


class Badge(QWidget):
    """An icon and a few words that judge something. `plain` has no ground, for a line of other captions."""

    def __init__(self, icon: str = "", text: str = "", tone: str = "good", plain: bool = False):
        super().__init__()
        self._plain = plain
        self.say(icon, text, tone)

    def say(self, icon: str, text: str, tone: str = "") -> None:
        self._icon, self.text, self._tone = icon, text, tone
        self.setAccessibleName(text)
        words = round(QFontMetricsF(self._font()).horizontalAdvance(text))
        self.setFixedSize(words + (23 if self._plain else 37) - (0 if icon else 21), 24)
        self.update()

    def _font(self) -> QFont:
        font = theme.font("caption")
        if not self._plain:
            font.setWeight(QFont.Weight.Medium)
        return font

    def paintEvent(self, event):
        c = theme.colours()
        colour = {"good": c.primary_text, "warn": c.warning, "bad": c.danger}.get(self._tone, c.ink_muted)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        x = 0 if self._plain else 8
        if not self._plain:
            theme.fill(painter, QRectF(self.rect()), 6, c.primary_soft if self._tone == "good" else c.raised)
        if self._icon:
            theme.draw_icon(painter, self._icon, QRectF(x, 5, 14, 14), colour)
            x += 19
        painter.setFont(self._font())
        painter.setPen(colour)
        painter.drawText(self.rect().adjusted(x, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter, self.text)


# ----- buttons and choices -----


class Ringed:
    """Shows a ring when the keyboard brought you here, not after a click."""

    _ring = False
    _KEEP = (Qt.FocusReason.ActiveWindowFocusReason, Qt.FocusReason.PopupFocusReason)

    def focusInEvent(self, event):
        if event.reason() not in self._KEEP:
            self._ring = event.reason() != Qt.FocusReason.MouseFocusReason
        super().focusInEvent(event)
        self.update()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.update()

    def start_painting(self, radius: float) -> tuple[QPainter, QRectF]:
        """The painter, and the box to fill: a little smaller when the ring is around it."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(self.rect())
        if self._ring and self.hasFocus():
            theme.outline(painter, box, radius, theme.colours().focus_ring, 2)
            box = box.adjusted(4, 4, -4, -4)
        return painter, box

    @property
    def active(self) -> bool:
        return self.isEnabled() and (self.underMouse() or self.isDown())


class Button(Ringed, QAbstractButton):
    """`kind` is "" (quiet), "primary", "link", "danger" or "option". `hint` is its key, in smaller letters;
    a button that may shrink leaves it out when there is no room for it. One with a `short` name shrinks to that."""

    RADIUS = 10

    def __init__(
        self, text: str, kind: str = "", icon: str = "", hint: str = "", large: bool = False, short: str = ""
    ):
        super().__init__()
        self.kind, self.icon_name, self._hint, self._short = kind, icon, hint, short
        self.on_stage = False  # on the deep green field a quiet button takes its colour from there
        self._height = 44 if large else 32 if kind == "option" else 36
        self._side = 20 if large else 8 if kind == "link" else 14
        self.setText(text)
        self.setCheckable(kind == "option")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setSizePolicy(QSizePolicy.Policy.Maximum if short else QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def set_icon(self, icon: str) -> None:
        self.icon_name = icon
        self.updateGeometry()
        self.update()

    def _font(self):
        return theme.font("name" if self.kind == "primary" else "label")

    def _widths(self, text: str) -> tuple[float, float, float]:
        """Of the icon, the words and the key, each with the space after it."""
        words = QFontMetricsF(self._font()).horizontalAdvance(text)
        key = QFontMetricsF(theme.font("caption")).horizontalAdvance(self._hint)
        return 28 if self.icon_name else 0, words, key + 8 if self._hint else 0

    def sizeHint(self) -> QSize:
        return QSize(round(sum(self._widths(self.text()))) + 2 * self._side + 1, self._height)

    def minimumSizeHint(self) -> QSize:
        return QSize(round(sum(self._widths(self._short or self.text())[:2])) + 2 * self._side + 1, self._height)

    def _look(self, c: theme.Colours) -> tuple[str | None, str]:
        """What to fill it with, and the colour of its words."""
        if self.kind == "link":
            return c.primary_soft if self.active else None, c.primary_text if self.isEnabled() else c.ink_muted
        if self.kind == "option":
            return c.thumb if self.isChecked() else None, c.ink if self.isChecked() or self.active else c.ink_muted
        if not self.isEnabled():
            return c.raised, c.ink_muted
        if self.kind == "primary":
            return c.primary_hover if self.active else c.primary, c.on_primary
        quiet, hover = (c.stage_raised, c.stage_hover) if self.on_stage else (c.raised, c.raised_hover)
        return hover if self.active else quiet, c.danger if self.kind == "danger" else c.ink

    def paintEvent(self, event):
        c = theme.colours()
        painter, box = self.start_painting(self.RADIUS)
        ground, ink = self._look(c)
        if ground:
            theme.fill(painter, box, 7 if self.kind == "option" else self.RADIUS, ground)
        small = self.width() < self.sizeHint().width()
        text = self._short if small and self._short else self.text()
        icon, words, key = self._widths(text)
        if small:
            key = 0
        x = (self.width() - icon - words - key) / 2
        if icon:
            theme.draw_icon(painter, self.icon_name, QRectF(x, (self.height() - 20) / 2, 20, 20), ink)
        painter.setPen(ink)
        painter.setFont(self._font())
        middle = Qt.AlignmentFlag.AlignVCenter
        painter.drawText(QRectF(x + icon, 0, words + 4, self.height()), middle, text)
        if key:
            painter.setOpacity(0.8)
            painter.setFont(theme.font("caption"))
            painter.drawText(QRectF(x + icon + words + 8, 0, key, self.height()), middle, self._hint)


class IconButton(Ringed, QAbstractButton):
    """An icon alone, for what can be done on every row. Its name is in the tooltip."""

    def __init__(self, icon: str, name: str):
        super().__init__()
        self.icon_name = icon
        self.setFixedSize(36, 36)
        self.set_name(name)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def set_name(self, name: str) -> None:
        self.setToolTip(name)
        self.setAccessibleName(name)

    def paintEvent(self, event):
        c = theme.colours()
        painter, box = self.start_painting(10)
        if self.active or self.isChecked():
            theme.fill(painter, box, 10, c.raised)
        painter.setOpacity(1 if self.isEnabled() else 0.45)
        painter.translate(18, 18)
        if self.icon_name == "down" and self.isChecked():
            painter.rotate(180)
        colour = c.ink if self.active or self.isChecked() else c.ink_muted
        theme.draw_icon(painter, self.icon_name, QRectF(-10, -10, 20, 20), colour)


class PlayButton(Ringed, QAbstractButton):
    """Round, like every button that makes a sound. A quiet one stands beside a more important one."""

    def __init__(self, name: str = "", quiet: bool = False, diameter: int = 40):
        super().__init__()
        self._name, self.quiet = name, quiet
        self.setFixedSize(diameter, diameter)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.set_playing(False)

    def set_name(self, name: str) -> None:
        self._name = name
        self.set_playing(self._playing)

    def set_playing(self, playing: bool) -> None:
        self._playing = playing
        what = ("Stop " if playing else "Play ") + self._name
        self.setToolTip(what.strip())
        self.setAccessibleName(what.strip())
        self.update()

    def set_quiet(self, quiet: bool) -> None:
        self.quiet = quiet
        self.update()

    def paintEvent(self, event):
        c = theme.colours()
        painter, box = self.start_painting(self.width() / 2)
        if not self.isEnabled():
            ground, ink = c.raised, c.ink_muted
        elif self.quiet:
            ground, ink = c.primary_soft if self.active else c.raised, c.primary_text
        else:
            ground, ink = c.primary_hover if self.active else c.primary, c.on_primary
        theme.fill(painter, box, box.width() / 2, ground)
        inset = (self.width() - (30 if self.width() > 50 else 20)) / 2
        place = QRectF(self.rect()).adjusted(inset, inset, -inset, -inset)
        theme.draw_icon(painter, "stop" if self._playing else "play", place, ink)


class Check(Ringed, QCheckBox):
    """A box to tick. Its words are part of it, so a click on them ticks it too."""

    def __init__(self, text: str = "", strong: bool = False):
        super().__init__(text)
        self._role = "label" if strong else "body"
        self.note = ""
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

    def set_note(self, note: str) -> None:
        """A few quieter words behind the others. In a narrow place they stay, and the others give way."""
        self.note = note
        self.setAccessibleDescription(note)
        self.updateGeometry()
        self.update()

    def _note_width(self) -> float:
        return QFontMetricsF(theme.font("caption")).horizontalAdvance(self.note) + 8 if self.note else 0

    def sizeHint(self) -> QSize:
        words = QFontMetricsF(theme.font(self._role)).horizontalAdvance(self.text())
        return QSize(round(words + self._note_width()) + 32, 28)

    def minimumSizeHint(self) -> QSize:
        return QSize(60, 28)

    def hitButton(self, place) -> bool:
        return self.rect().contains(place)

    def paintEvent(self, event):
        c = theme.colours()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(0, 4, 20, 20)
        if not self.isChecked():
            theme.outline(painter, box, 6, c.line_strong, 1.5)
        else:
            ground, mark = (c.primary, c.on_primary) if self.isEnabled() else (c.line_strong, c.canvas)
            theme.fill(painter, box, 6, ground)
            theme.draw_icon(painter, "check", box.adjusted(2, 2, -2, -2), mark)
        font = theme.font(self._role)
        painter.setFont(font)
        painter.setPen(c.ink if self.isEnabled() else c.ink_muted)
        middle = Qt.AlignmentFlag.AlignVCenter
        place, metrics = QRectF(self.rect()).adjusted(30, 0, 0, 0), QFontMetricsF(font)
        words = metrics.elidedText(self.text(), Qt.TextElideMode.ElideRight, place.width() - self._note_width())
        painter.drawText(place, middle, words)
        if self.note:
            painter.setFont(theme.font("caption"))
            painter.setPen(c.ink_muted)
            painter.drawText(place.adjusted(metrics.horizontalAdvance(words) + 8, 0, 0, 0), middle, self.note)
        if self._ring and self.hasFocus():
            theme.outline(painter, box, 6, c.focus_ring, 2)


class Select(Ringed, QComboBox):
    """One of a list. `prefix` says what is chosen, where the choice alone would not."""

    def __init__(self, name: str, prefix: str = ""):
        super().__init__()
        self._prefix = prefix
        self.setAccessibleName(name)
        self.setItemDelegate(QStyledItemDelegate(self))  # without it the rows would ignore the style sheet
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.currentTextChanged.connect(lambda _: self.updateGeometry())

    def _before(self) -> float:
        return QFontMetricsF(theme.font("body")).horizontalAdvance(self._prefix) + 7 if self._prefix else 0

    def sizeHint(self) -> QSize:
        words = QFontMetricsF(theme.font("label")).horizontalAdvance(self.currentText())
        return QSize(round(12 + self._before() + words + 36), 36)

    minimumSizeHint = sizeHint

    def showPopup(self):
        metrics = QFontMetricsF(theme.font("body"))
        longest = max((metrics.horizontalAdvance(self.itemText(i)) for i in range(self.count())), default=0)
        self.view().setMinimumWidth(max(self.width(), round(longest) + 56))
        super().showPopup()

    def wheelEvent(self, event):
        event.ignore()  # scrolling the page must not change a choice

    def paintEvent(self, event):
        c = theme.colours()
        painter, box = self.start_painting(10)
        theme.fill(painter, box, 10, c.raised_hover if self.isEnabled() and self.underMouse() else c.raised)
        middle, x = Qt.AlignmentFlag.AlignVCenter, 12.0
        if self._prefix:
            painter.setFont(theme.font("body"))
            painter.setPen(c.ink_muted)
            painter.drawText(QRectF(x, 0, self.width(), self.height()), middle, self._prefix)
            x += self._before()
        painter.setFont(theme.font("label"))
        painter.setPen(c.ink)
        painter.drawText(QRectF(x, 0, self.width() - x - 26, self.height()), middle, self.currentText())
        theme.draw_icon(painter, "down", QRectF(self.width() - 27, 10, 16, 16), c.ink_muted)


class Segmented(QWidget):
    """A few options side by side, all in view, one of them chosen."""

    changed = Signal(str)

    def __init__(self, name: str, options: list[str]):
        super().__init__()
        self.setAccessibleName(name)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._group = QButtonGroup(self)
        self.options = {option: Button(option, "option") for option in options}
        for option in self.options.values():
            self._group.addButton(option)
        self.setLayout(row(*self.options.values(), gap=2, margins=(3, 3, 3, 3)))
        self.options[options[0]].setChecked(True)
        self._group.buttonClicked.connect(lambda option: self.changed.emit(option.text()))

    @property
    def value(self) -> str:
        return self._group.checkedButton().text()

    def choose(self, option: str) -> None:
        self.options[option].setChecked(True)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        theme.fill(painter, QRectF(self.rect()), 10, theme.colours().raised)


def add_menu(button: QAbstractButton, actions: dict[str, Callable[[], None]], from_right: bool = False) -> QMenu:
    """A list of things to do that opens below a button, in line with its left or its right side."""
    menu = QMenu(button)
    menu.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)  # for its round corners
    menu.setWindowFlag(Qt.WindowType.FramelessWindowHint)
    for title, action in actions.items():
        menu.addAction(title).triggered.connect(lambda _=False, action=action: action())
    button.menu = menu

    def open_menu():
        corner = button.mapToGlobal(button.rect().bottomRight() if from_right else button.rect().bottomLeft())
        menu.popup(QPoint(corner.x() + (1 - menu.sizeHint().width() if from_right else 0), corner.y() + 4))

    button.clicked.connect(open_menu)
    return menu


def more_button(name: str, actions: dict[str, Callable[[], None]]) -> IconButton:
    """The … button: what can be done to one thing. The last action is the one that loses something."""
    button = IconButton("more", name)
    menu = add_menu(button, actions, from_right=True)
    menu.setProperty("tone", "bad")
    menu.setDefaultAction(menu.actions()[-1])
    return button


class Confirm(QWidget):
    """Asks once, in the same place, before something is lost. Keep has the focus, and Escape keeps too."""

    answered = Signal(bool)

    def __init__(self, question: str = "", stacked: bool = False):
        super().__init__()
        self._question = label(question, wrap=True)
        self.yes = Button("Delete", "danger")
        self.no = Button("Keep")
        self.yes.clicked.connect(lambda: self.answered.emit(True))
        self.no.clicked.connect(lambda: self.answered.emit(False))
        layout = column(self, gap=8) if stacked else row(gap=16)
        layout.addWidget(self._question, 0 if stacked else 1)
        layout.addLayout(row(self.yes, self.no, *([1] if stacked else [])))
        if not stacked:
            self.setLayout(layout)

    def ask(self, question: str) -> None:
        self._question.setText(question)
        self.show()
        self.no.setFocus(Qt.FocusReason.OtherFocusReason)

    @property
    def question(self) -> str:
        return self._question.text()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.answered.emit(False)
        else:
            super().keyPressEvent(event)


# ----- text that can be typed -----


class TextBox(QTextEdit):
    """Plain text on lines tall enough for Bangla. `role` is a size with a height in theme.LINES."""

    def __init__(self, name: str, role: str, hint: str = "", bare: bool = False, most: int = 0):
        super().__init__()
        self._most = most
        self._heights: tuple[int, int] | None = None
        self.setObjectName("bare" if bare else "field")
        self.setAccessibleName(name)
        self.setPlaceholderText(hint)
        self.setAcceptRichText(False)
        self.setTabChangesFocus(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.document().setDocumentMargin(0)
        self.set_type(role)
        self.textChanged.connect(self._cut)

    def set_type(self, role: str) -> None:
        self.role, font = role, theme.font(role)
        self._line = QTextBlockFormat()
        self._line.setLineHeight(theme.LINES[role], QTextBlockFormat.LineHeightTypes.FixedHeight.value)
        self.setFont(font)
        self.setStyleSheet(f"font-size: {theme.TYPE[role][0]}px;")
        # Qt stands the letters on 4/5 of a fixed line. All of them go up by this much, to just above the
        # middle of their lines, or the last line would lose what hangs below it.
        metrics = QFontMetricsF(font)
        self._up = 0.8 * theme.LINES[role] - (theme.LINES[role] + metrics.ascent() - metrics.descent()) / 2 + 1
        self._set_lines()

    def _set_lines(self) -> None:
        """Give every paragraph its line height. That is not a change the user made, so it cannot be undone."""
        self.blockSignals(True)
        self.document().setUndoRedoEnabled(False)
        everything = QTextCursor(self.document())
        everything.select(QTextCursor.SelectionType.Document)
        everything.mergeBlockFormat(self._line)
        page = self.document().rootFrame()
        place = page.frameFormat()
        place.setTopMargin(-self._up)
        place.setBottomMargin(self._up)
        page.setFrameFormat(place)
        self.document().setUndoRedoEnabled(True)
        self.blockSignals(False)

    def setPlainText(self, text: str) -> None:
        quiet = self.signalsBlocked()
        self.blockSignals(True)
        super().setPlainText(text)
        self._set_lines()
        self.blockSignals(quiet)
        self.textChanged.emit()

    def grow(self, least: int, most: int) -> None:
        """Be as tall as the text, between two heights; beyond that it scrolls."""
        self._heights = least, most
        self.textChanged.connect(self._fit)
        self._fit()

    def _fit(self) -> None:
        if self._heights:
            least, most = self._heights
            needed = round(self.document().size().height()) + self.height() - self.viewport().height()
            # A scroll bar takes some width, which changes the height; so there is none before it is needed.
            bar = Qt.ScrollBarPolicy.ScrollBarAsNeeded if needed > most else Qt.ScrollBarPolicy.ScrollBarAlwaysOff
            self.setVerticalScrollBarPolicy(bar)
            self.setFixedHeight(min(most, max(least, needed)))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

    def _cut(self) -> None:
        text = self.toPlainText()
        if self._most and len(text) > self._most:
            self.setPlainText(text[: self._most])
            self.moveCursor(QTextCursor.MoveOperation.End)


# ----- sound -----


class Sound(QObject):
    """One sound that can be played. Starting it stops the one that was playing."""

    moved = Signal(object)  # how far it is, 0 to 1; None once it is silent
    problem = Signal(str)

    _player = audio.Player()
    _playing: "Sound | None" = None

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.samples, self._rate = None, audio.RATE
        self._follow = QTimer(self, interval=40)
        self._follow.timeout.connect(self._tell)

    @property
    def seconds(self) -> float:
        return len(self.samples) / self._rate if self.samples is not None else 0.0

    def load(self, path: Path | None) -> None:
        """None gives its memory back."""
        self.stop()
        self.samples = None
        if path is not None:
            try:
                self.samples, self._rate = audio.read_audio(path)
            except (audio.AudioError, OSError):
                pass  # there is nothing to play, and Clip says so

    def toggle(self) -> None:
        if Sound._playing is self:
            self.stop()
        else:
            self.start()

    def start(self, fraction: float = 0.0) -> None:
        if self.samples is None:
            return
        Sound.stop_all()
        try:
            self._player.play(self.samples, self._rate, fraction)
        except audio.AudioError as error:
            self.problem.emit(str(error))
            return
        Sound._playing = self
        self._follow.start()
        self.moved.emit(fraction)

    def jump(self, fraction: float) -> None:
        if Sound._playing is self:
            self._player.seek(fraction)
        else:
            self.start(fraction)

    def stop(self) -> None:
        if Sound._playing is self:
            Sound.stop_all()

    @classmethod
    def stop_all(cls) -> None:
        cls._player.stop()
        sound, Sound._playing = Sound._playing, None
        if sound is not None:
            sound._follow.stop()
            sound.moved.emit(None)

    def _tell(self) -> None:
        if self._player.playing:
            self.moved.emit(self._player.fraction)
        else:
            self.stop()


class Waveform(QWidget):
    """The shape of a sound: a bar of 3 every 5 pixels, so a wider window shows more bars, not wider ones."""

    clicked = Signal(float)

    STEP, WIDTH = 5, 3

    def __init__(self, height: int = 40, tone: str = "wave_clone"):
        super().__init__()
        self._samples = None
        self._bars: np.ndarray | list[float] = []
        self._live = False
        self._tone = tone
        self._position: float | None = None
        self.setMinimumWidth(40)
        self.setFixedHeight(height)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    @property
    def room(self) -> int:
        """How many bars fit."""
        return max(1, (self.width() + self.STEP - self.WIDTH) // self.STEP)

    def set_samples(self, samples) -> None:
        self._samples, self._bars, self._live = samples, [], False
        self.setCursor(Qt.CursorShape.PointingHandCursor if samples is not None else Qt.CursorShape.ArrowCursor)
        self.set_position(None)

    def set_levels(self, levels: list[float], tone: str) -> None:
        """Bars from a microphone, the newest on the right."""
        self._live, self._bars, self._tone = True, levels, tone
        self.update()

    def set_position(self, position: float | None) -> None:
        """How much of it has been heard; None when it is not playing, and every bar is bright."""
        self._position = position
        self.update()

    def resizeEvent(self, event):
        if not self._live:
            self._bars = []

    def mousePressEvent(self, event):
        if self._samples is not None and event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(min(1.0, max(0.0, event.position().x() / self.width())))

    def paintEvent(self, event):
        room = self.room
        if self._live:
            bars = [0.0] * max(0, room - len(self._bars)) + list(self._bars)[-room:]
        elif self._samples is None:
            return
        else:
            if len(self._bars) == 0:
                self._bars = audio.waveform_bars(self._samples, room)
            bars = self._bars
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        colour = getattr(theme.colours(), self._tone)
        heard = self.width() if self._position is None else self._position * self.width()
        for index, height in enumerate(bars):
            x, tall = index * self.STEP, max(self.WIDTH, float(height) * self.height())
            painter.setOpacity(1.0 if x < heard else 0.42)
            theme.fill(painter, QRectF(x, (self.height() - tall) / 2, self.WIDTH, tall), self.WIDTH / 2, colour)


class Clip(QWidget):
    """A sound with its play button, its shape and its length."""

    problem = Signal(str)

    def __init__(self, name: str = "", height: int = 44, quiet: bool = False, large: bool = False):
        super().__init__()
        self.sound = Sound(self)
        self.button = PlayButton(name, quiet, 64 if large else 40)
        self.wave = Waveform(height)
        self.time = label(role="caption")
        self.time.setMinimumWidth(30)
        self.time.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.button.clicked.connect(self.sound.toggle)
        self.wave.clicked.connect(self.sound.jump)
        self.sound.moved.connect(self._show)
        self.sound.problem.connect(self.problem)
        self.setLayout(row(self.button, (self.wave, 1), self.time, gap=16 if large else 12))

    def load(self, path: Path | None) -> None:
        self.sound.load(path)
        self.button.setEnabled(self.sound.samples is not None)
        self.wave.set_samples(self.sound.samples)
        self._show(None)

    def _show(self, position: float | None) -> None:
        self.button.set_playing(position is not None)
        self.wave.set_position(position)
        if self.sound.samples is None:
            self.time.setText("missing")
        else:
            self.time.setText(clock(round(self.sound.seconds) if position is None else self.sound.seconds * position))

    def hideEvent(self, event):
        self.sound.stop()
