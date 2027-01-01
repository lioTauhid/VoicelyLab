"""The left side of the window: the tools, the user's voices, everything that is kept, and who is signed in."""

import sys

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QFontMetricsF, QPainter
from PySide6.QtWidgets import QAbstractButton, QFrame, QSizePolicy, QWidget

from .. import APP_NAME, voices
from ..plan import GUEST, PRO, Plan
from . import theme
from .library import Library
from .sign_in import REGISTER, SIGN_IN
from .widgets import Confirm, Ringed, add_menu, column, label, line, scroll, set_tone

TOOLS = (("clone", "Clone"), ("speak", "Read long text"), ("dub", "Dub a video"), ("transcribe", "Transcribe"))
KEPT = (("voices", "All voices"), ("models", "Models"), ("settings", "Settings"))
COMING = {"speak", "dub", "transcribe"}  # shown, but not made yet
# On a Mac the window has no bar of its own: its three buttons lie on this side.
TOP = 44 if sys.platform == "darwin" else 16


class _Row(Ringed, QAbstractButton):
    """A line in the sidebar, green while it shows what is on the screen."""

    HEIGHT = 38

    def __init__(self, text: str):
        super().__init__()
        self.note = ""  # a word at its right end
        self.setText(text)
        self.setCheckable(True)
        self.setAccessibleName(text)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)

    def sizeHint(self) -> QSize:
        return QSize(100, self.HEIGHT)

    def set_note(self, note: str) -> None:
        self.note = note
        self.update()

    def nextCheckState(self):
        pass  # the window decides what is chosen

    def _picture(self, painter: QPainter, c: theme.Colours) -> int:
        """Draw what stands before the name; returns where the name begins."""
        raise NotImplementedError

    def paintEvent(self, event):
        c = theme.colours()
        painter, box = self.start_painting(10)
        if self.isChecked() or self.active:
            theme.fill(painter, box, 10, c.primary_soft if self.isChecked() else c.raised)
        x = self._picture(painter, c)
        room = self.width() - x - 10
        if self.note:
            font = theme.font("caption")
            painter.setFont(font)
            painter.setPen(c.ink_muted)
            right = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight
            painter.drawText(QRectF(x, 0, room, self.height()), right, self.note)
            room -= QFontMetricsF(font).horizontalAdvance(self.note) + 8
        font = theme.font("label")
        painter.setFont(font)
        painter.setPen(self._ink(c))
        name = QFontMetricsF(font).elidedText(self.text(), Qt.TextElideMode.ElideRight, room)
        painter.drawText(QRectF(x, 0, room, self.height()), Qt.AlignmentFlag.AlignVCenter, name)
        self.setToolTip(self.text() if name != self.text() else "")

    def _ink(self, c: theme.Colours) -> str:
        return c.ink


class ScreenRow(_Row):
    """A screen of the app; one that is not made yet says so."""

    def __init__(self, icon: str, text: str, coming: bool = False):
        super().__init__(text)
        self._icon, self._coming = icon, coming
        if coming:
            self.set_note("Soon")
            self.setEnabled(False)
            self.setAccessibleName(f"{text}, coming soon")
            self.setCursor(Qt.CursorShape.ArrowCursor)

    def _ink(self, c: theme.Colours) -> str:
        return c.ink_muted if self._coming else c.primary_text if self.isChecked() else c.ink

    def _picture(self, painter: QPainter, c: theme.Colours) -> int:
        colour = c.primary_text if self.isChecked() else c.ink_muted
        theme.draw_icon(painter, self._icon, QRectF(10, (self.height() - 20) / 2, 20, 20), colour)
        return 40


class VoiceRow(_Row):
    """A saved voice with a small picture of its sound, or the way to a new one."""

    HEIGHT = 44

    def __init__(self, text: str, shape=None):
        super().__init__(text)
        self._shape = shape

    def set_open(self, is_open: bool) -> None:
        """What the plan does not open says so, and a click on it says more."""
        self.set_note("" if is_open else "Pro")
        self.setAccessibleName(self.text() if is_open else f"{self.text()}, needs Pro")

    def _ink(self, c: theme.Colours) -> str:
        return c.ink_muted if self.note else c.ink

    def _picture(self, painter: QPainter, c: theme.Colours) -> int:
        if self._shape is None:
            theme.draw_icon(painter, "plus", QRectF(17, 12, 20, 20), self._ink(c))
        else:
            for place, height in enumerate(self._shape):
                tall = max(3.0, float(height) * 24)
                colour = c.line_strong if self.note else c.wave_clone
                theme.fill(painter, QRectF(10.5 + place * 4.25, 22 - tall / 2, 3, tall), 1.5, colour)
        return 54


