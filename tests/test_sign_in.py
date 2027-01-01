"""From the first window to the last one, driven like a user would, with a stand-in for the account service."""

import time

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLabel, QScrollArea

from kontholab import HOMEPAGE, account, downloads, paths
from kontholab.account import Account, Session
from kontholab.plan import FREE, GUEST, PRO, PRO_PACKAGES
from kontholab.ui import setup_screen, sign_in
from kontholab.ui.gate import SIGNED_OUT, Gate
from kontholab.ui.sign_in import REGISTER, SIGN_IN
from kontholab.vault import Vault, VaultError
from tests.fake_account import EMAIL, PASSWORD, REGISTERED, TOKEN, FakeAccount, wait_a_moment


@pytest.fixture
def fake():
    server = FakeAccount()
    yield server
    server.close()


@pytest.fixture
def quits(monkeypatch):
    """How often the app would have ended."""
    asked = []
    monkeypatch.setattr(QApplication, "quit", lambda *_: asked.append(True))
    return asked


@pytest.fixture
def start(app, fake, quits, monkeypatch):
    """Gives a function that starts the app, with everything there that a first start would fetch."""
    monkeypatch.setattr(setup_screen, "needed", lambda plan: False)
    monkeypatch.setattr(downloads, "missing", lambda files, root: [])
    gates = []

    def start():
        gates.append(Gate(fake.url))
        gates[-1].start()
        return gates[-1]

    yield start
    for gate in gates:
        for window in (gate.window, gate.setup, gate.sign_in):
            if window is not None:
                window.close()
    app.processEvents()


@pytest.fixture
def opened(monkeypatch):
    """The pages that would open in the browser."""
    pages = []
    monkeypatch.setattr(sign_in.QDesktopServices, "openUrl", lambda url: pages.append(url.toString()))
    return pages


def saved():
    return Account(Vault(paths.account_dir()))


def keep_signed_in():
    saved().sign_in(Session(EMAIL, TOKEN))


def page(window):
    return next(name for name, page in window._pages.items() if page.isVisible())


def fill_in(window, **other):
    window.choose(REGISTER)
    values = {"full_name": "Khan", "username": "khan123", "email": EMAIL, "password": PASSWORD} | other
    for name, value in values.items():
        window.new[name].put(value)
    window.agreement.box.setChecked(True)


def type_in(window, email=EMAIL, password=PASSWORD):
    window.email.put(email)
    window.password.put(password)
    window.enter.click()


# ----- starting -----


def test_the_first_start_asks_who_it_is(start, fake):
    gate = start()
    window = gate.sign_in
    assert window.isVisible() and page(window) == "sign in" and gate.window is None
    assert not window.problem.isVisible() and not window.news.isVisible() and fake.requests == []


def test_who_signed_in_before_is_not_asked_again(start, fake, until, quits):
    keep_signed_in()
    fake.hold.clear()
    gate = start()
    assert page(gate.sign_in) == "check" and EMAIL in gate.sign_in.who.text() and not gate.sign_in.tabs.isVisible()
    assert gate.window is None  # not before there is an answer
    fake.hold.set()
    until(lambda: gate.window)
    assert gate.window.isVisible() and not gate.sign_in.isVisible()
    assert gate.window.sidebar.account.row.text() == EMAIL and not gate.window.sidebar.account.guest.isVisible()
    assert [request.path for request in fake.requests] == [account.PACKAGES]
    gate.window.close()
    until(lambda: quits)


def test_what_the_first_start_fetches_comes_after_the_sign_in(start, monkeypatch, until):
    from PySide6.QtCore import Signal
    from PySide6.QtWidgets import QWidget

    class Setup(QWidget):
        done = Signal()

        def __init__(self, plan):
            super().__init__()
            self.plan = plan

    monkeypatch.setattr(setup_screen, "needed", lambda plan: True)
    monkeypatch.setattr(setup_screen, "Setup", Setup)
    gate = start()
    assert gate.setup is None
    type_in(gate.sign_in)
    until(lambda: gate.setup)
    assert gate.setup.isVisible() and not gate.sign_in.isVisible() and gate.window is None and gate.setup.plan == FREE
    gate.setup.done.emit()
    assert gate.window.isVisible() and gate.window.sidebar.account.row.text() == EMAIL


