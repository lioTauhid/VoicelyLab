"""The user's toolxbd.com account: making one, signing in, and staying signed in.

The password goes to the account service once and is kept nowhere. What is kept is the token that comes back for it,
see vault.py. Nothing here opens a window or a connection: ui/service.py sends the requests, and this file knows what
goes into them and what the answers mean.

An answer is read as if a stranger had written it. A token is only taken if it fits into a header as it is, and of an
error only the sentences made for people are shown: the service repeats what was sent to it, the password too.
"""

import base64
import json
import re
import time
import unicodedata
from dataclasses import asdict, dataclass, field

from . import APP_NAME
from .plan import GUEST, Plan, plan_of
from .vault import Vault, VaultError

SERVER = "https://api.toolxbd.com"
LOGIN = "/auth/login/desk"  # the one for desktop apps: the website's wants a captcha
REGISTER = "/auth/register/desk"
VERIFY = "/auth/verify-email"
NEW_CODE = "/auth/resend-verification"
PACKAGES = "/users/packages"
TERMS = "https://www.toolxbd.com/terms-and-conditions"
PRIVACY = "https://www.toolxbd.com/privacy-policy"
REFUNDS = "https://www.toolxbd.com/refund-policy"

CODE_LENGTH = 6
# What the service takes. It checks that itself; here it is only said sooner, and beside the right field.
NAME_MOST, USERNAME, PASSWORD_LEAST = 50, range(3, 51), 8
MARGIN = 60  # seconds; a token that is about to end counts as ended
MOST_WORDS = 240  # characters of the service's own words

MAY_NEED_UPDATE = f"{APP_NAME} may need an update."
ENDED = "Your session has ended. Sign in again."
_TOKEN = re.compile(r"[\x21-\x7e]{1,8192}")
_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s.]+")


@dataclass(frozen=True)
class Session:
    """Who is signed in, and the token that proves it."""

    email: str
    token: str = field(repr=False)  # so that it never gets into a log
    ends: float | None = None  # in seconds since 1970, if anyone has said so

    @property
    def ended(self) -> bool:
        return self.ends is not None and time.time() > self.ends - MARGIN


@dataclass(frozen=True)
class Answer:
    """What came of a request."""

    ok: bool
    message: str = ""  # for the user
    session: Session | None = None  # after signing in
    plan: Plan | None = None  # after asking for the packages
    refused: bool = False  # it said no to this password or this account, so the same again would not help
    outdated: bool = False  # the service does not know what this version of the app asks for


# ----- what the user types -----


def email_problem(email: str) -> str:
    if not email:
        return "Enter your email address."
    return "" if _EMAIL.fullmatch(email) else "An email address looks like name@example.com."


@dataclass(frozen=True)
class Registration:
    """A new account, with the names that the service has for these."""

    full_name: str
    username: str
    email: str
    phone_number: str  # may be empty
    password: str = field(repr=False)

    @classmethod
    def typed(cls, full_name: str, username: str, email: str, phone_number: str, password: str) -> "Registration":
        """Without the spaces around. The service keeps an email in small letters, but then looks for the one it is
        sent: with a capital in it, the code would never be right."""
        return cls(full_name.strip(), username.strip(), email.strip().lower(), phone_number.strip(), password)

    def problems(self) -> dict[str, str]:
        """By the name of the field; empty when it can be sent."""
        found = {"email": email_problem(self.email)}
        if not self.full_name:
            found["full_name"] = "Enter your name."
        elif len(self.full_name) > NAME_MOST:
            found["full_name"] = f"Use at most {NAME_MOST} characters."
        if not self.username:
            found["username"] = "Choose a user name."
        elif len(self.username) not in USERNAME:
            found["username"] = f"Use {USERNAME[0]} to {USERNAME[-1]} characters."
        if not self.password:
            found["password"] = "Choose a password."
        elif len(self.password) < PASSWORD_LEAST:
            found["password"] = f"Use at least {PASSWORD_LEAST} characters."
        return {name: problem for name, problem in found.items() if problem}


def code_digits(typed: str) -> str:
    """The code in whatever was pasted: "Your code: ১২৩ 456" has 123456 in it."""
    return "".join(str(unicodedata.decimal(sign)) for sign in typed if sign.isdecimal())[:CODE_LENGTH]


# ----- what the service answers -----


def read_login(status: int, body: bytes, email: str) -> Answer:
    answer = _json(body)
    if 200 <= status < 300:
        return _signed_in(answer, email)
    words = _words(answer)
    if status in (400, 401, 403):
        return Answer(False, words or "This email and password do not belong to an account.", refused=True)
    if status == 422:
        return Answer(False, words or "The account service did not accept this email or password.")
    return _trouble(status, "Too many attempts to sign in. Wait a minute, then try again.")


def read_access(status: int, body: bytes) -> Answer:
    """The service was asked for the packages of the account, and those make its plan."""
    if 200 <= status < 300:
        return Answer(True, plan=plan_of(_json(body)))
    if status == 401:
        return Answer(False, ENDED, refused=True)
    if status == 403:
        words = _words(_json(body)) or f"This account has no access to {APP_NAME}."
        return Answer(False, f"{words} Sign in with an account that has access.", refused=True)
    return _trouble(status)


def read_form(status: int, body: bytes, done: str) -> Answer:
    """A new account, its code, or the wish for another code. `done` is what to say when the service says nothing."""
    words = _words(_json(body))
    if 200 <= status < 300:
        return Answer(True, words or done)
    if 400 <= status < 500 and words and not (status == 404 and words == "Not Found."):
        return Answer(False, words)  # such as "Email already registered."
    if status in (400, 409, 422):
        return Answer(False, "The account service did not accept this. Check what you typed and try again.")
    return _trouble(status)


