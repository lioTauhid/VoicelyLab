"""Turn written Bangla into the words a speaker would say: numbers, times, common short forms."""

import re

_ONES = (
    "শূন্য এক দুই তিন চার পাঁচ ছয় সাত আট নয় দশ এগারো বারো তেরো চৌদ্দ পনেরো ষোলো সতেরো আঠারো উনিশ "
    "বিশ একুশ বাইশ তেইশ চব্বিশ পঁচিশ ছাব্বিশ সাতাশ আঠাশ ঊনত্রিশ "
    "ত্রিশ একত্রিশ বত্রিশ তেত্রিশ চৌত্রিশ পঁয়ত্রিশ ছত্রিশ সাঁইত্রিশ আটত্রিশ ঊনচল্লিশ "
    "চল্লিশ একচল্লিশ বিয়াল্লিশ তেতাল্লিশ চুয়াল্লিশ পঁয়তাল্লিশ ছেচল্লিশ সাতচল্লিশ আটচল্লিশ ঊনপঞ্চাশ "
    "পঞ্চাশ একান্ন বায়ান্ন তিপ্পান্ন চুয়ান্ন পঞ্চান্ন ছাপ্পান্ন সাতান্ন আটান্ন ঊনষাট "
    "ষাট একষট্টি বাষট্টি তেষট্টি চৌষট্টি পঁয়ষট্টি ছেষট্টি সাতষট্টি আটষট্টি ঊনসত্তর "
    "সত্তর একাত্তর বাহাত্তর তিয়াত্তর চুয়াত্তর পঁচাত্তর ছিয়াত্তর সাতাত্তর আটাত্তর ঊনআশি "
    "আশি একাশি বিরাশি তিরাশি চুরাশি পঁচাশি ছিয়াশি সাতাশি আটাশি ঊননব্বই "
    "নব্বই একানব্বই বিরানব্বই তিরানব্বই চুরানব্বই পঁচানব্বই ছিয়ানব্বই সাতানব্বই আটানব্বই নিরানব্বই"
).split()

_ORDINALS = {
    "১ম": "প্রথম",
    "২য়": "দ্বিতীয়",
    "৩য়": "তৃতীয়",
    "৪র্থ": "চতুর্থ",
    "৫ম": "পঞ্চম",
    "৬ষ্ঠ": "ষষ্ঠ",
    "৭ম": "সপ্তম",
    "৮ম": "অষ্টম",
    "৯ম": "নবম",
    "১০ম": "দশম",
}
_SHORT_FORMS = {
    "ড.": "ডক্টর",
    "ডা.": "ডাক্তার",
    "ডাঃ": "ডাক্তার",
    "মো.": "মোহাম্মদ",
    "মোঃ": "মোহাম্মদ",
    "মি.": "মিস্টার",
    "প্রফ.": "প্রফেসর",
    "ইঞ্জি.": "ইঞ্জিনিয়ার",
    "অ্যাড.": "অ্যাডভোকেট",
}

_TO_BANGLA_DIGITS = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")
_TO_LATIN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
# Unicode allows two spellings of these letters. The Bangla models know the single-character one.
_NUKTA = {"\u09af\u09bc": "\u09df", "\u09a1\u09bc": "\u09dc", "\u09a2\u09bc": "\u09dd"}
_SPLIT_VOWELS = {"\u09c7\u09be": "\u09cb", "\u09c7\u09d7": "\u09cc"}
_LETTER = r"\u0980-\u09e5\u09f0-\u09ff"


def compose(text: str) -> str:
    for pair, single in {**_NUKTA, **_SPLIT_VOWELS}.items():
        text = text.replace(pair, single)
    return text


def number_to_words(value: int) -> str:
    if value < 100:
        return _ONES[value]
    for size, name in ((10_000_000, "কোটি"), (100_000, "লাখ"), (1_000, "হাজার")):
        if value >= size:
            head, rest = divmod(value, size)
            words = f"{number_to_words(head)} {name}"
            return f"{words} {number_to_words(rest)}" if rest else words
    head, rest = divmod(value, 100)
    words = f"{_ONES[head]}শো"
    return f"{words} {_ONES[rest]}" if rest else words


def _speak_number(match: re.Match) -> str:
    whole, _, fraction = match.group(0).replace(",", "").translate(_TO_LATIN_DIGITS).partition(".")
    if not fraction and len(whole) > 1 and (whole[0] == "0" or len(whole) > 9):
        return " ".join(_ONES[int(d)] for d in whole)  # phone numbers and codes, digit by digit
    words = number_to_words(int(whole))
    return f"{words} দশমিক {' '.join(_ONES[int(d)] for d in fraction)}" if fraction else words


def _speak_year(match: re.Match) -> str:
    year = int(match.group(1).translate(_TO_LATIN_DIGITS))
    century, rest = divmod(year, 100)
    return f"{_ONES[century]}শো {_ONES[rest]}" if rest else f"{_ONES[century]}শো"


def speakable(text: str) -> str:
    """Spell out everything that is written differently from how it is said."""
    text = compose(text).translate(_TO_BANGLA_DIGITS)
    text = text.replace("\u200c", "").replace("\u200d", "")
    for short, full in {**_ORDINALS, **_SHORT_FORMS}.items():
        short = compose(short)
        text = re.sub(rf"(?<![{_LETTER}০-৯]){re.escape(short)}(?![{_LETTER}])", compose(full), text)
    text = re.sub(r"(?<![০-৯])(১[১-৯][০-৯]{2})(?=\s*(?:সাল|খ্রি|এর দশক))", _speak_year, text)
    text = re.sub(r"([০-৯]{1,2}):([০-৯]{2})", r"\1টা \2", text)
    text = re.sub(r"([০-৯])\s*%", r"\1 শতাংশ", text)
    text = re.sub(r"৳\s*([০-৯][০-৯,.]*)", r"\1 টাকা", text)
    text = re.sub(r"[০-৯]+(?:,[০-৯]+)*(?:\.[০-৯]+)?", _speak_number, text)
    return compose(re.sub(r"\s+", " ", text).strip())
