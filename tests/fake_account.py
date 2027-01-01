"""A stand-in for the account service, on this computer only. It answers what the test wants and keeps what it got."""

import json
import ssl
import threading
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import ip_address

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from kontholab import account

EMAIL, PASSWORD, TOKEN = "khan@example.com", "12345678", "header.claims.signature"
REGISTERED = f"Registration successful! A 6-digit code was sent to {EMAIL}."


@dataclass(frozen=True)
class Request:
    method: str
    path: str
    headers: dict[str, str]  # names in small letters
    body: bytes

    @property
    def sent(self):
        return json.loads(self.body)


class FakeAccount:
    def __init__(self, certificate=None):
        """With a `certificate` (the file of one that nobody trusts) it speaks https."""
        self.requests: list[Request] = []
        self.hold = threading.Event()  # no answer before it is set
        self.hold.set()
        self.answers: dict[str, tuple[int, bytes, dict]] = {}
        self.answer(account.LOGIN, 200, {"access_token": TOKEN})
        self.answer(account.PACKAGES, 200, [{"id": "1", "name": "Starter"}])
        self.answer(account.REGISTER, 201, {"message": REGISTERED})
        self.answer(account.VERIFY, 200, {"message": "Email verified successfully! You can now log in."})
        self.answer(account.NEW_CODE, 200, {"message": "If that email is unverified, a new code has been sent."})
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), self._handler())
        if certificate:
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(certificate)
            self._server.socket = context.wrap_socket(self._server.socket, server_side=True)
            self._server.handle_error = lambda *_: None  # the app hangs up, which is the point
        self.url = f"{'https' if certificate else 'http'}://127.0.0.1:{self._server.server_port}"
        threading.Thread(target=self._server.serve_forever, args=(0.02,), daemon=True).start()

    def answer(self, path: str, status: int, body=b"", **headers: str) -> None:
        self.answers[path] = status, body if isinstance(body, bytes) else json.dumps(body).encode(), headers

    def got(self, path: str) -> list[Request]:
        return [request for request in self.requests if request.path == path]

    def close(self) -> None:
        self.hold.set()
        self._server.shutdown()
        self._server.server_close()

    def _handler(self):
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                headers = {name.lower(): value for name, value in self.headers.items()}
                fake.requests.append(Request(self.command, self.path, headers, body))
                fake.hold.wait(20)
                status, answer, more = fake.answers.get(self.path, (404, b'{"detail": "Not Found"}', {}))
                try:
                    self.send_response(status)
                    for name, value in {"Content-Length": str(len(answer)), **more}.items():
                        self.send_header(name, value)
                    self.end_headers()
                    self.wfile.write(answer)
                except OSError:
                    pass  # the app does not wait any more

            do_GET = do_POST

            def log_message(self, *_):
                pass

        return Handler


def untrusted_certificate(folder):
    """Signed by nobody but itself."""
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "127.0.0.1")])
    here = x509.SubjectAlternativeName([x509.IPAddress(ip_address("127.0.0.1"))])
    now, day = datetime.now(UTC), timedelta(days=1)
    made = x509.CertificateBuilder(name, name, key.public_key(), x509.random_serial_number(), now - day, now + day)
    file = folder / "untrusted.pem"
    file.write_bytes(
        made.add_extension(here, critical=False).sign(key, hashes.SHA256()).public_bytes(serialization.Encoding.PEM)
        + key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    )
    return file


def wait_a_moment() -> None:
    """Long enough for an answer to arrive that should be ignored."""
    time.sleep(0.1)
