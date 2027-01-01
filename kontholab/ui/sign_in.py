"""The window that comes first: signing in, making an account, and asking whether the account may use the app.

It shows one of four pages. What an answer means for the rest of the app is not decided here but in gate.py.
"""

from collections.abc import Callable

from PySide6.QtCore import QEvent, QRectF, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QPainter
from PySide6.QtWidgets import QFrame, QLineEdit, QSizePolicy, QWidget

from .. import APP_NAME, HOMEPAGE, __version__, account
from ..account import Answer, Registration, Session
from . import theme, widgets
from .options import Options
from .service import Service
from .widgets import Button, Check, Icon, IconButton, Segmented, column, label, line, row, strip

SIGN_IN, REGISTER = "Sign in", "Create an account"
WITHOUT = "Without an account you have what Free has: OmniVoice, and one voice of your own."
WIDTH = 380  # of the forms
FEATURES = (
    ("clone", "Clone a voice from a few seconds of recording."),
    ("speak", "Let it say any text, in Bangla or in English."),
    ("models", "Everything is made on this computer. Your recordings never leave it."),
)
AGREE_FIRST = "Please agree to these before you create your account."


class Field(QWidget):
    """A line to type in, with its name above it and what is wrong with it below."""

    def __init__(self, name: str, hint: str = "", secret: bool = False):
        super().__init__()
        self.name = name
        self.edit = QLineEdit(placeholderText=hint)
        self.edit.setAccessibleName(name)
        self.problem = label(role="caption", tone="bad", wrap=True)
        self.problem.hide()
        layout = column(self, gap=6)
        layout.addWidget(label(name, "label"))
        layout.addWidget(self.edit)
        layout.addWidget(self.problem)
        self.eye: IconButton | None = None
        if secret:
            self.eye = IconButton("eye", "Show password")
            self.eye.clicked.connect(lambda: self._show(self.edit.echoMode() == QLineEdit.EchoMode.Password))
            self.edit.setLayout(row(1, self.eye, margins=(0, 0, 2, 0)))
            self.edit.setTextMargins(0, 0, 34, 0)
            self._show(False)

    def _show(self, wanted: bool) -> None:
        self.edit.setEchoMode(QLineEdit.EchoMode.Normal if wanted else QLineEdit.EchoMode.Password)
        self.eye.icon_name = "eye_off" if wanted else "eye"
        self.eye.set_name("Hide password" if wanted else "Show password")
        self.eye.update()

    @property
    def text(self) -> str:
        return self.edit.text()

    def put(self, text: str) -> None:
        self.edit.setText(text)

    def say(self, problem: str) -> None:
        self.problem.setText(problem)
        self.problem.setVisible(bool(problem))