@pytest.mark.parametrize("status, words", [(401, "session has ended"), (403, "has no access")])
def test_an_account_that_is_refused_has_to_sign_in_again(start, fake, until, status, words):
    keep_signed_in()
    fake.answer(account.PACKAGES, status)
    gate = start()
    until(lambda: page(gate.sign_in) == "sign in")
    assert words in gate.sign_in.problem.words.text() and gate.sign_in.email.text == EMAIL
    assert gate.window is None and saved().restore() is None


def test_a_sign_in_that_has_ended_is_not_even_tried(start, fake):
    saved().sign_in(Session(EMAIL, TOKEN, time.time() - 5))
    window = start().sign_in
    assert page(window) == "sign in" and window.problem.words.text() == account.ENDED and window.email.text == EMAIL
    assert fake.requests == []


def test_without_an_answer_there_are_ways_on(start, fake, until, quits, opened):
    keep_signed_in()
    fake.answer(account.PACKAGES, 503)
    gate = start()
    window = gate.sign_in
    until(window.again.isVisible)
    assert "HTTP 503" in window.check_problem.words.text() and not window.bar.isVisible()
    window.check_problem.update_link.findChild(sign_in.Button).click()
    assert opened == [HOMEPAGE]
    window.activateWindow()
    until(window.again.hasFocus)
    fake.hold.clear()
    QTest.keyClick(window.again, Qt.Key.Key_Return)
    assert window.bar.isVisible() and not window.again.isVisible()
    fake.hold.set()
    until(window.again.isVisible)
    assert len(fake.requests) == 2
    window.skip.click()
    assert gate.window.isVisible() and gate.window.sidebar.account.guest.isVisible()
    assert saved().restore()  # the next start tries it again


def test_it_can_be_left_instead(start, fake, until, quits):
    keep_signed_in()
    fake.answer(account.PACKAGES, 503)
    gate = start()
    until(gate.sign_in.again.isVisible)
    gate.sign_in.leave.click()
    until(lambda: quits)
    assert gate.window is None and saved().restore()


def test_closing_the_first_window_ends_the_app(start, fake, until, quits, app):
    gate = start()
    fake.hold.clear()
    type_in(gate.sign_in)
    until(lambda: fake.requests)
    gate.sign_in.close()
    until(lambda: quits)
    fake.hold.set()
    wait_a_moment()
    app.processEvents()
    assert gate.window is None and saved().restore() is None  # the answer came too late


# ----- signing in -----


def test_signing_in(start, fake, until):
    gate = start()
    window = gate.sign_in
    window.email.put(f" {EMAIL} ")
    window.password.put(PASSWORD)
    fake.hold.clear()
    QTest.keyClick(window.password.edit, Qt.Key.Key_Return)
    assert window.enter.text() == "Signing in…" and not window.enter.isEnabled()
    assert not window.without.isEnabled() and not window.tabs.isEnabled() and not window.email.edit.isEnabled()
    fake.hold.set()
    until(lambda: gate.window)
    assert fake.got(account.LOGIN)[0].sent == {"email": EMAIL, "password": PASSWORD}
    assert fake.got(account.PACKAGES)[0].headers["authorization"] == f"Bearer {TOKEN}"
    assert window.password.text == "" and window.enter.text() == SIGN_IN and saved().restore().email == EMAIL


def test_nothing_is_sent_before_both_are_there(start, fake):
    window = start().sign_in
    window.enter.click()
    assert window.email.problem.isVisible() and window.password.problem.isVisible()
    QTest.keyClicks(window.email.edit, "khan")
    window.password.put(PASSWORD)
    window.enter.click()
    assert "name@example.com" in window.email.problem.text() and not window.password.problem.isVisible()
    assert fake.requests == []