class AccountBox(QWidget):
    """Who is signed in and on which plan, and the way out; or the way in."""

    sign_in = Signal(str)  # SIGN_IN or REGISTER
    sign_out = Signal()
    get_pro = Signal()
    check = Signal()  # ask for the plan once more

    def __init__(self):
        super().__init__()
        self.row, self.guest = ScreenRow("person", ""), ScreenRow("person", SIGN_IN)
        menu = {"Get Pro…": self.get_pro.emit, "Check my plan again": self.check.emit, "Sign out…": self._ask_first}
        self._get_pro = add_menu(self.row, menu).actions()[0]
        add_menu(self.guest, {f"{tab}…": lambda tab=tab: self.sign_in.emit(tab) for tab in (SIGN_IN, REGISTER)})
        self.news = label(role="caption", wrap=True)
        self.news.setContentsMargins(10, 0, 10, 0)
        self._read = QTimer(self, singleShot=True, interval=12_000, timeout=lambda: self.say(""))
        self.ask = Confirm("Sign out? What is still being made or downloaded stops.", stacked=True)
        self.ask.yes.setText("Sign out")
        self.ask.no.setText("Stay")
        self.ask.setContentsMargins(10, 4, 10, 4)
        self.ask.answered.connect(self._answered)
        layout = column(self, gap=8)
        layout.addWidget(line())
        for part in (self.news, self.ask, self.row, self.guest):
            layout.addWidget(part)
        self.show_who("", GUEST)

    def show_who(self, email: str, plan: Plan, problem: str = "") -> None:
        """No email: nobody is signed in."""
        self.row.setText(email)
        self.row.set_note(plan.name)
        self.row.setAccessibleName(f"Signed in as {email}, on {plan.name}")
        self.row.setVisible(bool(email))
        self._get_pro.setVisible(plan != PRO)
        self.guest.setVisible(not email)
        self.say(problem, "bad")
        self.ask.hide()

    def say(self, words: str, tone: str = "") -> None:
        """A few words above the account. They go again, unless something is wrong."""
        set_tone(self.news, tone)
        self.news.setText(words)
        self.news.setVisible(bool(words))
        self._read.start() if words and tone != "bad" else self._read.stop()

    def _ask_first(self) -> None:
        self.row.hide()
        self.say("")
        self.ask.show()
        self.ask.no.setFocus(Qt.FocusReason.OtherFocusReason)

    def _answered(self, yes: bool) -> None:
        self.ask.hide()
        self.row.show()
        if yes:
            self.sign_out.emit()


class _Brand(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(28)
        self.setAccessibleName(APP_NAME)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        theme.draw_mark(painter, QRectF(6, 0, 28, 28))
        painter.setFont(theme.font("heading"))
        painter.setPen(theme.colours().ink)
        painter.drawText(self.rect().adjusted(44, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter, APP_NAME)


class Sidebar(QFrame):
    go = Signal(str)  # the name of a screen
    picked = Signal(object)  # a voice

    def __init__(self, library: Library):
        super().__init__()
        self.setObjectName("side")
        self.setFixedWidth(232)
        self._library = library
        self._screen = ""
        self.screens: dict[str, _Row] = {}
        self.rows: dict[str, VoiceRow] = {}  # by the id of the voice

        layout = column(self, (12, TOP, 12, 12), 16)
        layout.addWidget(_Brand())
        layout.addLayout(self._build_screens(TOOLS))
        saved = QWidget()
        self._list = column(saved, gap=0)
        heading = label("Your voices", "caption")
        heading.setContentsMargins(10, 0, 10, 4)
        self._list.addWidget(heading)
        new = self.screens["new"] = VoiceRow("New voice")
        new.clicked.connect(lambda: self.go.emit("new"))
        self._list.addWidget(new)
        self._list.addStretch(1)
        kept = scroll(saved, "onsurface")
        kept.setMinimumHeight(66)  # the heading and one voice, when what is said below takes more room
        layout.addWidget(kept, 1)
        layout.addLayout(self._build_screens(KEPT))
        self.account = AccountBox()
        layout.addWidget(self.account)

        library.listed.connect(self._refresh)
        self._refresh()

    def _build_screens(self, wanted):
        rows = column(gap=2)
        for name, title in wanted:
            row = self.screens[name] = ScreenRow(name, title, name in COMING)
            row.clicked.connect(lambda _=False, name=name: self.go.emit(name))
            rows.addWidget(row)
        return rows

    def show_screen(self, name: str) -> None:
        self._screen = name
        self._refresh()

    def _refresh(self) -> None:
        saved = {voice.id: voice for voice in self._library.voices}
        for gone in set(self.rows) - set(saved):
            self.rows.pop(gone).deleteLater()
        for place, voice in enumerate(saved.values()):
            if voice.id not in self.rows:
                self.rows[voice.id] = self._new_row(voice)
                self._list.insertWidget(1 + place, self.rows[voice.id])  # below the heading
            self.rows[voice.id].setText(voice.name)
            self.rows[voice.id].set_open(not self._library.is_locked(voice))
        self.screens["new"].set_open(self._library.has_room)
        for name, row in self.screens.items():
            row.setChecked(name == self._screen)
        for voice_id, row in self.rows.items():
            chosen = self._library.voice
            row.setChecked(self._screen == "clone" and chosen is not None and chosen.id == voice_id)

    def _new_row(self, voice: voices.Voice) -> VoiceRow:
        row = VoiceRow(voice.name, self._library.shape(voice))
        row.clicked.connect(lambda: self.picked.emit(self._library.find(voice.id)))
        return row
