"""Where the sign-in is kept between two starts: sealed in a file that only this user can read.

Whoever has the token of an account is signed in to it, so it is encrypted (AES-256-GCM). The key has two halves, and
neither opens anything alone: one is in this file, the other is made on this computer and lies beside the sealed file.
So a copy of that file is of no use to anyone. A program that can read all the files of this user can still open it;
only a password at every start, or the system's own keychain with its questions, could prevent that.
"""

import os
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

# Never change these two: an update that made another key would sign everyone out.
APP_HALF = bytes.fromhex("78cddd16b5c2a5202c4ad74c6442bd985cf0e581d64cfdcfe7dbf0321941fa78")
PURPOSE = b"voicelylab sign-in v1"
NONCE = 12  # bytes


class VaultError(Exception):
    """Carries a message that can be shown to the user as it is."""


class Vault:
    """Keeps one text."""

    def __init__(self, folder: Path):
        self.file, self.key_file = folder / "session", folder / "session.key"

    def read(self) -> str | None:
        """None when nothing is kept."""
        if not self.file.exists():
            return None
        try:
            kept = self.file.read_bytes()
            key = _join(self.key_file.read_bytes())
            return AESGCM(key).decrypt(kept[:NONCE], kept[NONCE:], PURPOSE).decode()
        except (InvalidTag, ValueError):
            raise VaultError("Your saved sign-in could not be read. Sign in again.") from None
        except OSError as error:
            raise VaultError(f"Your saved sign-in could not be read: {error.strerror}. Sign in again.") from None

    def write(self, text: str) -> None:
        """Instead of what was kept. The half of this computer is a new one every time."""
        half, nonce = os.urandom(32), os.urandom(NONCE)
        try:
            _write_private(self.key_file, half)
            _write_private(self.file, nonce + AESGCM(_join(half)).encrypt(nonce, text.encode(), PURPOSE))
        except OSError as error:
            raise VaultError(f"The sign-in could not be saved: {error.strerror}.") from None

    def delete(self) -> None:
        try:
            self.file.unlink(missing_ok=True)
            self.key_file.unlink(missing_ok=True)
        except OSError as error:
            raise VaultError(f"The saved sign-in could not be removed: {error.strerror}.") from None


def _join(half: bytes) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=APP_HALF, info=PURPOSE).derive(half)


def _write_private(file: Path, data: bytes) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    new = file.with_name(file.name + ".new")
    new.unlink(missing_ok=True)  # one that was left behind may be open to others
    with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as handle:
        handle.write(data)
    new.replace(file)