class Notice(QFrame):
    """Sentences in a frame, hidden while there are none: good news, or what went wrong and a way out of it."""

    def __init__(self, icon: str, tone: str, get_update: Callable[[], None] | None = None):
        super().__init__()
        self.setObjectName("panel")
        self.words = label(wrap=True)
        said = column(gap=4)
        said.addWidget(self.words)
        self.update_link: QWidget | None = None
        if get_update:
            self.update_link = _with_link("Keeps happening?", "Get the latest version", get_update)
            said.addWidget(self.update_link)
        mark = Icon(icon, tone)
        layout = row(mark, gap=10, margins=(12, 10, 12, 10))
        layout.setAlignment(mark, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(said, 1)
        self.setLayout(layout)
        self.hide()

    def say(self, text: str, with_link: bool = True) -> None:
        self.words.setText(text)
        self.setVisible(bool(text))
        if self.update_link is not None:
            self.update_link.setVisible(with_link)


class Agreement(QWidget):
    """The box to tick for a new account. Its words lead to what one agrees to."""

    def __init__(self):
        super().__init__()
        self.box = Check()
        self.box.setAccessibleName("I agree to the Terms, the Privacy Policy and the Refund Policy")
        self.box.setFixedWidth(30)
        self._words = label(wrap=True)
        self._words.setTextFormat(Qt.TextFormat.RichText)
        links = Qt.TextInteractionFlag
        self._words.setTextInteractionFlags(links.LinksAccessibleByMouse | links.LinksAccessibleByKeyboard)
        self._words.linkActivated.connect(lambda link: QDesktopServices.openUrl(QUrl(link)))
        self.problem = label(AGREE_FIRST, "caption", tone="bad", wrap=True)
        self.problem.hide()
        self.box.toggled.connect(lambda _: self.problem.hide())
        top = row(gap=0)
        top.addWidget(self.box, 0, Qt.AlignmentFlag.AlignTop)
        top.addWidget(self._words, 1)
        layout = column(self, gap=4)
        layout.addLayout(top)
        layout.addWidget(self.problem)
        self._write()

    def _write(self) -> None:
        link = f'<a style="color: {theme.colours().primary_text}; text-decoration: none" href="%s">%s</a>'
        terms, privacy, refunds = (
            link % place
            for place in (
                (account.TERMS, "Terms"),
                (account.PRIVACY, "Privacy Policy"),
                (account.REFUNDS, "Refund Policy"),
            )
        )
        self._words.setText(f"I agree to the {terms}, the {privacy} and the {refunds}.")

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.PaletteChange:  # its links have the colour of the other theme
            self._write()


class SignIn(QWidget):
    signed_in = Signal(object)  # the Session: the password was right
    checked = Signal(object)  # the Answer: whether the account may use the app
    later = Signal()  # go on without an account
    closed = Signal()  # by the user

    def __init__(self, server: str):
        super().__init__()
        self.setObjectName("page")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(820, 560)
        theme.set_appearance(Options(self).get("appearance"))
        self.service = Service(server, self)
        self._session: Session | None = None  # the one that is being checked
        self._code_for = ""  # the email of a new account, until its code was right
        self._waiting: tuple[Button, str] | None = None  # what was pressed, and what it says at other times

        self.tabs = Segmented("Account", [SIGN_IN, REGISTER])
        self.tabs.changed.connect(self.choose)
        self._pages = {
            "sign in": self._build_sign_in(),
            "register": self._build_register(),
            "code": self._build_code(),
            "check": self._build_check(),
        }
        self._forms = QWidget()
        self._forms.setFixedWidth(WIDTH)
        forms = column(self._forms)
        forms.addWidget(self.tabs, alignment=Qt.AlignmentFlag.AlignLeft)
        forms.addSpacing(24)
        for page in self._pages.values():
            forms.addWidget(page)
        forms.addStretch(1)
        content = QWidget()
        content.setLayout(row(1, self._forms, 1, margins=(24, 48, 24, 32)))
        self.setLayout(row(_Side(), (widgets.scroll(content), 1), gap=0))
        self._show_page("sign in")
        area = self.screen().availableGeometry()
        self.resize(min(980, area.width() - 40), min(680, area.height() - 60))

    # ----- layout -----

    @staticmethod
    def _page(*parts: QWidget) -> QWidget:
        page = QWidget()
        layout = column(page, gap=16)
        for part in parts:
            layout.addWidget(part)
        return page

    def _build_sign_in(self) -> QWidget:
        self.email, self.password = Field("Email", "name@example.com"), Field("Password", secret=True)
        self.email.edit.returnPressed.connect(lambda: self.submit() if self.password.text else self._to(self.password))
        self.password.edit.returnPressed.connect(self.submit)
        self.news = Notice("check", "primary_text")
        self.problem = Notice("warn", "danger", self._get_update)
        self.enter = _wide(Button(SIGN_IN, "primary", large=True), self.submit)
        self.without = _wide(Button("Sign in later", large=True), self.later.emit)
        return self._page(
            label("Use the email and password of your toolxbd.com account.", tone="muted", wrap=True),
            self.news,
            self.email,
            self.password,
            self.problem,
            self.enter,
            line(),
            self.without,
            label(f"{WITHOUT} The next start asks again.", "caption", wrap=True),
        )

    def _build_register(self) -> QWidget:
        self.new = {
            "full_name": Field("Full name", "Your name"),
            "username": Field("User name", "tanvir123"),
            "email": Field("Email", "name@example.com"),
            "phone_number": Field("Phone (optional)", "+880 17XX-XXXXXX"),
            "password": Field("Password", f"At least {account.PASSWORD_LEAST} characters", secret=True),
        }
        for field in self.new.values():
            field.edit.returnPressed.connect(self.register)
        self.agreement = Agreement()
        self.register_problem = Notice("warn", "danger", self._get_update)
        self.create = _wide(Button("Create account", "primary", large=True), self.register)
        about = f"This makes your toolxbd.com account. A {account.CODE_LENGTH}-digit code comes to your email."
        return self._page(
            label(about, tone="muted", wrap=True),
            _pair(self.new["full_name"], self.new["username"]),
            _pair(self.new["email"], self.new["phone_number"]),
            self.new["password"],
            self.agreement,
            self.register_problem,
            self.create,
        )

    def _build_code(self) -> QWidget:
        self.sent = label(wrap=True)
        self.code = Field("Code", f"{account.CODE_LENGTH} digits")
        self.code.edit.setInputMethodHints(Qt.InputMethodHint.ImhDigitsOnly)
        self.code.edit.textEdited.connect(lambda typed: self.code.put(account.code_digits(typed)))
        self.code.edit.returnPressed.connect(self.verify)
        self.code_news = Notice("check", "primary_text")
        self.code_problem = Notice("warn", "danger", self._get_update)
        self.confirm = _wide(Button("Verify email", "primary", large=True), self.verify)
        ways, again = QWidget(), _with_link("No code?", "Send a new one", self.new_code)
        self.send_again = again.findChild(Button)
        links = column(ways)
        links.addWidget(again)
        links.addWidget(_with_link("Wrong email?", "Start over", self.start_over))
        return self._page(
            label("Verify your email", "heading"),
            self.sent,
            label("It can take a minute, and sometimes it lands in Spam or Junk.", "caption", wrap=True),
            self.code_news,
            self.code,
            self.code_problem,
            self.confirm,
            ways,
        )

    def _build_check(self) -> QWidget:
        self.checking = label(role="heading")
        self.who = label(tone="muted", wrap=True)
        self.bar = widgets.progress_bar("Checking your account")
        self.bar.setRange(0, 0)  # nobody knows how long it takes
        self.check_problem = Notice("warn", "danger", self._get_update)
        self.again = Button("Try again", "primary", icon="again", large=True)
        self.again.clicked.connect(lambda: self.check(self._session))
        self.skip = Button("Sign in later", large=True)
        self.skip.clicked.connect(self.later)
        self.leave = Button("Quit", large=True)
        self.leave.clicked.connect(self.close)
        self._ways = strip(self.again, self.skip, self.leave, 1)
        self.skip_note = label(f"{WITHOUT} The next start tries your account again.", "caption", wrap=True)
        return self._page(self.checking, self.who, self.bar, self.check_problem, self._ways, self.skip_note)

    # ----- which page -----

    def _show_page(self, name: str) -> None:
        for other, page in self._pages.items():
            page.setVisible(other == name)
        self.tabs.setVisible(name != "check")

    def ask(self, news: str = "", email: str = "", problem: str = "") -> None:
        """The form for signing in, with something to say above it."""
        self.service.cancel()
        self._stop_waiting()
        if email:
            self.email.put(email)
        for field in (self.email, self.password):
            field.say("")
        self.password.put("")
        self.news.say(news)
        self.problem.say(problem, with_link=False)
        self.choose(SIGN_IN)

    def choose(self, tab: str) -> None:
        """An email that was typed on one page is there on the other too."""
        self.tabs.choose(tab)
        mine, new = self.email, self.new["email"]
        if tab == SIGN_IN:
            mine.put(mine.text or new.text)
            self._show_page("sign in")
            self._to(self.password if mine.text else mine)
        elif self._code_for:
            self._show_page("code")
            self._to(self.code)
        else:
            new.put(new.text or mine.text)
            self._show_page("register")
            self._to(next((field for field in self.new.values() if not field.text), self.new["full_name"]))

    @staticmethod
    def _to(field: Field) -> None:
        field.edit.setFocus()
        field.edit.selectAll()

    def _wait(self, button: Button, words: str) -> None:
        """A request is on its way. Until its answer, nothing else can be asked for."""
        self._waiting = button, button.text()
        button.setText(words)
        self._forms.setEnabled(False)

    def _stop_waiting(self) -> None:
        if self._waiting:
            button, words = self._waiting
            self._waiting = None
            button.setText(words)
            self._forms.setEnabled(True)

    @staticmethod
    def _get_update() -> None:
        """A version that is too old for the account service could not say so once it is open: it never opens."""
        QDesktopServices.openUrl(QUrl(HOMEPAGE))

    # ----- signing in -----

    def submit(self) -> None:
        email = self.email.text.strip()
        self.email.put(email)
        self.email.say(account.email_problem(email))
        self.password.say("" if self.password.text else "Enter your password.")
        self.problem.say("")
        wrong = next((field for field in (self.email, self.password) if field.problem.text()), None)
        if wrong:
            self._to(wrong)
            return
        self._wait(self.enter, "Signing in…")
        self.service.sign_in(email, self.password.text, self._on_signed_in)

    def _on_signed_in(self, answer: Answer) -> None:
        self._stop_waiting()
        if answer.ok:
            self.password.put("")  # it is not needed any more
            self.signed_in.emit(answer.session)
            return
        self.news.say("")
        self.problem.say(answer.message)
        if answer.refused:
            self.password.put("")
        self._to(self.password)

    # ----- making an account -----

    def register(self) -> None:
        wanted = Registration.typed(**{name: field.text for name, field in self.new.items()})
        problems, agreed = wanted.problems(), self.agreement.box.isChecked()
        for name, field in self.new.items():
            field.put(getattr(wanted, name))  # as it is sent
            field.say(problems.get(name, ""))
        self.agreement.problem.setVisible(not agreed)
        self.register_problem.say("")
        if problems:
            self._to(next(field for name, field in self.new.items() if name in problems))
        elif not agreed:
            self.agreement.box.setFocus()
        else:
            self._wait(self.create, "Creating your account…")
            self.service.register(wanted, lambda answer: self._on_registered(wanted.email, answer))

    def _on_registered(self, email: str, answer: Answer) -> None:
        self._stop_waiting()
        if not answer.ok:
            self.register_problem.say(answer.message, with_link=answer.outdated)
            said = answer.message.lower().replace("username", "user name")  # such as "Username already taken."
            self._to(next((f for f in self.new.values() if said.startswith(f.name.lower())), self.new["full_name"]))
            return
        self._code_for = email
        self.new["password"].put("")
        self.sent.setText(answer.message)
        self._clear_code()
        self.choose(REGISTER)

    def _clear_code(self) -> None:
        self.code.put("")
        self.code.say("")
        self.code_news.say("")
        self.code_problem.say("")

    def verify(self) -> None:
        code = self.code.text
        self.code_problem.say("")
        self.code.say("" if len(code) == account.CODE_LENGTH else f"The code has {account.CODE_LENGTH} digits.")
        if self.code.problem.text():
            self._to(self.code)
            return
        self._wait(self.confirm, "Verifying…")
        self.service.verify(self._code_for, code, self._on_verified)

    def _on_verified(self, answer: Answer) -> None:
        self._stop_waiting()
        if not answer.ok:
            self.code_problem.say(answer.message, with_link=answer.outdated)
            self._to(self.code)
            return
        email, self._code_for = self._code_for, ""
        for field in self.new.values():
            field.put("")
        self.agreement.box.setChecked(False)
        self._clear_code()
        self.ask("Your email is verified. Sign in with your new account.", email)

    def new_code(self) -> None:
        self._clear_code()
        self._wait(self.send_again, "Sending…")
        self.service.new_code(self._code_for, self._on_new_code)

    def _on_new_code(self, answer: Answer) -> None:
        self._stop_waiting()
        if answer.ok:
            self.code_news.say(answer.message)
        else:
            self.code_problem.say(answer.message, with_link=answer.outdated)
        self._to(self.code)

    def start_over(self) -> None:
        """Back to the form as it was sent: the code went to an email that is not the user's."""
        self._code_for = ""
        self.choose(REGISTER)
        self._to(self.new["email"])

    # ----- whether the account may use the app -----

    def check(self, session: Session) -> None:
        self._session = session
        self.checking.setText("Checking your account…")
        self.who.setText(f"Signed in as {session.email}.")
        self.bar.show()
        self.check_problem.say("")
        self._ways.hide()
        self.skip_note.hide()
        self._show_page("check")
        self.service.check(session, self.checked.emit)

    def offer_again(self, problem: str, over: bool) -> None:
        """There was no answer. `over` the main window, going back to it is the only other way on."""
        self.checking.setText("Your account could not be checked")
        self.bar.hide()
        self.check_problem.say(problem)
        self.skip.setVisible(not over)
        self.skip_note.setVisible(not over)
        self.leave.setText("Cancel" if over else "Quit")
        self._ways.show()
        self.again.setFocus()

    # ----- the window -----

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.again.hasFocus():
            self.again.click()
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event):
        self.service.cancel()
        self._stop_waiting()
        event.accept()
        self.closed.emit()


