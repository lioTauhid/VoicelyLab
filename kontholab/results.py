"""Finished recordings, grouped by run: one text in one voice, spoken by several models."""

import json
import shutil
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import paths

SHOWN_AT_START = 20  # older runs stay in the results folder


@dataclass
class Result:
    model: str
    device: str
    audio_seconds: float
    work_seconds: float
    peak_mb: float
    match: float | None = None  # voice similarity, filled in a moment after the audio is ready
    clear: float | None = None  # share of letters heard right, when the words were checked
    again: int = 0  # how many parts were spoken once more because words were wrong


@dataclass
class Run:
    id: str
    created: float
    text: str
    voice: str
    results: list[Result] = field(default_factory=list)
    speed: float = 1.0
    voice_id: str = ""  # the saved voice, to hear the original next to the samples
    models: list[str] = field(default_factory=list)  # all that were asked: the first one makes Sample 1

    @property
    def folder(self) -> Path:
        return paths.results_dir() / self.id

    def number(self, model_id: str) -> int:
        """The place of a model's sample among those made together, counted from 1."""
        asked = self.models or [result.model for result in self.results]
        return asked.index(model_id) + 1

    def wav(self, model_id: str) -> Path:
        return self.folder / f"{model_id}.wav"

    def save(self) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        content = json.dumps(asdict(self), ensure_ascii=False, indent=2)
        (self.folder / "run.json").write_text(content, encoding="utf-8")

    def delete(self) -> None:
        shutil.rmtree(self.folder, ignore_errors=True)


def new_run(text: str, voice: str, speed: float = 1.0, voice_id: str = "", models: list[str] | None = None) -> Run:
    run = Run(paths.new_id(), time.time(), text, voice, speed=speed, voice_id=voice_id, models=models or [])
    run.folder.mkdir(parents=True)
    return run


def load_recent() -> list[Run]:
    """Newest first. Runs that never produced any audio are skipped."""
    runs = []
    for file in sorted(paths.results_dir().glob("*/run.json"), reverse=True)[:SHOWN_AT_START]:
        try:
            data = json.loads(file.read_text(encoding="utf-8"))
            data["results"] = [Result(**r) for r in data["results"]]
            run = Run(**data)
        except (OSError, ValueError, TypeError, KeyError):
            continue
        if run.results:
            runs.append(run)
    return runs
