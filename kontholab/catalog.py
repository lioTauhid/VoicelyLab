"""The models this app can run, and the files each one needs.

Repositories, revisions, sizes and checksums are pinned in model_files.json, so every
computer gets exactly the files this app was tested with. A package without a repository
is not offered for download anywhere yet.
"""

import json
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from . import downloads, paths
from .downloads import RemoteFile
from .plan import Plan

LANGUAGES = {
    "bn": "Bangla",
    "en": "English",
    "hi": "Hindi",
    "ur": "Urdu",
    "ar": "Arabic",
    "ta": "Tamil",
    "te": "Telugu",
    "zh": "Chinese",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "pt": "Portuguese",
    "ru": "Russian",
    "id": "Indonesian",
    "tr": "Turkish",
    "ja": "Japanese",
    "ko": "Korean",
}

_PINS = json.loads((Path(__file__).parent / "model_files.json").read_text(encoding="utf-8"))


def files_of(package: str) -> list[RemoteFile]:
    pin = _PINS[package]
    return [RemoteFile(pin["repo"], pin["revision"], path, size, sha, package) for path, size, sha in pin["files"]]


@dataclass(frozen=True)
class Model:
    id: str
    name: str
    maker: str
    short: str  # what sets it apart, in a few words
    summary: str
    languages: tuple[str, ...] | None  # None: any language
    language_note: str
    licence: str
    commercial: bool
    needs_transcript: bool
    packages: tuple[str, ...]
    chunk_chars: int  # longest piece of text given to the model at once
    feelings: tuple[str, ...] | None = ()  # the languages it speaks sadly from a sad clip, and so on; None: any

    @property
    def files(self) -> list[RemoteFile]:
        return [f for package in self.packages for f in files_of(package)]

    @property
    def download(self) -> list[RemoteFile]:
        """Every model brings the small one along that tells how alike a voice is."""
        return self.files + files_of(SPEAKER_CHECK)

    @property
    def downloadable(self) -> bool:
        return all(file.repo for file in self.files)

    def speaks(self, language: str) -> bool:
        return self.languages is None or language in self.languages

    def feels(self, language: str) -> bool:
        return self.feelings is None or language in self.feelings


# The program that runs VoxCPM2, S2 Pro, Qwen3-TTS and ZONOS3 (see engines/llama.py), one build per system.
LLAMA = {"darwin": "llama-mac", "win32": "llama-windows"}.get(sys.platform, "llama-linux")

