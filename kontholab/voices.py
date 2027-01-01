"""Saved voices: a clip of the voice, the words spoken in it, and if wanted a copy without noise."""

import json
import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from . import audio, paths

DRAFT = "draft"  # an empty file in the folder of a voice that the user has not saved yet


@dataclass
class Voice:
    id: str
    name: str
    transcript: str
    seconds: float
    warnings: list[str] = field(default_factory=list)  # quality advice shown with the voice
    clean: bool = False  # the models copy the clip without noise
    used: float = 0.0  # when it last spoke, in seconds since 1970
    built_in: bool = False  # it came with the app, so it is not one of the user's own

    @property
    def folder(self) -> Path:
        return paths.voices_dir() / self.id

    @property
    def original(self) -> Path:
        return self.folder / "reference.wav"

    @property
    def cleaned(self) -> Path:
        return self.folder / "cleaned.wav"

    @property
    def wav(self) -> Path:
        """The clip the models copy."""
        return self.cleaned if self.clean and self.cleaned.is_file() else self.original

    def feeling(self, name: str) -> Path:
        """Where the clip that shows a feeling is, once it is made: from `wav`, so each of those has its own."""
        return self.folder / "feelings" / f"{name} from {self.wav.stem}.wav"


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def draft(name: str, transcript: str, reference: audio.Reference) -> Voice:
    """A new voice that is not in the list yet: `save` puts it there, `delete` throws it away."""
    voice = Voice(paths.new_id(), name, transcript, round(reference.seconds, 2), reference.warnings)
    voice.folder.mkdir(parents=True)
    (voice.folder / DRAFT).touch()
    audio.write_wav(voice.original, reference.samples, audio.RATE)
    return voice


def shorten(voice: Voice, seconds: float) -> None:
    """Let the clip of a new voice end earlier."""
    samples, rate = audio.read_audio(voice.original, seconds)
    unfinished = voice.original.with_suffix(".part.wav")
    audio.write_wav(unfinished, audio.faded(samples, rate), rate)
    unfinished.replace(voice.original)
    voice.seconds = round(len(samples) / rate, 2)


def drop_drafts() -> None:
    """Remove recordings that were never saved, from a time the app ended in the middle."""
    for mark in paths.voices_dir().glob(f"*/{DRAFT}"):
        if not (mark.parent / "voice.json").is_file():
            shutil.rmtree(mark.parent, ignore_errors=True)


def create(name: str, transcript: str, reference: audio.Reference) -> Voice:
    voice = draft(name, transcript, reference)
    save(voice)
    return voice


def save(voice: Voice) -> None:
    """Write the name, transcript and the rest; the original clip itself never changes."""
    voice.name = _clean(voice.name) or "My voice"
    voice.transcript = _clean(voice.transcript)
    kept = ("name", "transcript", "seconds", "warnings", "clean", "used", "built_in")
    info = {key: getattr(voice, key) for key in kept}
    (voice.folder / "voice.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    (voice.folder / DRAFT).unlink(missing_ok=True)


def free_name(wanted: str) -> str:
    """`wanted`, or `wanted 2`, `wanted 3`... if it is taken."""
    taken = {voice.name for voice in load_all()}
    wanted = _clean(wanted) or "My voice"
    name, number = wanted, 2
    while name in taken:
        name, number = f"{wanted} {number}", number + 1
    return name


def load_all() -> list[Voice]:
    found = []
    for info in sorted(paths.voices_dir().glob("*/voice.json")):
        try:
            data = json.loads(info.read_text(encoding="utf-8"))
            known = (data[key] for key in ("name", "transcript", "seconds", "warnings"))
            later = {key: data[key] for key in ("clean", "used", "built_in") if key in data}  # not in old files
            voice = Voice(info.parent.name, *known, **later)
        except (OSError, ValueError, KeyError):
            continue
        if voice.original.is_file():
            found.append(voice)
    return found


def delete(voice: Voice) -> None:
    shutil.rmtree(voice.folder, ignore_errors=True)
