"""Text helpers: guess the language, and split a text into pieces a model can speak well."""

import re
from dataclasses import dataclass, replace

from .feelings import FEELINGS, NORMAL

# Script ranges are enough to tell these apart. Languages that share the Latin alphabet
# cannot be told apart this way, so Latin text is treated as English unless the user says so.
_SCRIPTS = (
    ("bn", "\u0980", "\u09ff"),
    ("hi", "\u0900", "\u097f"),
    ("ur", "\u0600", "\u06ff"),
    ("ta", "\u0b80", "\u0bff"),
    ("te", "\u0c00", "\u0c7f"),
    ("zh", "\u4e00", "\u9fff"),
)

FULL_STOPS = "।॥?!。？！."
_SENTENCE_END = re.compile(r"(?<=[।॥?!。？！])\s*|(?<=\.)\s+|\n+")
_SOFT_BREAK = re.compile(r"(?<=[,;:،，；])\s*|\s+[-–—]\s+")
_EMPTY_LINE = re.compile(r"\n[^\S\n]*\n\s*")
_PAUSE = re.compile(r"\[\s*(?:pause|বিরতি)\s*(\d+(?:\.\d+)?)?\s*(ms|s|sec|seconds?|সেকেন্ড)?\s*\]", re.IGNORECASE)
_FEELINGS = {mark: one.id for one in FEELINGS.values() for mark in (one.id, *one.marks)} | dict.fromkeys(NORMAL, "")
_FEELING = re.compile(rf"\[\s*({'|'.join(_FEELINGS)})\s*\]", re.IGNORECASE)
_STOPS = ",;:.!?।…"
_LEFT_OVER = re.compile(rf"\s*([{_STOPS}]+)(?!\w)")

GAP = 0.25  # seconds of quiet between two pieces
TURN = 0.4  # where the feeling changes
PARAGRAPH = 0.7  # at an empty line
PAUSE = 0.5  # for [pause] without a number
LONGEST_PAUSE = 10.0


def marks_in(text: str) -> list[tuple[int, int]]:
    """From where to where there is a mark that is understood, like [pause 1s] or [sad]."""
    return [mark.span() for kind in (_PAUSE, _FEELING) for mark in kind.finditer(text)]


def without_feelings(text: str) -> str:
    return _FEELING.sub("", text)


def without_marks(text: str) -> str:
    """Only what is spoken."""
    return without_feelings(_PAUSE.sub("", text))


def guess_language(text: str) -> str:
    text = without_marks(text)
    counts = {code: sum(low <= ch <= high for ch in text) for code, low, high in _SCRIPTS}
    # The danda is shared by Bangla and Hindi, so it does not count for either.
    counts["hi"] -= sum(ch in "\u0964\u0965" for ch in text)
    code = max(counts, key=counts.get)
    latin = sum(ch.isascii() and ch.isalpha() for ch in text)
    return code if counts[code] > latin / 2 and counts[code] > 0 else "en"


def _filled(parts: list[str], limit: int) -> list[str]:
    packed: list[str] = []
    for part in parts:
        if packed and len(packed[-1]) + 1 + len(part) <= limit:
            packed[-1] += " " + part
        else:
            packed.append(part)
    return packed


def _pack(parts: list[str], limit: int) -> list[str]:
    """As few pieces as the limit allows, all about equally long: models speak a short leftover less well."""
    fewest = len(_filled(parts, limit))
    return next(packed for size in range(limit + 1) if len(packed := _filled(parts, size)) == fewest)


def sentences(text: str) -> list[str]:
    return [sentence for part in _SENTENCE_END.split(text) if (sentence := part.strip())]


def split_text(text: str, limit: int) -> list[str]:
    """Split into chunks of at most `limit` characters, at sentence ends where possible,
    then at commas, then between words. A single longer word is kept whole."""
    pieces: list[str] = []
    for sentence in sentences(text):
        if len(sentence) <= limit:
            pieces.append(sentence)
            continue
        for clause in filter(None, (c.strip() for c in _SOFT_BREAK.split(sentence) if c)):
            pieces.extend([clause] if len(clause) <= limit else _pack(clause.split(), limit))
    return _pack(pieces, limit)


