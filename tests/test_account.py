"""The account without a window: what is sent, what the answers mean, and where the sign-in is kept."""

import base64
import json
import stat
import sys
import time

import pytest

from kontholab import account, paths
from kontholab.account import Account, Registration, Session
from kontholab.plan import FREE, GUEST, PRO
from kontholab.ui import service as web
from kontholab.ui.service import Service
from kontholab.vault import Vault, VaultError
from tests.fake_account import EMAIL, PASSWORD, TOKEN, FakeAccount, untrusted_certificate, wait_a_moment

SEALED = "6465666768696a6b6c6d6e6f1271eec8236793dbd8cfe8a7f4d61e5c8dc2fae2f8f673df00"


def jwt(**claims):
    middle = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    return f"header.{middle}.signature"


def login(status, body):
    return account.read_login(status, body if isinstance(body, bytes) else json.dumps(body).encode(), EMAIL)


# ----- signing in -----


def test_the_token_is_found_at_the_top_or_in_data():
    for body in ({"access_token": TOKEN}, {"data": {"access_token": TOKEN}}):
        answer = login(200, body)
        assert answer.ok and answer.session == Session(EMAIL, TOKEN)


def test_when_a_token_ends():
    at = time.time() + 5000
    assert login(200, {"access_token": jwt(exp=at)}).session.ends == at
    lasts = login(200, {"access_token": jwt(exp=at), "expires_in": 60_000}).session.ends
    assert lasts == pytest.approx(time.time() + 60_000, abs=5)
    for nonsense in (True, "soon", -5, 10**400, None):
        assert login(200, {"access_token": TOKEN, "expires_in": nonsense}).session.ends is None
    for token in ("no-jwt", "a.b.c", "a.bnVsbA.c", jwt(), jwt(exp="x"), jwt(exp=10**400)):
        assert login(200, {"access_token": token}).session.ends is None, token
    assert Session(EMAIL, TOKEN, time.time() + 30).ended  # as good as over
    assert not Session(EMAIL, TOKEN, time.time() + 90).ended and not Session(EMAIL, TOKEN).ended


@pytest.mark.parametrize("token", ["", None, 5, "a b", "a\r\nX-Other: 1", "টোকেন", "x" * 8193])
def test_a_token_that_does_not_fit_into_a_header_is_not_taken(token):
    answer = login(200, {"access_token": token})
    assert not answer.ok and answer.session is None and "may need an update" in answer.message


@pytest.mark.parametrize("body", [b"", b"<html>", b"[]", b"null", b'{"data": 5}', b"\xff\xfe"])
def test_an_answer_without_a_token_is_no_sign_in(body):
    assert not login(200, body).ok


def test_a_refusal_is_said_in_the_words_of_the_service():
    for status in (400, 401, 403):
        answer = login(status, {"detail": "Incorrect email or password"})
        assert answer.refused and answer.message == "Incorrect email or password."
    assert login(401, b"").refused and "do not belong to an account" in login(401, b"").message


def test_the_password_is_never_shown():
    """The service repeats what was sent to it beside what was wrong with it."""
    item = {"loc": ["body", "email"], "msg": "Value error, not an email", "input": {"password": PASSWORD}}
    answers = (
        login(422, {"detail": [item, item, {"input": PASSWORD}, PASSWORD]}),
        account.read_form(422, json.dumps({"detail": [item]}).encode(), ""),
    )
    assert [answer.message for answer in answers] == ["Email: not an email."] * 2
    registration = Registration.typed("Khan", "khan", EMAIL, "", PASSWORD)
    assert PASSWORD not in repr(registration) and TOKEN not in repr(Session(EMAIL, TOKEN))


def test_the_words_of_the_service_are_one_short_line():
    assert login(401, {"detail": " Try\x00 again\n\nlater "}).message == "Try again later."
    long = login(401, {"detail": "word " * 200}).message
    assert len(long) <= account.MOST_WORDS and long.endswith("…")


@pytest.mark.parametrize(
    "status, words, outdated",
    [(429, "Wait a minute", False), (503, "HTTP 503", False), (404, "may need an update", True), (302, "302", True)],
)
def test_every_other_answer_says_what_to_do(status, words, outdated):
    for answer in (login(status, b""), account.read_access(status, b""), account.read_form(status, b"", "")):
        assert not answer.ok and not answer.refused and words in answer.message and answer.outdated == outdated


def test_who_may_use_the_app():
    for body in (b"[]", b"", b'[{"id": "1"}]'):
        assert account.read_access(200, body).ok and account.read_access(200, body).plan == FREE
    assert account.read_access(401, b"").refused and account.read_access(401, b"").message == account.ENDED
    blocked = account.read_access(403, b'{"detail": "Account suspended"}')
    assert blocked.refused and blocked.message.startswith("Account suspended. Sign in with")


# ----- making an account -----