def test_a_wrong_password_is_explained(start, fake, until, opened):
    fake.answer(account.LOGIN, 401, {"detail": "Incorrect email or password"})
    window = start().sign_in
    type_in(window)
    until(window.problem.isVisible)
    assert window.problem.words.text() == "Incorrect email or password."
    assert (window.email.text, window.password.text) == (EMAIL, "") and window.enter.isEnabled()
    window.problem.update_link.findChild(sign_in.Button).click()
    assert opened == [HOMEPAGE]
    fake.answer(account.LOGIN, 500)
    type_in(window)
    until(lambda: "HTTP 500" in window.problem.words.text())
    assert window.password.text == PASSWORD  # nothing was wrong with it


def test_the_password_can_be_seen(start):
    field = start().sign_in.password
    hidden = field.edit.echoMode()
    assert hidden == field.edit.EchoMode.Password and field.eye.toolTip() == "Show password"
    field.eye.click()
    assert field.edit.echoMode() == field.edit.EchoMode.Normal and field.eye.toolTip() == "Hide password"
    field.eye.click()
    assert field.edit.echoMode() == hidden


def test_a_sign_in_that_cannot_be_saved_is_good_for_now(start, until):
    paths.account_dir().write_text("in the way")
    gate = start()
    type_in(gate.sign_in)
    until(lambda: gate.window)
    box = gate.window.sidebar.account
    assert box.row.text() == EMAIL and box.news.isVisible() and "at the next start" in box.news.text()


# ----- making an account -----


def test_a_new_account_from_the_form_to_the_app(start, fake, until):
    gate = start()
    window = gate.sign_in
    fill_in(window, email=" Khan@Example.com ")
    window.create.click()
    until(lambda: page(window) == "code")
    assert fake.got(account.REGISTER)[0].sent["email"] == EMAIL and window.sent.text() == REGISTERED
    assert window.new["password"].text == ""
    window.choose(SIGN_IN)
    window.choose(REGISTER)
    assert page(window) == "code"  # it waits there
    window.code.edit.insert("১২৩")
    assert window.code.text == "123"
    window.confirm.click()
    assert window.code.problem.text() == "The code has 6 digits." and not fake.got(account.VERIFY)
    fake.answer(account.VERIFY, 400, {"detail": "Incorrect code. 4 attempt(s) remaining."})
    window.code.put("123456")
    window.confirm.click()
    until(window.code_problem.isVisible)
    assert "4 attempt(s)" in window.code_problem.words.text() and not window.code_problem.update_link.isVisible()
    fake.answer(account.VERIFY, 200)
    window.confirm.click()
    until(lambda: page(window) == "sign in")
    assert fake.got(account.VERIFY)[-1].sent == {"email": EMAIL, "code": "123456"}
    assert window.email.text == EMAIL and "verified" in window.news.words.text() and window.news.isVisible()
    assert not any(field.text for field in window.new.values()) and not window.agreement.box.isChecked()
    window.password.put(PASSWORD)
    window.enter.click()
    until(lambda: gate.window)


def test_what_is_missing_in_the_form_is_said_beside_it(start, fake):
    window = start().sign_in
    window.choose(REGISTER)
    window.create.click()
    wrong = [name for name, field in window.new.items() if field.problem.isVisible()]
    assert wrong == ["full_name", "username", "email", "password"] and window.agreement.problem.isVisible()
    fill_in(window)
    window.agreement.box.setChecked(False)
    window.create.click()
    assert not any(field.problem.isVisible() for field in window.new.values())
    assert window.agreement.problem.isVisible() and fake.requests == []


