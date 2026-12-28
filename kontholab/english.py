"""Turn written English into plain words, for a model that knows words but no digits or signs."""

import re
import unicodedata
from functools import cache
from pathlib import Path

import numpy as np

_SMALL = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
    "sixteen seventeen eighteen nineteen"
).split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_ORDINALS = {
    "one": "first",
    "two": "second",
    "three": "third",
    "five": "fifth",
    "eight": "eighth",
    "nine": "ninth",
    "twelve": "twelfth",
}
_SIGNS = {"%": " percent", "&": " and ", "+": " plus ", "=": " equals ", "@": " at ", "°": " degrees "}
_MONEY = {"$": "dollars", "£": "pounds", "€": "euros", "৳": "taka"}
_SHORT_FORMS = {"km": "kilometers", "kg": "kilograms", "cm": "centimeters", "tk": "taka", "bdt": "taka"}
_NUMBER = r"\d+(?:,\d+)*(?:\.\d+)*"


def number_to_words(value: int) -> str:
    if value < 20:
        return _SMALL[value]
    if value < 100:
        tens, rest = divmod(value, 10)
        return f"{_TENS[tens - 2]} {_SMALL[rest]}" if rest else _TENS[tens - 2]
    for size, name in ((10**9, "billion"), (10**6, "million"), (1000, "thousand"), (100, "hundred")):
        if value >= size:
            head, rest = divmod(value, size)
            words = f"{number_to_words(head)} {name}"
            return f"{words} {number_to_words(rest)}" if rest else words
    raise ValueError(value)


def _digits(text: str) -> str:
    return " ".join(_SMALL[int(d)] for d in text)


def _speak_number(match: re.Match) -> str:
    written = match.group(0)
    whole, *more = written.replace(",", "").split(".")
    if len(more) > 1:  # version 2.0.4
        return " point ".join(number_to_words(int(part)) for part in (whole, *more))
    fraction = "".join(more)
    if fraction:
        return f"{number_to_words(int(whole))} point {_digits(fraction)}"
    if len(whole) > 1 and (whole[0] == "0" or len(whole) > 9):
        return _digits(whole)  # phone numbers and codes, digit by digit
    value = int(whole)
    if len(written) == 4 and (1100 <= value < 2000 or 2010 <= value < 2100) and value % 100:
        rest = value % 100  # said as a year: nineteen seventy one
        return f"{number_to_words(value // 100)} {'oh ' if rest < 10 else ''}{number_to_words(rest)}"
    return number_to_words(value)


def _speak_ordinal(match: re.Match) -> str:
    *head, last = number_to_words(int(match.group(1))).split()
    last = _ORDINALS.get(last) or (last[:-1] + "ieth" if last.endswith("y") else last + "th")
    return " ".join([*head, last])


def _speak_time(match: re.Match) -> str:
    hour, minute = int(match.group(1)), int(match.group(2))
    if minute == 0:
        return f"{number_to_words(hour)} o'clock"
    return f"{number_to_words(hour)} {'oh ' if minute < 10 else ''}{number_to_words(minute)}"


def _speak_money(match: re.Match) -> str:
    sign, whole, cents, size = match.groups()
    return f"{whole}{size or ''} {_MONEY[sign]}" + (f" {cents}" if cents and int(cents) else "")


def speakable(text: str) -> str:
    """Only words, and the marks , . ! ? ' - are left: numbers, times, money and signs are written out."""
    text = unicodedata.normalize("NFKD", text.replace("’", "'"))
    text = "".join(c for c in text if not unicodedata.combining(c))  # café, naïve
    text = re.sub(
        r"([$£€৳])\s*(\d+(?:,\d+)*(?:\.\d(?!\d))?)(?:\.(\d\d))?(?!\d)(\s+(?:thousand|million|billion)\b)?",
        _speak_money,
        text,
    )
    text = re.sub(r"\b(\d{1,2}):([0-5]\d)\b", _speak_time, text)
    text = re.sub(r"\b(\d{1,4})(?:st|nd|rd|th)\b", _speak_ordinal, text)
    text = re.sub(_NUMBER, _speak_number, re.sub(r"(?<=\d)(?=[A-Za-z])", " ", text))
    for sign, word in _SIGNS.items():
        text = text.replace(sign, word)
    text = re.sub(r"[A-Za-z]+", lambda m: _SHORT_FORMS.get(m.group(0).lower(), m.group(0)), text)
    text = re.sub(r"[\"“”*_]+", " ", text)
    text = re.sub(r"\s-+\s|[^\w\s,.!?'-]+", ", ", text)  # brackets, colons and the like: a short pause
    text = re.sub(r"\s*,[\s,]*(?=[.!?]|$)|\s+(?=[.!?])", "", re.sub(r"\s+", " ", text))
    return re.sub(r"\s*,[\s,]*", ", ", text).strip(" ,")


# What the spelling model writes: the sounds of English, the vowels unstressed (0) and stressed (1, 2).
_VOWELS = "AA AE AH AO AW AY EH ER EY IH IY OW OY UH UW".split()
SOUNDS = sorted(
    [v + s for v in _VOWELS for s in "012"] + "B CH D DH F G HH JH K L M N NG P R S SH T TH UW V W Y Z ZH".split()
)
_START, _END, _FIRST = 2, 3, 4


@cache
def sounds_of(word: str) -> tuple[str, ...]:
    """Guess how a word that is in no list is said: "podcast" is P OW1 D K AE2 S T.

    The guess comes from g2p_en (Kyubyong Park and Jongseok Lee, Apache License 2.0), a small network
    trained on a pronouncing dictionary. english_sounds.npz is its checkpoint20.npz, unchanged.
    """
    net = _network()

    def step(side: str, x, h):
        a = net[f"{side}_w_ih"] @ x + net[f"{side}_b_ih"]
        b = net[f"{side}_w_hh"] @ h + net[f"{side}_b_hh"]
        size = len(h)
        gates = 1 / (1 + np.exp(-(a[: 2 * size] + b[: 2 * size])))
        reset, keep = gates[:size], gates[size:]
        return (1 - keep) * np.tanh(a[2 * size :] + reset * b[2 * size :]) + keep * h

    h = np.zeros(net["enc_w_hh"].shape[1], np.float32)
    for letter in word.lower():
        h = step("enc", net["enc_emb"][3 + ord(letter) - ord("a") if "a" <= letter <= "z" else 1], h)
    h = step("enc", net["enc_emb"][2], h)
    said, last = [], _START
    while len(said) < 20:
        h = step("dec", net["dec_emb"][last], h)
        last = int((net["fc_w"] @ h + net["fc_b"]).argmax())
        if last == _END:
            break
        if last >= _FIRST:
            said.append(SOUNDS[last - _FIRST])
    return tuple(said)


@cache
def _network() -> dict[str, np.ndarray]:
    with np.load(Path(__file__).parent / "english_sounds.npz") as file:
        return {name: file[name] for name in file.files}
