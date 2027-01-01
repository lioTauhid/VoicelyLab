"""The way into the app and out of it: the sign-in, then what the first start has to fetch, then the main window.

Whoever signed in before is asked nothing. But the account service is, at every start, and if it does not answer the
user can go on without the account, until the app is closed. What the account opens is in plan.py.
"""

from PySide6.QtCore import QObject, Qt, QTimer
from PySide6.QtWidgets import QApplication

from .. import paths
from ..account import Account, Answer, Session
from ..plan import PRO
from ..vault import Vault, VaultError
from . import setup_screen
from .service import Service
from .sign_in import SignIn
from .window import Window

SIGNED_OUT = "You have signed out."


class Gate(QObject):
    def __init__(self, server: str):
        super().__init__()
        self.account = Account(Vault(paths.account_dir()))
        self.sign_in = SignIn(server)  # one for the whole run; it only comes and goes
        self._service = Service(server, self)  # for the plan, while the main window is open
        self.setup: setup_screen.Setup | None = None
        self.window: Window | None = None
        self._left: list[Window] = []  # kept: a download that is just stopping still reports to its window
        self.sign_in.signed_in.connect(self._on_signed_in)
        self.sign_in.checked.connect(self._on_checked)
        self.sign_in.later.connect(self._on_later)
        self.sign_in.closed.connect(self._on_closed)

    def start(self) -> None:
        session = self.account.restore()
        if session is None:
            self.sign_in.ask(email=self.account.last_email, problem=self.account.problem)
        else:
            self.sign_in.check(session)
        self.sign_in.show()

    # ----- in -----

    def _on_signed_in(self, session: Session) -> None:
        self.account.sign_in(session)
        self.sign_in.check(session)

    def _on_checked(self, answer: Answer) -> None:
        if answer.ok:
            self.account.grant(answer.plan)
            self._enter()
        elif answer.refused:
            self.account.refuse(answer.message)
            self.sign_in.ask(email=self.account.last_email, problem=answer.message)
        else:
            self.sign_in.offer_again(answer.message, over=self.window is not None)

    def _on_later(self) -> None:
        self.account.go_on_without()
        self._enter()

    def _enter(self) -> None:
        """The next window is there before this one goes, or Qt would take it for the end of the app."""
        if self.window is not None:
            self._show_account()
        elif setup_screen.needed(self.account.plan):
            self.setup = setup_screen.Setup(self.account.plan)
            self.setup.done.connect(self._open_window)
            self.setup.show()
        else:
            self._open_window()
        self.sign_in.hide()

    def _open_window(self) -> None:
        self.window = Window(self.account.plan)
        who = self.window.sidebar.account
        who.sign_in.connect(self._sign_in_over)
        who.sign_out.connect(self._sign_out)
        who.check.connect(self._check_plan)
        self._show_account()
        self.window.show()

    def _show_account(self) -> None:
        session, plan = self.account.session, self.account.plan
        if plan != self.window.plan:
            self.window.set_plan(plan)
        self.window.sidebar.account.show_who(session.email if session else "", plan, self.account.problem)

    # ----- later, and out -----

    def _sign_in_over(self, tab: str) -> None:
        """From the main window, which waits behind it and stays as it is."""
        self.sign_in.ask(email=self.account.last_email)
        self.sign_in.choose(tab)
        self.sign_in.setWindowModality(Qt.WindowModality.ApplicationModal)
        self.sign_in.show()

    def _on_closed(self) -> None:
        if self.window is None:
            QTimer.singleShot(0, QApplication.quit)  # not at once, see Window.closeEvent
        else:
            self.account.go_on_without()  # an account that was never checked does not count
            self._show_account()

    def _check_plan(self) -> None:
        """Perhaps the user got Pro a moment ago."""
        if self.account.session is not None and not self._service.busy:
            self.window.say_plan("Checking your plan…")
            self._service.check(self.account.session, self._on_plan)

    def _on_plan(self, answer: Answer) -> None:
        if answer.refused:
            self.account.refuse(answer.message)
            self._go_out(problem=answer.message)
        elif answer.ok:
            self.account.grant(answer.plan)
            self._show_account()
            if answer.plan == PRO:
                self.window.say_plan("You are on Pro. Everything is open.", "good")
            else:
                self.window.say_plan("This account is on Free. If you have just paid, check again in a moment.")
        else:
            self.window.say_plan(answer.message, "bad")

    def _sign_out(self) -> None:
        try:
            self.account.sign_out()
        except VaultError as error:
            self.window.sidebar.account.show_who(
                self.account.session.email, self.account.plan, f"{error} You are still signed in."
            )
            return
        self._go_out(news=SIGNED_OUT)

    def _go_out(self, news: str = "", problem: str = "") -> None:
        """Back to the sign-in, which is there before the main window goes."""
        self._service.cancel()
        window, self.window = self.window, None
        self._left.append(window)
        self.sign_in.ask(news, self.account.last_email, problem)
        self.sign_in.setWindowModality(Qt.WindowModality.NonModal)
        self.sign_in.show()
        window.leave()