def test_a_refused_account_keeps_what_was_typed(start, fake, until):
    window = start().sign_in
    window.activateWindow()
    for said, name in (("Email already registered", "email"), ("Username already taken", "username")):
        fake.answer(account.REGISTER, 400, {"detail": said})
        fill_in(window)
        window.create.click()
        until(lambda said=said: window.register_problem.words.text() == f"{said}.")
        until(window.new[name].edit.hasFocus)
        assert page(window) == "register" and window.new["password"].text == PASSWORD
        assert not window.register_problem.update_link.isVisible()
    fake.answer(account.REGISTER, 404, {"detail": "Not Found"})
    window.create.click()
    until(window.register_problem.update_link.isVisible)


def test_another_code_and_another_email(start, fake, until):
    window = start().sign_in
    fill_in(window)
    window.create.click()
    until(lambda: page(window) == "code")
    window.send_again.click()
    until(window.code_news.isVisible)
    assert fake.got(account.NEW_CODE)[0].sent == {"email": EMAIL} and window.send_again.text() == "Send a new one"
    window.start_over()
    assert page(window) == "register" and window.new["email"].text == EMAIL and window.new["username"].text == "khan123"


def test_an_email_is_typed_only_once(start):
    window = start().sign_in
    window.email.put(EMAIL)
    window.choose(REGISTER)
    assert window.new["email"].text == EMAIL
    window.email.put("")
    window.choose(SIGN_IN)
    assert window.email.text == EMAIL


def test_the_agreement_leads_to_what_it_names(start, opened):
    words = start().sign_in.agreement._words
    for place in (account.TERMS, account.PRIVACY, account.REFUNDS):
        assert place in words.text()
        words.linkActivated.emit(place)
    assert opened == [account.TERMS, account.PRIVACY, account.REFUNDS]


def test_nothing_is_cut_off_in_the_smallest_sign_in_window(start, app):
    """With as much said as there can be, each page scrolls, and every label has the height its words need."""
    window = start().sign_in
    window.resize(window.minimumSize())
    long = "The account service has very much to say about this. " * 4
    for field in (window.email, window.password, window.code, *window.new.values()):
        field.say(long)
    notices = window.news, window.problem, window.register_problem, window.code_news, window.code_problem
    for notice in (*notices, window.check_problem):
        notice.say(long)
    window.agreement.problem.show()
    (area,) = window.findChildren(QScrollArea)
    for name, shown in window._pages.items():
        window._show_page(name)
        for _ in range(5):
            app.processEvents()
        assert area.widget().width() <= area.viewport().width(), name
        for words in filter(lambda words: words.isVisible() and words.wordWrap(), shown.findChildren(QLabel)):
            assert words.height() >= words.heightForWidth(words.width()), (name, words.text()[:30])


# ----- without an account -----


def test_going_on_without_an_account(start, fake, until, quits):
    gate = start()
    gate.sign_in.without.click()
    box = gate.window.sidebar.account
    assert (
        gate.window.isVisible() and not gate.sign_in.isVisible() and box.guest.isVisible() and not box.row.isVisible()
    )
    assert fake.requests == [] and [action.text() for action in box.guest.menu.actions()] == [
        "Sign in…", "Create an account…",
    ]  # fmt: skip
    gate.window.close()
    until(lambda: quits)
    again = start()
    assert again.sign_in.isVisible() and again.window is None


def test_signing_in_over_the_main_window(start, until, quits, app):
    gate = start()
    gate.sign_in.without.click()
    window, box = gate.window, gate.window.sidebar.account
    window.clone.text.setPlainText("half a sentence")
    box.guest.menu.actions()[1].trigger()
    assert gate.sign_in.isVisible() and page(gate.sign_in) == "register" and window.isVisible()
    assert gate.sign_in.windowModality() == Qt.WindowModality.ApplicationModal
    gate.sign_in.close()
    app.processEvents()
    assert window.isVisible() and box.guest.isVisible() and not quits
    box.guest.menu.actions()[0].trigger()
    assert page(gate.sign_in) == "sign in"
    type_in(gate.sign_in)
    until(lambda: box.row.isVisible())
    assert gate.window is window and window.clone.text.toPlainText() == "half a sentence"
    assert box.row.text() == EMAIL and not box.guest.isVisible() and not gate.sign_in.isVisible()