MODELS = (
    Model(
        id="omnivoice",
        name="OmniVoice",
        maker="k2-fsa / Xiaomi",
        short="Clearest Bangla, closest voice",
        summary="Best in Bangla: the clearest words and the closest voice. Speaks almost any language.",
        languages=None,
        language_note="Bangla, English and 600+ more",
        licence="CC BY-NC 4.0",
        commercial=False,
        needs_transcript=True,
        packages=("omnivoice",),
        chunk_chars=180,
        feelings=None,
    ),
    Model(
        id="chatterbox-bn",
        name="Chatterbox Bangla",
        maker="BanglaBox on Resemble AI Chatterbox",
        short="Made for Bangla, nearly as close",
        summary="Made for Bangla. The voice is nearly as close, the words a little less clear.",
        languages=("bn",),
        language_note="Bangla",
        licence="MIT",
        commercial=True,
        needs_transcript=False,
        packages=("chatterbox", "chatterbox-bangla"),
        chunk_chars=160,
    ),
    Model(
        id="chatterbox-en",
        name="Chatterbox",
        maker="Resemble AI",
        short="Closest voice in English",
        summary="Best in English: the closest voice of all.",
        languages=("en",),
        language_note="English",
        licence="MIT",
        commercial=True,
        needs_transcript=False,
        packages=("chatterbox",),
        chunk_chars=260,
        feelings=("en",),
    ),
    Model(
        id="pocket",
        name="Pocket TTS",
        maker="Kyutai",
        short="Small and very fast, partly alike",
        summary="Small and very fast, but the voice is only partly alike and a first word can get cut.",
        languages=("en",),
        language_note="English",
        licence="CC BY 4.0",
        commercial=True,
        needs_transcript=False,
        packages=("pocket-tts",),
        chunk_chars=260,
    ),
    Model(
        id="voxcpm2",
        name="VoxCPM2",
        maker="OpenBMB",
        short="Close voice, clear English",
        summary="A close voice and clear words in English. Does not speak Bangla.",
        languages=("en", "hi", "ar", "zh", "es", "fr", "de", "pt", "ru", "id", "tr", "ja", "ko"),
        language_note="English, Hindi and 28 more",
        licence="Apache 2.0",
        commercial=True,
        needs_transcript=False,
        packages=(LLAMA, "voxcpm2"),
        chunk_chars=200,
        feelings=("en",),
    ),
    Model(
        id="qwen3-tts",
        name="Qwen3-TTS",
        maker="Alibaba Qwen",
        short="Clear English, faster than OmniVoice",
        summary="Clear words in English, in about half of OmniVoice's time. The voice is a little less close.",
        languages=("en", "zh", "es", "fr", "de", "pt", "ru", "ja", "ko"),
        language_note="English, Chinese and 8 more",
        licence="Apache 2.0",
        commercial=True,
        needs_transcript=True,
        packages=(LLAMA, "qwen3-tts"),
        chunk_chars=200,
        feelings=("en",),
    ),
    Model(
        id="qwen3-tts-bn",
        name="Qwen3-TTS Bangla",
        maker="Kulfi, on Alibaba Qwen's Qwen3-TTS",
        short="As close as OmniVoice, much faster",
        summary="A voice as close as OmniVoice's, in less than half the time. A Bangla word is wrong a bit more often.",
        languages=("bn", "hi", "ur", "ta", "te"),
        language_note="Bangla, Hindi and 9 more",
        licence="Apache 2.0",
        commercial=True,
        needs_transcript=True,
        packages=(LLAMA, "qwen3-tts-bangla"),
        chunk_chars=200,
    ),
    Model(
        id="fish-s2",
        name="Fish Audio S2 Pro",
        maker="Fish Audio",
        short="Close voice, the slowest one",
        summary="A close voice, and clear words in English. In Bangla it often gets a word wrong. The slowest one here.",
        languages=None,
        language_note="Bangla, English and 80+ more",
        licence="Fish Audio Research License",
        commercial=False,
        needs_transcript=True,
        packages=(LLAMA, "fish-s2-pro"),
        chunk_chars=200,
        feelings=("en",),
    ),
    Model(
        id="zonos3",
        name="ZONOS3 Mini",
        maker="Zyphra",
        short="Four times as fast as OmniVoice",
        summary="Four times as fast as OmniVoice. The voice is close, but now and then a Bangla word is wrong.",
        languages=None,
        language_note="Bangla, English and 41 more",
        licence="Apache 2.0",
        commercial=True,
        needs_transcript=False,
        packages=(LLAMA, "zonos3-mini"),
        chunk_chars=200,
        feelings=("en",),
    ),
    Model(
        id="openvoice",
        name="OpenVoice V2",
        maker="MyShell",
        short="Small and fast, slightly alike",
        summary="Small and fast, but the voice is only slightly alike. Does not speak Bangla.",
        languages=("en",),
        language_note="English",
        licence="MIT",
        commercial=True,
        needs_transcript=False,
        packages=("melo-tts-en", "openvoice-v2", "wavmark"),
        chunk_chars=200,
    ),
)

SPEAKER_CHECK = "speaker-check"
TRANSCRIBER = "transcriber"  # any language
TRANSCRIBER_BN = "transcriber-bn"  # Bangla only, and better at it
CLEANER = "cleaner"  # takes the noise out of a recording


def listening_files() -> list[RemoteFile]:
    return files_of(TRANSCRIBER) + files_of(TRANSCRIBER_BN)


def model(model_id: str) -> Model:
    return next(m for m in MODELS if m.id == model_id)


def offered() -> list[Model]:
    """The models that can be downloaded, and those that cannot but are on this computer already."""
    return [m for m in MODELS if m.downloadable or not downloads.missing(m.files, paths.models_dir())]


def ready(plan: Plan) -> bool:
    """Whether there is any model that can speak on this plan."""
    return any(plan.opens(m.id) and not downloads.missing(m.download, paths.models_dir()) for m in MODELS)


def names(models: Iterable[Model]) -> str:
    """At least one model's name, or several as in "OmniVoice, Qwen3-TTS and Fish Audio S2 Pro"."""
    *most, last = (model.name for model in models)
    return f"{', '.join(most)} and {last}" if most else last


def only_needed_by(wanted: Model, others: list[Model]) -> list[str]:
    """The packages that can go when a model is deleted: those that none of the others needs."""
    kept = {package for other in others if other is not wanted for package in other.packages}
    return [package for package in wanted.packages if package not in kept]
