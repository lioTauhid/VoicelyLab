"""Asking the account service, one thing at a time, in a thread of its own so that the window stays awake.

The password goes into the body of a request and the token into its header, never into an address. Nothing is sent
over a connection that is not safe, and no answer can send a request on to another place.
"""

import json
import threading
from collections.abc import Callable
from dataclasses import asdict
from urllib.parse import urlsplit

import requests
from PySide6.QtCore import QObject, Signal

from .. import APP_NAME, __version__, account
from ..account import Answer

PATIENCE = 15  # seconds
THIS_COMPUTER = ("localhost", "127.0.0.1", "::1")

Read = Callable[[int, bytes], Answer]  # what the status and the body of an answer mean
Then = Callable[[Answer], None]


class Service(QObject):
    _arrived = Signal(int, object)  # the number of the request, its Answer

    def __init__(self, server: str, parent: QObject | None = None):
        super().__init__(parent)
        place = urlsplit(server)
        if place.scheme != "https" and place.hostname not in THIS_COMPUTER:
            raise ValueError(f"A password must not be sent to {server}: it is not https.")
        self._server = server
        self._number = 0
        self._then: Then | None = None
        self._arrived.connect(self._answer)

    @property
    def busy(self) -> bool:
        return self._then is not None

    def sign_in(self, email: str, password: str, then: Then) -> None:
        about = {"email": email, "password": password}
        self._ask(account.LOGIN, lambda status, body: account.read_login(status, body, email), then, about)

    def check(self, session: account.Session, then: Then) -> None:
        """Whether this account may use the app."""
        self._ask(account.PACKAGES, account.read_access, then, token=session.token)

    def register(self, registration: account.Registration, then: Then) -> None:
        said = f"A {account.CODE_LENGTH}-digit code was sent to {registration.email}."
        self._ask(account.REGISTER, _form(said), then, asdict(registration))

    def verify(self, email: str, code: str, then: Then) -> None:
        self._ask(account.VERIFY, _form("Your email is verified."), then, {"email": email, "code": code})

    def new_code(self, email: str, then: Then) -> None:
        self._ask(account.NEW_CODE, _form(f"A new code was sent to {email}."), then, {"email": email})

    def cancel(self) -> None:
        """Nobody waits for the answer any more."""
        self._number += 1
        self._then = None

    def _ask(self, path: str, read: Read, then: Then, about: dict | None = None, token: str = "") -> None:
        if self.busy:
            return
        self._number += 1
        self._then = then
        threading.Thread(target=self._work, args=(self._number, path, read, about, token), daemon=True).start()

    def _work(self, number: int, path: str, read: Read, about: dict | None, token: str) -> None:
        headers = {"Accept": "application/json", "User-Agent": f"{APP_NAME}/{__version__}"}
        if about is not None:
            headers["Content-Type"] = "application/json"
        if token:
            headers["Authorization"] = f"Bearer {token}"
        try:
            reply = requests.request(
                "GET" if about is None else "POST",
                self._server + path,
                data=None if about is None else json.dumps(about).encode(),
                headers=headers,
                auth=lambda request: request,  # or the user's .netrc would put another password in
                timeout=PATIENCE,
                allow_redirects=False,
            )
            answer = read(reply.status_code, reply.content)
        except requests.exceptions.SSLError:
            answer = account.not_safe()
        except requests.Timeout:
            answer = account.no_answer(late=True)
        except OSError:  # all other troubles of requests are of this kind too
            answer = account.no_answer()
        self._arrived.emit(number, answer)

    def _answer(self, number: int, answer: Answer) -> None:
        if number == self._number and self._then is not None:
            then, self._then = self._then, None
            then(answer)


def _form(done: str) -> Read:
    return lambda status, body: account.read_form(status, body, done)