@dataclass(frozen=True)
class Piece:
    words: str  # empty for a pause before the first word
    pause: float  # seconds of quiet after it
    feeling: str = ""  # one of FEELINGS; empty is the voice as it is


def _stretches(text: str) -> list[tuple[str, str]]:
    """The text cut at every mark like [sad], which holds until the next one: the feeling, and what is said with it."""
    before, *rest = _FEELING.split(text)
    parts = [("", before)]
    for mark, part in zip(rest[::2], rest[1::2]):
        if stop := _LEFT_OVER.match(part):  # in "[sad] gone [normal]. Then" the full stop belongs to "gone"
            feeling, said = parts[-1]
            words, part = said.rstrip(), part[stop.end() :]
            if words and words[-1] not in _STOPS:
                parts[-1] = feeling, words + stop[1] + said[len(words) :]
        parts.append((_FEELINGS[mark.lower()], part))
    return parts


def feeling_after(text: str) -> str:
    """The one that holds where this text ends."""
    return _stretches(text)[-1][0]


def feelings_in(text: str) -> list[str]:
    """Those that something is said with, in the order in which they come."""
    said = (feeling for feeling, part in _stretches(text) if any(map(str.isalnum, _PAUSE.sub("", part))))
    return [feeling for feeling in dict.fromkeys(said) if feeling]


def script(text: str, limit: int, speakable=str) -> list[Piece]:
    """What to speak piece by piece, with which feeling, and how long to be quiet after each piece.

    An empty line makes a longer pause, and [pause 2s] one of exactly 2 seconds. `speakable` writes out
    numbers and the like; it does not get to see those marks."""
    pieces: list[Piece] = []
    space = ""  # what is empty between the last word and the next one
    for feeling, part in _stretches(text):
        found = [replace(piece, feeling=feeling) for piece in _pieces(part, limit, speakable)]
        space += part[: len(part) - len(part.lstrip())]
        if pieces and found:
            pause = pieces[-1].pause
            if not found[0].words:  # the new feeling begins with a pause
                pause = min(LONGEST_PAUSE, pause + found.pop(0).pause)
            elif pause == 0:
                pause = PARAGRAPH if _EMPTY_LINE.search(space) else TURN
            pieces[-1] = replace(pieces[-1], pause=pause)
        if part.strip():
            space = part[len(part.rstrip()) :]
        pieces += found
    return pieces


def _pieces(text: str, limit: int, speakable) -> list[Piece]:
    """The same for a text without a change of feeling."""
    pieces: list[Piece] = []
    place = 0
    for mark in [*_PAUSE.finditer(text), None]:
        spoken = len(pieces)
        for paragraph in _EMPTY_LINE.split(text[place : mark.start() if mark else None]):
            chunks = [chunk for chunk in split_text(speakable(paragraph), limit) if any(map(str.isalnum, chunk))]
            pieces += [Piece(chunk, GAP) for chunk in chunks[:-1]] + [Piece(chunk, PARAGRAPH) for chunk in chunks[-1:]]
        if mark is None:
            break
        place = mark.end()
        pause = _seconds(mark)
        if len(pieces) == spoken and pieces:  # right after another mark
            pause += pieces[-1].pause
        pieces[-1:] = [replace(pieces[-1], pause=min(pause, LONGEST_PAUSE)) if pieces else Piece("", pause)]
    if pieces and place < len(text) and any(map(str.isalnum, text[place:])):
        pieces[-1] = replace(pieces[-1], pause=0.0)  # nothing follows the last word
    return pieces


def _seconds(mark: re.Match) -> float:
    number, unit = mark.groups()
    if number is None:
        return PAUSE
    return min(LONGEST_PAUSE, float(number) / (1000 if (unit or "").lower() == "ms" else 1))