def test_what_goes_wrong_over_the_main_window_changes_nothing_there(start, fake, until, quits, app):
    gate = start()
    gate.sign_in.without.click()
    box = gate.window.sidebar.account
    box.guest.menu.actions()[0].trigger()
    fake.answer(account.PACKAGES, 403)
    type_in(gate.sign_in)
    until(gate.sign_in.problem.isVisible)
    assert box.guest.isVisible() and saved().restore() is None
    fake.answer(account.PACKAGES, 503)
    type_in(gate.sign_in)
    until(gate.sign_in.again.isVisible)
    assert gate.sign_in.leave.text() == "Cancel" and not gate.sign_in.skip.isVisible()
    gate.sign_in.leave.click()
    app.processEvents()
    assert gate.window.isVisible() and box.guest.isVisible() and not quits and not box.news.isVisible()
    assert gate.account.session is None


# ----- signing out -----


def test_signing_out_and_in_again(start, until, quits, app):
    keep_signed_in()
    gate = start()
    until(lambda: gate.window)
    window, box = gate.window, gate.window.sidebar.account
    *_, out = box.row.menu.actions()
    out.trigger()
    assert box.ask.isVisible() and not box.row.isVisible()
    QApplication.sendEvent(box.ask, QKeyEvent(QKeyEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier(0)))
    assert box.row.isVisible() and not box.ask.isVisible() and gate.window is window
    out.trigger()
    box.ask.yes.click()
    assert gate.window is None and not window.isVisible() and gate.sign_in.isVisible()
    assert gate.sign_in.news.words.text() == SIGNED_OUT and gate.sign_in.email.text == EMAIL
    assert saved().restore() is None
    wait_a_moment()
    app.processEvents()
    assert not quits
    type_in(gate.sign_in)
    until(lambda: gate.window)
    assert gate.window is not window and gate.window.isVisible()
    gate.window.close()
    until(lambda: quits)


def test_a_sign_out_that_fails_is_said(start, until, monkeypatch):
    keep_signed_in()
    gate = start()
    until(lambda: gate.window)

    def refuse(_):
        raise VaultError("The saved sign-in could not be removed: Permission denied.")

    monkeypatch.setattr(Vault, "delete", refuse)
    box = gate.window.sidebar.account
    box.sign_out.emit()
    assert gate.window.isVisible() and not gate.sign_in.isVisible() and box.row.text() == EMAIL
    assert "Permission denied. You are still signed in." in box.news.text() and box.news.isVisible()


def test_the_question_fits_into_the_smallest_window(start, until, app):
    keep_signed_in()
    gate = start()
    until(lambda: gate.window)
    gate.window.resize(gate.window.minimumSize())
    box = gate.window.sidebar.account
    box._ask_first()
    for _ in range(5):
        app.processEvents()
    words = box.ask._question
    assert words.height() >= words.heightForWidth(words.width())
    assert [name for name, row in gate.window.sidebar.screens.items() if row.height() < row.sizeHint().height()] == []


def test_a_window_opened_again_has_all_of_the_reading_text_in_sight(start, until, app):
    """The second window of a run is the one after signing out."""
    gate = start()
    for _ in range(2):
        gate.sign_in.without.click()
        gate.window.resize(gate.window.minimumSize())
        gate.window.go("new")
        for _ in range(5):
            app.processEvents()
        bar = gate.window.new_voice.script.verticalScrollBar()
        assert bar.maximum() == 0 and not bar.isVisible()
        gate._sign_out()


# ----- Free and Pro -----


def packages(*ids):
    return [{"id": name} for name in ids]