class _Side(QFrame):
    """What the app is, on the left."""

    def __init__(self):
        super().__init__()
        self.setObjectName("ground")
        self.setFixedWidth(340)
        layout = column(self, (32, 48, 32, 28), 16)
        layout.addWidget(_Mark())
        layout.addSpacing(4)
        layout.addWidget(label("Your voice, saying anything", "title", wrap=True))
        layout.addSpacing(4)
        for icon, words in FEATURES:
            mark = Icon(icon, "primary_text")
            feature = row(mark, gap=12)
            feature.setAlignment(mark, Qt.AlignmentFlag.AlignTop)
            feature.addWidget(label(words, wrap=True), 1)
            layout.addLayout(feature)
        layout.addStretch(1)
        layout.addWidget(label(f"{APP_NAME} {__version__}", "caption"))


class _Mark(QWidget):
    """The app icon and its name."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(40)
        self.setAccessibleName(APP_NAME)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        theme.draw_mark(painter, QRectF(0, 0, 40, 40))
        painter.setFont(theme.font("heading"))
        painter.setPen(theme.colours().ink)
        painter.drawText(self.rect().adjusted(52, 0, 0, 0), Qt.AlignmentFlag.AlignVCenter, APP_NAME)


def _wide(button: Button, act: Callable[[], None]) -> Button:
    button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
    button.clicked.connect(lambda: act())
    return button


def _with_link(words: str, link: str, act: Callable[[], None]) -> QWidget:
    button = Button(link, "link")
    button.clicked.connect(lambda: act())
    return strip(label(words, "caption"), button, 1, gap=2)


def _pair(left: QWidget, right: QWidget) -> QWidget:
    """Two fields side by side. They stay level when one of them has something to say."""
    both = strip(gap=12)
    for field in (left, right):
        both.layout().addWidget(field, 1, Qt.AlignmentFlag.AlignTop)
    return both