def test_a_new_account_is_checked_before_it_is_sent():
    def problems(**other):
        good = {"full_name": "Khan", "username": "khan", "email": EMAIL, "phone_number": "", "password": PASSWORD}
        return Registration.typed(**(good | other)).problems()

    assert problems() == {}
    assert set(problems(full_name=" ", username="", email="", password="")) == {
        "full_name", "username", "email", "password",
    }  # fmt: skip
    for wrong in ({"full_name": "x" * 51}, {"username": "ab"}, {"username": "x" * 51}, {"password": "1234567"}):
        assert list(problems(**wrong)) == list(wrong)
    for email in ("khan", "khan@", "@example.com", "khan@example", "a b@example.com", "khan@example."):
        assert "email" in problems(email=email), email
    assert Registration.typed(" Khan ", " khan ", " Khan@Example.com ", " 017 ", " secret ") == Registration(
        "Khan", "khan", "khan@example.com", "017", " secret "
    )


@pytest.mark.parametrize(
    "typed, code", [("123456", "123456"), ("Your code: ১২৩ 456.", "123456"), ("12-34", "1234"), ("1234567", "123456")]
)
def test_the_code_is_found_in_what_was_pasted(typed, code):
    assert account.code_digits(typed) == code


def test_what_the_service_says_about_a_form():
    def read(status, **body):
        return account.read_form(status, json.dumps(body).encode(), "Done.")

    assert (read(201, message="Welcome").message, read(200).message) == ("Welcome.", "Done.")
    taken, unknown = read(400, detail="Email already registered"), read(404, detail="No such account")
    assert not taken.ok and taken.message == "Email already registered." and not taken.outdated
    assert not unknown.outdated and read(404, detail="Not Found").outdated
    assert "Check what you typed" in read(422).message


# ----- where the sign-in is kept -----


@pytest.fixture
def vault():
    return Vault(paths.account_dir())


def test_the_next_start_finds_the_sign_in(vault):
    session = Session(EMAIL, TOKEN, time.time() + 5000)
    Account(vault).sign_in(session)
    later = Account(Vault(paths.account_dir()))
    assert later.restore() == session == later.session and later.last_email == EMAIL and not later.problem
    later.sign_out()
    assert later.session is None and later.last_email == EMAIL and not list(paths.account_dir().iterdir())
    assert Account(vault).restore() is None


def test_it_is_sealed_and_only_for_this_user(vault):
    Account(vault).sign_in(Session(EMAIL, TOKEN))
    files = list(paths.account_dir().iterdir())
    assert set(files) == {vault.file, vault.key_file}
    for file in files:
        assert TOKEN.encode() not in file.read_bytes() and EMAIL.encode() not in file.read_bytes()
        assert sys.platform == "win32" or stat.S_IMODE(file.stat().st_mode) == 0o600


def test_an_update_can_still_open_it(tmp_path):
    """This was sealed when it was first made. Whoever changes the key signs everyone out."""
    (tmp_path / "session.key").write_bytes(bytes(range(32)))
    (tmp_path / "session").write_bytes(bytes.fromhex(SEALED))
    assert Vault(tmp_path).read() == "a sign-in"


def test_a_sign_in_that_cannot_be_opened_is_asked_for_again(vault):
    def spoil_file():
        vault.file.write_bytes(vault.file.read_bytes()[:-1] + b"x")

    def spoil_everything():
        vault.file.write_bytes(b"")

    def other_key():
        vault.key_file.write_bytes(b"x" * 32)

    for spoil in (spoil_file, spoil_everything, other_key, vault.key_file.unlink, lambda: vault.write("[1]")):
        Account(vault).sign_in(Session(EMAIL, TOKEN))
        spoil()
        user = Account(vault)
        assert user.restore() is None and user.problem.endswith("Sign in again."), spoil
    user.sign_in(Session(EMAIL, TOKEN))
    assert Account(vault).restore()


def test_a_sign_in_that_has_ended_is_removed(vault):
    Account(vault).sign_in(Session(EMAIL, TOKEN, time.time() - 1))
    user = Account(vault)
    assert user.restore() is None and (user.last_email, user.problem) == (EMAIL, account.ENDED)
    assert vault.read() is None


def test_going_on_without_keeps_the_saved_sign_in(vault):
    user = Account(vault)
    user.sign_in(Session(EMAIL, TOKEN))
    user.go_on_without()
    assert user.session is None and Account(vault).restore()
    user.refuse("No.")
    assert user.problem == "No." and Account(vault).restore() is None


def test_a_plan_belongs_to_who_is_signed_in(vault):
    """Whoever comes next starts without one, until the service has answered for them."""
    user = Account(vault)
    ways = (
        user.go_on_without,
        user.sign_out,
        lambda: user.refuse("No."),
        lambda: user.sign_in(Session("b@c.de", TOKEN)),
    )
    for leave in ways:
        user.sign_in(Session(EMAIL, TOKEN))
        assert user.plan == GUEST
        user.grant(PRO)
        leave()
        assert user.plan == GUEST


