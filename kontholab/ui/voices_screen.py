"""All voices as cards: hear, use, rename and delete them."""

import time

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QGridLayout, QLineEdit, QWidget

from .. import audio, catalog, voices
from ..text import guess_language
from . import widgets
from .library import Library
from .widgets import Button, Clip, Confirm, DropBox, OneLine, column, head, label, more_button, row, strip

ACROSS = 3


def when(moment: float) -> str:
    """A day in words, such as "today" or "21 Dec"."""
    then, now = time.localtime(moment), time.localtime()
    if then[:3] == now[:3]:
        return "today"
    if then[:3] == time.localtime(time.time() - 86_400)[:3]:
        return "yesterday"
    return time.strftime("%d %b" if then.tm_year == now.tm_year else "%d %b %Y", then).lstrip("0")


class _Name(QLineEdit):
    """A name being changed: Return or a click elsewhere keeps it, Escape does not."""

    done = Signal(bool)

    def __init__(self):
        super().__init__()
        self.setAccessibleName("Voice name")
        self.editingFinished.connect(lambda: self.done.emit(True))

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.done.emit(False)
        else:
            super().keyPressEvent(event)


class VoiceCard(QFrame):
    used = Signal(object)

    def __init__(self, voice: voices.Voice, library: Library):
        super().__init__()
        self.setObjectName("panel")
        self._voice, self._library = voice, library
        self._shown = ""
        self.name = OneLine(role="heading")
        self.edit = _Name()
        self.edit.done.connect(self._renamed)
        self.more = more_button(f"More for {voice.name}", {"Rename": self._rename, "Delete…": self._ask_first})
        self.clip = Clip(voice.name, 56, quiet=True)
        self.clip.problem.connect(self._show_problem)
        self._facts = OneLine(role="caption")
        self.use = Button("Use")
        self.use.clicked.connect(lambda: self.used.emit(voice))
        self.ask = Confirm("Delete this voice and its recording?", stacked=True)
        self.ask.answered.connect(self._answered)

        layout = column(self, (18, 14, 18, 18), 10)
        top = row((self.name, 1), (self.edit, 1), self.more)
        top.addStrut(40)  # room for the field, so nothing jumps when the name is changed
        layout.addLayout(top)
        layout.addWidget(self.clip)
        self._foot = strip((self._facts, 1), self.use)
        layout.addWidget(self._foot)
        layout.addWidget(self.ask)
        layout.addStretch(1)
        self.edit.hide()
        self.ask.hide()
        self.refresh()

    def refresh(self) -> None:
        voice = self._voice
        self.name.setText(voice.name)
        self.clip.button.set_name(voice.name)
        self.more.set_name(f"More for {voice.name}")
        locked = self._library.is_locked(voice)
        self.use.set_icon("lock" if locked else "")
        self.use.setText("Pro" if locked else "Use")
        self.use.setAccessibleName(f"{voice.name} needs Pro" if locked else f"Use {voice.name}")
        if self._shown != str(voice.wav):
            self._shown = str(voice.wav)
            self.clip.load(voice.wav)
        facts = [catalog.LANGUAGES[guess_language(voice.transcript)]] if voice.transcript else ["Words missing"]
        if voice.used:
            facts.append(f"used {when(voice.used)}")
        self._facts.setText(" · ".join(facts))

    def _show_problem(self, message: str) -> None:
        self._facts.setText(message)

    def _rename(self) -> None:
        self.name.hide()
        self.edit.setText(self._voice.name)
        self.edit.show()
        self.edit.setFocus()
        self.edit.selectAll()

    def _renamed(self, keep: bool) -> None:
        if self.edit.isHidden():
            return  # hiding it takes its focus, which ends the change a second time
        self.edit.hide()
        self.name.show()
        if keep:
            self._library.rename(self._voice, self.edit.text())

    def _ask_first(self) -> None:
        self._foot.hide()
        self.ask.ask("Delete this voice and its recording?")

    def _answered(self, yes: bool) -> None:
        self.ask.hide()
        self._foot.show()
        if yes:
            self.clip.sound.stop()
            self._library.delete(self._voice)


class VoicesScreen(QWidget):
    new = Signal()
    used = Signal(object)

    def __init__(self, library: Library):
        super().__init__()
        self._library = library
        self.cards: dict[str, VoiceCard] = {}  # by the id of the voice
        add = Button("New voice", "primary", icon="mic")
        add.clicked.connect(self.new)
        layout = column(self)
        layout.addWidget(head(label("All voices", "title"), 1, add))
        content = QWidget()
        inside = column(content, (24, 0, 24, 24))
        self._grid = QGridLayout()
        self._grid.setSpacing(16)
        for place in range(ACROSS):
            self._grid.setColumnStretch(place, 1)
            self._grid.setColumnMinimumWidth(place, 1)
        inside.addLayout(self._grid)
        inside.addStretch(1)
        layout.addWidget(widgets.scroll(content), 1)

        self._empty = DropBox()
        self._empty.setMinimumHeight(190)
        self._invite = label(role="label")
        record = Button("Record", icon="mic")
        record.clicked.connect(self.new)
        self._empty.add(self._invite, label(f"{audio.BEST_REFERENCE} is best", "caption"), record)
        library.listed.connect(self._refresh_if_seen)
        library.updated.connect(lambda _: self._refresh_if_seen())

    def showEvent(self, event):
        self._refresh()

    def _refresh_if_seen(self) -> None:
        if self.isVisible():
            self._refresh()

    def _refresh(self) -> None:
        saved = {voice.id: voice for voice in self._library.voices}
        for gone in set(self.cards) - set(saved):
            card = self.cards.pop(gone)
            self._grid.removeWidget(card)
            card.hide()
            card.deleteLater()
        for voice in saved.values():
            if voice.id not in self.cards:
                self.cards[voice.id] = VoiceCard(voice, self._library)
                self.cards[voice.id].used.connect(self.used)
            self.cards[voice.id].refresh()
        self._invite.setText("Add another voice" if saved else "Add your first voice")
        for place, card in enumerate([*(self.cards[voice_id] for voice_id in saved), self._empty]):
            self._grid.addWidget(card, place // ACROSS, place % ACROSS)
