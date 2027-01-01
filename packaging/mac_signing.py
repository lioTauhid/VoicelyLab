"""The signature of the Mac app: one certificate, the same for every build.

    make signing-key        makes the key, once

macOS keeps the microphone permission with what the signature says the app is. Without a certificate that is this
exact build, so every update would be another app that has to be allowed again. With one, every build that it signed
is the same app.

The certificate is VoicelyLab's own, not one from Apple. It shows only that the builds come from the same hand, and a
downloaded copy still has to be allowed once with Open Anyway. Only an Apple Developer account ends that.

The key is in KEY_FILE, outside the project, or in the variable KEY_VARIABLE where GitHub builds. Whoever has it can
sign an app that macOS takes for VoicelyLab, so never commit it or hand it out. Which certificate belongs to it is in
CERTIFICATE_FILE. That is no secret, and is committed: with any other key the build stops.

To sign, the key goes into a keychain that is made for this build and deleted after it. So nothing asks for a
password, and the user's own keychains stay as they are.
"""

import base64
import contextlib
import hashlib
import os
import re
import secrets
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from pathlib import Path

KEY_FILE = Path.home() / ".voicelylab-signing" / "VoicelyLab-macOS.pem"
KEY_VARIABLE = "VOICELYLAB_SIGNING_KEY"  # the text of KEY_FILE
CERTIFICATE_FILE = Path(__file__).resolve().with_name("mac_certificate.txt")  # its SHA-1, as codesign names one
OPENSSL = "/usr/bin/openssl"  # macOS's own: security cannot read the .p12 of other versions
CONFIG = """\
[req]
prompt = no
distinguished_name = name
x509_extensions = use
[name]
CN = VoicelyLab
O = Md Tauhid
[use]
basicConstraints = critical,CA:FALSE
keyUsage = critical,digitalSignature
extendedKeyUsage = critical,codeSigning
"""


def fingerprint(key: str) -> str:
    """The SHA-1 of the certificate in a key's text, or "" when there is none."""
    found = re.search("-----BEGIN CERTIFICATE-----(.+?)-----END CERTIFICATE-----", key, re.S)
    try:
        return hashlib.sha1(base64.b64decode(found[1])).hexdigest() if found else ""
    except ValueError:
        return ""


def certificate() -> str:
    return CERTIFICATE_FILE.read_text(encoding="ascii").strip() if CERTIFICATE_FILE.exists() else ""


def signing_key() -> str | None:
    """The key with its certificate, or None when it is not on this computer."""
    key, place = os.environ.get(KEY_VARIABLE, "").strip(), KEY_VARIABLE
    if not key:
        if not KEY_FILE.is_file():
            return None
        key, place = KEY_FILE.read_text(encoding="ascii").strip(), str(KEY_FILE)
    if "PRIVATE KEY-----" not in key or not certificate() or fingerprint(key) != certificate():
        sys.exit(
            f"{place} is not the key that VoicelyLab is signed with: its certificate is {fingerprint(key) or 'missing'}, "
            f"but {CERTIFICATE_FILE.name} says {certificate() or 'nothing'}. Every user would have to allow the "
            "microphone again. Copy the right key from its backup."
        )
    return key + "\n"


def requirement(bundle_id: str) -> str:
    """What makes an app VoicelyLab to macOS. It has to stay the same in every build."""
    return f'identifier "{bundle_id}" and certificate leaf = H"{certificate()}"'


def _run(*command: str) -> None:
    done = subprocess.run(command, capture_output=True, text=True)
    if done.returncode:
        sys.exit(f"Signing failed at {' '.join(command[:2])}: {(done.stderr or done.stdout).strip()[-600:]}")


@contextlib.contextmanager
def identity(key: str | None) -> Iterator[list[str]]:
    """What codesign needs to sign with this key. Without one, it signs for this computer only."""
    if key is None:
        yield ["--sign", "-"]
        return
    password = secrets.token_urlsafe(24)
    with tempfile.TemporaryDirectory(prefix="voicelylab-signing-") as folder:  # only this user can read it
        pem, p12, keychain = (str(Path(folder, name)) for name in ("key.pem", "key.p12", "signing.keychain-db"))
        Path(pem).write_text(key, encoding="ascii")
        _run(
            OPENSSL, "pkcs12", "-export", "-in", pem, "-out", p12, "-name", "VoicelyLab", "-passout", f"pass:{password}"
        )
        _run("security", "create-keychain", "-p", password, keychain)
        try:
            _run("security", "set-keychain-settings", keychain)  # it does not lock itself after a while
            _run("security", "import", p12, "-k", keychain, "-P", password, "-T", "/usr/bin/codesign")
            # Now codesign may use the key without macOS asking the user.
            allowed = ("-S", "apple-tool:,apple:", "-s", "-k", password)
            _run("security", "set-key-partition-list", *allowed, keychain)
            yield ["--sign", fingerprint(key), "--keychain", keychain, "--timestamp=none"]
        finally:
            subprocess.run(["security", "delete-keychain", keychain], capture_output=True)


def new_key() -> str:
    """Make a key and its certificate for 30 years. Never replaces one."""
    if KEY_FILE.exists() or certificate():
        sys.exit(
            f"There is a key already: {KEY_FILE}, with its certificate in {CERTIFICATE_FILE.name}. Every build is "
            "signed with it, so it is not replaced. On another computer, copy the key there from its backup."
        )
    with tempfile.TemporaryDirectory(prefix="voicelylab-signing-") as folder:
        config, key, crt = (Path(folder, name) for name in ("config", "key", "crt"))
        config.write_text(CONFIG, encoding="ascii")
        made = ("req", "-x509", "-newkey", "rsa:3072", "-sha256", "-nodes", "-days", str(30 * 365))
        _run(OPENSSL, *made, "-config", str(config), "-keyout", str(key), "-out", str(crt))
        text = key.read_text(encoding="ascii") + crt.read_text(encoding="ascii")
    KEY_FILE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(os.open(KEY_FILE, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w", encoding="ascii") as file:
        file.write(text)
    CERTIFICATE_FILE.write_text(fingerprint(text) + "\n", encoding="ascii")
    return fingerprint(text)


if __name__ == "__main__":
    new_key()
    print(f"Made {KEY_FILE}. Keep a copy of it somewhere safe, and never commit or share it.")
    print(f"Commit {CERTIFICATE_FILE.name}: it says which key belongs to VoicelyLab.")
