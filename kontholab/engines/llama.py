"""What the models that run in llama.cpp have in common.

llama.cpp (https://github.com/ggml-org/llama.cpp) comes as a small server program that is
downloaded along with the model. It listens on this computer only, behind a password that is
made up anew each time.
"""

import base64
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tarfile
import time
import zipfile
from pathlib import Path

import numpy as np
import requests

from .. import catalog, paths

LETTERS_PER_SECOND = {"zh": 4.5, "ja": 6.5, "ko": 6.0}  # in any other language about 13
TAKES = 3
WITHOUT_GPU = {"GGML_METAL_DEVICES": "0"}  # else the Apple GPU is made ready too: 13 s the first time


def program(name: str) -> str:
    """One of llama.cpp's programs. They are unpacked the first time one is needed."""
    archive = catalog.files_of(catalog.LLAMA)[0].local(paths.models_dir())
    folder = archive.with_name(re.sub(r"\.(zip|tar\.gz)$", "", archive.name))
    if not folder.is_dir():
        unpacking = folder.with_name(folder.name + ".part")
        shutil.rmtree(unpacking, ignore_errors=True)  # from a time it was interrupted
        if archive.suffix == ".zip":
            with zipfile.ZipFile(archive) as files:
                files.extractall(unpacking)
        else:
            with tarfile.open(archive) as files:
                files.extractall(unpacking, filter="data")
        unpacking.rename(folder)
    return str(next(folder.rglob(name + (".exe" if sys.platform == "win32" else ""))))


def _faster(file: Path, unchanged: tuple[str, ...]) -> Path:
    """The same file with its BF16 numbers as Q8_0, made once with llama.cpp's own tool.

    Few processors have fast code for BF16: on an Apple M4, VoxCPM2 took 12 minutes for 10 seconds of
    speech instead of one. The voice match and the words came out the same. The tool would change
    everything, so it is told which parts are not BF16 and must stay as they are."""
    faster = file.with_name(file.name.replace("BF16", "Q8_0"))
    if not faster.is_file():
        unfinished = faster.with_suffix(".part")
        keep = [word for part in unchanged for word in ("--tensor-type", part)]
        command = [program("llama-quantize"), *keep, str(file), str(unfinished), "Q8_0"]
        if subprocess.run(command, env={**os.environ, **WITHOUT_GPU}).returncode:
            raise RuntimeError("The model could not be prepared. Is there enough free disk space?")
        unfinished.rename(faster)
    return faster


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class Engine:
    rate: int
    frames_per_second: float
    folder: str  # inside the models folder, with these two files
    model: str
    helper: str
    not_bf16: tuple[str, ...] = ()  # the helper's other parts, as "word in the name=format"
    skips_brackets = False  # leaves out what is written in brackets
    last_try: dict = {}  # what is different in the request when every take before went wrong

    def __init__(self, device: str):
        self.device = device
        files = paths.models_dir() / self.folder
        helper = files / self.helper
        if device == "cpu" and "BF16" in self.helper:
            helper = _faster(helper, self.not_bf16)
        port, password = _free_port(), secrets.token_hex(16)
        settings = {**os.environ, "LLAMA_API_KEY": password}
        command = [
            *(program("llama-server"), "-m", str(files / self.model), "-mm", str(helper)),
            *("--host", "127.0.0.1", "--port", str(port), "--offline", "--no-ui", "--no-slots"),
            *("--ctx-size", "4096", "--parallel", "1", "--cache-ram", "0"),
        ]
        if device == "cpu":
            command += ["--device", "none", "--no-mmproj-offload"]
            command += ["--load-mode", "none"]  # by default the files take up memory on top of the model
            settings.update(WITHOUT_GPU)
        self._server = subprocess.Popen(
            [sys.executable, "-m", "kontholab.guard", *command], stdin=subprocess.PIPE, env=settings
        )
        self._url = f"http://127.0.0.1:{port}"
        self._web = requests.Session()
        self._web.trust_env = False  # a proxy meant for the internet must not get in between
        self._web.headers["Authorization"] = f"Bearer {password}"
        while not self._is_ready():
            time.sleep(0.1)

    def _is_ready(self) -> bool:
        if self._server.poll() is not None:
            sys.exit("The llama.cpp server could not start.")
        try:
            return self._web.get(f"{self._url}/health", timeout=5).ok
        except requests.RequestException:
            return False

    def set_voice(self, wav: str, transcript: str) -> None:
        self._voice = {
            "speaker_ref_b64": base64.b64encode(Path(wav).read_bytes()).decode(),
            "speaker_ref_text": transcript,
        }

    def say(self, text: str, language: str, tick) -> np.ndarray:
        """Now and then these models lose the thread: they stop halfway, stay silent for seconds, or go
        on and on. That shows in the length, so such a take is made again and the best one is kept."""
        if self.skips_brackets:
            text = _commas_for_brackets(text)
        expected = max(1.0, len(text) / LETTERS_PER_SECOND.get(language, 13))  # seconds
        takes = []
        for number in range(1, TAKES + 1):
            sound = self._take(text, language, expected, tick, **(self.last_try if number == TAKES else {}))
            takes.append((_oddness(sound, self.rate, expected), len(takes), sound))
            if takes[-1][0] < 1:
                break
        return min(takes)[2]

    def _take(self, text: str, language: str, expected: float, tick, **different) -> np.ndarray:
        request = {
            "input": text,
            "lang": language,
            "n_predict": int((4 * expected + 4) * self.frames_per_second),  # it must not go on forever
            "response_format": "pcm",
            "stream": True,
            **self._voice,
            **different,
        }
        sound = bytearray()
        try:
            with self._web.post(f"{self._url}/tts", json=request, stream=True, timeout=(10, None)) as reply:
                if not reply.ok:
                    raise RuntimeError(reply.json()["error"]["message"])
                for block in reply.iter_content(16 * 1024):
                    sound += block
                    tick(min(0.98, len(sound) / 4 / self.rate / expected))
        except requests.RequestException as error:
            # The server is gone, so this process is of no use either. The app starts a new one.
            sys.exit(f"The llama.cpp server stopped: {error}")
        return np.nan_to_num(np.frombuffer(bytes(sound), dtype="<f4"))


def _commas_for_brackets(text: str) -> str:
    text = re.sub(r"\s*[(\[{（［【]\s*", ", ", text)
    text = re.sub(r"\s*[)\]}）］】]", ",", text)
    mark = "([.,;:!?।…。，；：！？])"
    text = re.sub(rf"{mark}\s*,", r"\1", text)  # no comma next to another mark
    text = re.sub(rf",\s*{mark}", r"\1", text)
    return text.strip(" ,")


def _oddness(sound: np.ndarray, rate: int, expected: float) -> float:
    """1 or more when a clip is far too long or short for its text, has a long silence in it, or is
    only a faint noise."""
    frame = rate // 50
    frames = sound[: len(sound) // frame * frame].reshape(-1, frame)
    loudness = np.sqrt((frames**2).mean(axis=1))
    if loudness.max(initial=0) == 0:
        return np.inf
    loud = np.percentile(loudness, 95)
    spoken = np.flatnonzero(loudness > 0.05 * loud)
    pause = np.diff(spoken).max(initial=0) / 50
    seconds = (spoken[-1] - spoken[0] + 1) / 50
    return max(pause / 1.2, seconds / expected / 1.9, 0.5 * expected / seconds, 0.01 / loud)
