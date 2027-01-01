"""What the user's plan does not open, said in place of doing it, and the way to get it."""

from PySide6.QtCore import QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QDialog, QWidget

from .. import APP_NAME
from ..plan import UPGRADE
from .sign_in import REGISTER, SIGN_IN
from .widgets import Button, column, label, row, set_tone


class Offer(QDialog):
    """Somebody who is signed in gets Pro in the browser, and then lets the app look again. Anybody else needs an
    account first, and may have Pro already."""

    sign_in = Signal(str)  # SIGN_IN or REGISTER
    check = Signal()  # ask the account service for the plan once more

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("page")
        self.setWindowTitle(f"{APP_NAME} Pro")
        self.setFixedWidth(480)
        self.title, self.words = label(role="title", wrap=True), label(wrap=True)
        self.account_first = label("Pro belongs to an account. Sign in, or create one.", tone="muted", wrap=True)
        self.news = label(role="caption", wrap=True)
        self.get = Button("Get Pro", "primary")
        self.get.clicked.connect(self._get)
        self.again = Button("Check again", icon="again")
        self.again.setToolTip("Asks toolxbd.com which plan you have now")
        self.again.clicked.connect(self.check)
        self.enter, self.register = Button(SIGN_IN, "primary"), Button(REGISTER)
        self.enter.clicked.connect(lambda: self._go(SIGN_IN))
        self.register.clicked.connect(lambda: self._go(REGISTER))
        self.close_it = Button("Not now")
        self.close_it.clicked.connect(self.reject)
        layout = column(self, (28, 24, 28, 24), 10)
        for part in (self.title, self.words, self.account_first, self.news):
            layout.addWidget(part)
        layout.addSpacing(8)
        layout.addLayout(row(self.get, self.enter, self.again, self.register, 1, self.close_it))

    def show_offer(self, title: str, words: str, guest: bool) -> None:
        self.title.setText(title)
        self.words.setText(words)
        self.account_first.setVisible(guest)
        for button in (self.enter, self.register):
            button.setVisible(guest)
        for button in (self.get, self.again):
            button.setVisible(not guest)
        self.say("")
        self.open()
        (self.enter if guest else self.get).setFocus()

    def say(self, words: str, tone: str = "") -> None:
        """What came of looking again."""
        set_tone(self.news, tone)
        self.news.setText(words)
        self.news.setVisible(bool(words))
        self.adjustSize()

    def _get(self) -> None:
        QDesktopServices.openUrl(QUrl(UPGRADE))
        self.say("Your account is open in the browser. Once you have Pro there, press Check again.")

    def _go(self, tab: str) -> None:
        self.accept()
        self.sign_in.emit(tab)