def no_answer(late: bool = False) -> Answer:
    what = "The account service did not answer in time." if late else "The account service could not be reached."
    return Answer(False, f"{what} Check your internet connection and try again.")


def not_safe() -> Answer:
    """Nothing was sent: the connection ends before that."""
    return Answer(
        False,
        "The connection to the account service is not safe, so nothing was sent. Some hotel and office networks "
        "look into safe connections; if this is one of them, use another.",
    )


def _trouble(status: int, too_many: str = "Too many attempts. Wait a minute, then try again.") -> Answer:
    if status == 429:
        return Answer(False, too_many)
    if status >= 500:
        return Answer(False, f"The account service has a problem (HTTP {status}). Try again in a few minutes.")
    return Answer(
        False, f"The account service gave an unknown answer (HTTP {status}). {MAY_NEED_UPDATE}", outdated=True
    )


def _signed_in(answer: object, email: str) -> Answer:
    found = answer if isinstance(answer, dict) else {}
    if "access_token" not in found and isinstance(found.get("data"), dict):
        found = found["data"]
    token = found.get("access_token")
    if not isinstance(token, str) or not _TOKEN.fullmatch(token):
        return Answer(False, f"The account service answered without a usable sign-in. {MAY_NEED_UPDATE}", outdated=True)
    lasts = _seconds(found.get("expires_in"))
    return Answer(True, session=Session(email, token, time.time() + lasts if lasts else _end_of(token)))


def _end_of(token: str) -> float | None:
    """What the token says about itself, if it is a JWT. Nobody has to believe it: the service has the last word."""
    try:
        return _seconds(json.loads(base64.urlsafe_b64decode(token.split(".")[1] + "=="))["exp"])
    except (ValueError, LookupError, TypeError):
        return None


def _seconds(value: object) -> float | None:
    """None for what is not a length of time, or not a time anyone will see."""
    fits = isinstance(value, int | float) and not isinstance(value, bool) and 0 < value < 1e12
    return float(value) if fits else None


def _json(body: bytes) -> object:
    try:
        return json.loads(body)
    except ValueError:
        return None


def _words(answer: object) -> str:
    """What the service says to people: its "message", or its "detail", which is a list when fields are wrong."""
    if not isinstance(answer, dict):
        return ""
    said = answer.get("message") or answer.get("detail")
    if isinstance(said, str):
        return _sentence(said)
    sentences = []
    for item in said if isinstance(said, list) else []:
        if isinstance(item, dict) and isinstance(item.get("msg"), str):  # its "input" is what was typed
            place = item.get("loc")
            name = str(place[-1]).replace("_", " ").capitalize() if isinstance(place, list) and place else ""
            words = _sentence(item["msg"].removeprefix("Value error, "))
            sentences.append(f"{name}: {words}" if name else words)
    return _short(" ".join(dict.fromkeys(sentences)))


def _sentence(text: str) -> str:
    line = " ".join("".join(sign if sign.isprintable() else " " for sign in text).split())
    return _short(line if not line or line[-1] in ".!?" else f"{line}.")


def _short(text: str) -> str:
    return text if len(text) <= MOST_WORDS else f"{text[: MOST_WORDS - 1].rstrip()}…"


# ----- from one start to the next -----


class Account:
    """Who uses the app: someone who is signed in, or anyone (`session` is None)."""

    def __init__(self, vault: Vault):
        self._vault = vault
        self.session: Session | None = None
        self.plan = GUEST  # what the service said last; nothing until it has
        self.last_email = ""  # fills in the form when signing in again
        self.problem = ""  # why the saved sign-in is of no use, or could not be saved

    def restore(self) -> Session | None:
        """Take up the sign-in of an earlier start, if there is one and it has not ended."""
        self.problem = ""
        try:
            kept = self._vault.read()
        except VaultError as error:
            self.problem = str(error)
            return None
        if kept is None:
            return None
        try:
            session = Session(**json.loads(kept))
        except (ValueError, TypeError):
            self._forget("Your saved sign-in could not be read. Sign in again.")
            return None
        self.session, self.last_email = session, session.email
        if session.ended:
            self._forget(ENDED)
        return self.session

    def sign_in(self, session: Session) -> None:
        """If it cannot be saved, it is good until the app is closed."""
        self.session, self.last_email, self.problem = session, session.email, ""
        self.plan = GUEST
        try:
            self._vault.write(json.dumps(asdict(session)))
        except VaultError as error:
            self.problem = f"{error} You will have to sign in again at the next start."

    def grant(self, plan: Plan) -> None:
        """The service has answered for the one who is signed in."""
        self.plan = plan

    def refuse(self, problem: str) -> None:
        """The service does not take this sign-in any more."""
        self._forget(problem)

    def go_on_without(self) -> None:
        """Until the app is closed. A sign-in that is saved stays so, and the next start takes it up."""
        self.session, self.plan, self.problem = None, GUEST, ""

    def sign_out(self) -> None:
        """Raises VaultError, and the user stays signed in: the next start would sign in again by itself."""
        self._vault.delete()
        self.session, self.plan, self.problem = None, GUEST, ""

    def _forget(self, problem: str) -> None:
        self.session, self.plan, self.problem = None, GUEST, problem
        try:
            self._vault.delete()
        except VaultError:
            pass  # the next start finds it again, and it is refused again
