"""Where the app keeps its runtime, models, saved voices and results.

They live in the user's app-data folder rather than next to the code, so the project
folder stays small and can be moved or copied. Set KONTHO_HOME to use another place.
"""

import os
import sys
import uuid
from datetime import datetime
from pathlib import Path

from . import APP_ID

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def data_dir() -> Path:
    override = os.environ.get("KONTHO_HOME")
    if override:
        return Path(override).expanduser()
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_ID
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / APP_ID
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / APP_ID


def _sub(name: str) -> Path:
    path = data_dir() / name
    path.mkdir(parents=True, exist_ok=True)
    return path


def runtime_dir() -> Path:
    return data_dir() / "runtime"  # not made here: who starts the app from its source has none


def models_dir() -> Path:
    return _sub("models")


def voices_dir() -> Path:
    return _sub("voices")


def results_dir() -> Path:
    return _sub("results")


def logs_dir() -> Path:
    return _sub("logs")


def account_dir() -> Path:
    return data_dir() / "account"  # made when someone signs in


def new_id() -> str:
    """A folder name that sorts by the time it was made, even within the same second."""
    return f"{datetime.now():%Y%m%d-%H%M%S-%f}-{uuid.uuid4().hex[:4]}"