def test_the_packages_of_the_account_make_the_plan(start, fake, until):
    keep_signed_in()
    answers = [(["1"], FREE), *((["1", pro], PRO) for pro in PRO_PACKAGES), ([], FREE)]
    for ids, plan in answers:  # and none is kept for the next start
        fake.answer(account.PACKAGES, 200, packages(*ids))
        gate = start()
        until(lambda gate=gate: gate.window)
        box = gate.window.sidebar.account
        assert gate.window.plan == gate.account.plan == plan and box.row.note == plan.name
        assert [action.text() for action in box.row.menu.actions() if action.isVisible()] == [
            *(["Get Pro…"] if plan == FREE else []), "Check my plan again", "Sign out…",
        ]  # fmt: skip
        gate.window.close()
    kept = b"".join(file.read_bytes() for file in paths.account_dir().iterdir())
    assert not any(pro.encode() in kept for pro in PRO_PACKAGES)


def test_without_an_answer_pro_works_as_free(start, fake, until):
    keep_signed_in()
    fake.answer(account.PACKAGES, 503)
    gate = start()
    until(gate.sign_in.again.isVisible)
    assert gate.sign_in.skip_note.isVisible() and "what Free has" in gate.sign_in.skip_note.text()
    gate.sign_in.skip.click()
    assert gate.window.plan == GUEST


def test_signing_in_opens_what_the_account_has(start, fake, until):
    fake.answer(account.PACKAGES, 200, packages(PRO_PACKAGES[0]))
    gate = start()
    gate.sign_in.without.click()
    window = gate.window
    assert window.plan == GUEST
    window._store.fetch(window._store.all[1])
    window.offer.enter.click()
    assert gate.sign_in.isVisible() and not window.offer.isVisible()
    type_in(gate.sign_in)
    until(lambda: window.plan == PRO)
    assert gate.window is window and window.sidebar.account.row.note == "Pro"


def test_pro_that_was_just_bought(start, fake, until):
    keep_signed_in()
    gate = start()
    until(lambda: gate.window)
    window, box = gate.window, gate.window.sidebar.account
    box.get_pro.emit()
    window.offer.again.click()
    window.offer.again.click()  # one at a time
    assert "Checking" in window.offer.news.text()
    until(lambda: "on Free" in window.offer.news.text())
    assert window.offer.isVisible() and window.plan == FREE and len(fake.got(account.PACKAGES)) == 2
    fake.answer(account.PACKAGES, 500)
    window.offer.again.click()
    until(lambda: "HTTP 500" in window.offer.news.text())
    assert window.plan == FREE and gate.account.session
    fake.answer(account.PACKAGES, 200, packages(PRO_PACKAGES[0]))
    window.offer.again.click()
    until(lambda: window.plan == PRO)
    assert not window.offer.isVisible() and "on Pro" in box.news.text() and box.row.note == "Pro"
    assert gate.window is window
    box._read.timeout.emit()
    assert not box.news.isVisible()  # it does not stay for ever
    fake.answer(account.PACKAGES, 503)
    box.check.emit()
    until(lambda: "HTTP 503" in box.news.text())
    assert window.plan == PRO and not box._read.isActive()  # no answer takes nothing away


def test_an_account_that_is_refused_while_the_app_runs(start, fake, until, quits):
    keep_signed_in()
    gate = start()
    until(lambda: gate.window)
    window = gate.window
    fake.answer(account.PACKAGES, 401)
    window.sidebar.account.check.emit()
    until(lambda: gate.window is None)
    assert not window.isVisible() and gate.sign_in.isVisible() and page(gate.sign_in) == "sign in"
    assert gate.sign_in.problem.words.text() == account.ENDED and saved().restore() is None and not quits


def test_an_answer_that_comes_after_signing_out_changes_nothing(start, fake, until, app):
    keep_signed_in()
    gate = start()
    until(lambda: gate.window)
    fake.hold.clear()
    gate.window.sidebar.account.check.emit()
    until(lambda: len(fake.got(account.PACKAGES)) == 2)
    gate.window.sidebar.account.sign_out.emit()
    fake.answer(account.PACKAGES, 200, packages(PRO_PACKAGES[0]))
    fake.hold.set()
    wait_a_moment()
    app.processEvents()
    assert gate.window is None and gate.account.plan == GUEST and gate.sign_in.isVisible()