def test_a_full_disk_is_explained(vault, monkeypatch):
    user = Account(vault)
    paths.data_dir().joinpath("account").write_text("in the way")
    user.sign_in(Session(EMAIL, TOKEN))
    assert user.session and "could not be saved" in user.problem and "again at the next start" in user.problem
    paths.data_dir().joinpath("account").unlink()
    user.sign_in(Session(EMAIL, TOKEN))

    def refuse(*_, **__):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(type(vault.file), "unlink", refuse)
    with pytest.raises(VaultError, match="could not be removed: Permission denied"):
        user.sign_out()
    assert user.session  # or the next start would sign in again by itself


# ----- over the web -----


@pytest.fixture
def fake():
    server = FakeAccount()
    yield server
    server.close()


@pytest.fixture
def ask(app, until):
    """Ask a service for one thing and wait for the answer."""

    def ask(service, what, *about):
        answers = []
        getattr(service, what)(*about, answers.append)
        until(lambda: answers)
        assert not service.busy
        return answers[0]

    return ask


NEW = Registration.typed("Khan", "khan123", EMAIL, "", PASSWORD)
EVERYTHING = (
    ("sign_in", (EMAIL, PASSWORD), account.LOGIN, {"email": EMAIL, "password": PASSWORD}),
    ("register", (NEW,), account.REGISTER, {
        "full_name": "Khan", "username": "khan123", "email": EMAIL, "phone_number": "", "password": PASSWORD,
    }),
    ("verify", (EMAIL, "123456"), account.VERIFY, {"email": EMAIL, "code": "123456"}),
    ("new_code", (EMAIL,), account.NEW_CODE, {"email": EMAIL}),
)  # fmt: skip


def test_what_goes_over_the_wire(fake, ask):
    service = Service(fake.url)
    for what, about, path, body in EVERYTHING:
        assert ask(service, what, *about).ok
        (request,) = fake.got(path)
        assert request.method == "POST" and request.sent == body and "authorization" not in request.headers
        assert request.headers["content-type"] == "application/json"
        assert request.headers["user-agent"].startswith("VoicelyLab/")
    assert ask(service, "check", Session(EMAIL, TOKEN)).ok
    (request,) = fake.got(account.PACKAGES)
    assert (request.method, request.body) == ("GET", b"")
    assert request.headers["authorization"] == f"Bearer {TOKEN}"


def test_a_password_in_netrc_does_not_replace_the_token(fake, ask, tmp_path, monkeypatch):
    netrc = tmp_path / "netrc"
    netrc.write_text("machine 127.0.0.1 login someone password else\n")
    netrc.chmod(0o600)
    monkeypatch.setenv("NETRC", str(netrc))
    ask(Service(fake.url), "check", Session(EMAIL, TOKEN))
    ask(Service(fake.url), "sign_in", EMAIL, PASSWORD)
    assert fake.got(account.PACKAGES)[0].headers["authorization"] == f"Bearer {TOKEN}"
    assert "authorization" not in fake.got(account.LOGIN)[0].headers


def test_nothing_is_sent_to_a_server_that_nobody_trusts(ask, tmp_path):
    server = FakeAccount(untrusted_certificate(tmp_path))
    try:
        for what, about, *_ in (*EVERYTHING, ("check", (Session(EMAIL, TOKEN),))):
            answer = ask(Service(server.url), what, *about)
            assert not answer.ok and not answer.refused and "is not safe, so nothing was sent" in answer.message
        assert server.requests == []
    finally:
        server.close()


def test_no_answer_sends_the_password_on_to_another_place(fake, ask):
    other = FakeAccount()
    try:
        for status in (302, 307, 308):
            fake.answer(account.LOGIN, status, Location=other.url + account.LOGIN)
            assert not ask(Service(fake.url), "sign_in", EMAIL, PASSWORD).ok
        assert other.requests == []
    finally:
        other.close()


def test_only_a_safe_address_is_taken():
    for server in ("http://api.toolxbd.com", "http://127.0.0.1.example.com", "api.toolxbd.com", ""):
        with pytest.raises(ValueError, match="not https"):
            Service(server)
    assert account.SERVER == "https://api.toolxbd.com" and Service(account.SERVER)


def test_a_service_that_is_silent_or_gone_is_explained(fake, ask, monkeypatch):
    monkeypatch.setattr(web, "PATIENCE", 0.1)
    fake.hold.clear()
    assert "did not answer in time" in ask(Service(fake.url), "check", Session(EMAIL, TOKEN)).message
    fake.close()
    gone = ask(Service(fake.url), "sign_in", EMAIL, PASSWORD)
    assert "could not be reached" in gone.message and not gone.refused


def test_an_answer_nobody_waits_for_is_dropped(fake, app, until):
    service, answers = Service(fake.url), []
    fake.hold.clear()
    service.sign_in(EMAIL, PASSWORD, answers.append)
    service.sign_in(EMAIL, PASSWORD, answers.append)  # one at a time
    until(lambda: fake.requests)
    service.cancel()
    assert not service.busy
    fake.hold.set()
    wait_a_moment()
    app.processEvents()
    assert answers == [] and len(fake.requests) == 1
