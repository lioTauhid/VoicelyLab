import pytest

from kontholab import bangla
from kontholab.feelings import FEELINGS, NORMAL
from kontholab.text import (
    GAP,
    LONGEST_PAUSE,
    PARAGRAPH,
    PAUSE,
    TURN,
    feeling_after,
    feelings_in,
    guess_language,
    marks_in,
    script,
    split_text,
    without_marks,
)


@pytest.mark.parametrize(
    "text, language",
    [
        ("আমি বাংলায় কথা বলি।", "bn"),
        ("Hello there", "en"),
        ("আজকের meeting টা cancel হয়ে গেছে", "bn"),
        ("मैं हिन्दी बोलता हूँ।", "hi"),
        ("میں اردو بولتا ہوں", "ur"),
        ("", "en"),
        ("12345", "en"),
    ],
)
def test_guess_language(text, language):
    assert guess_language(text) == language


def test_split_keeps_every_word_and_the_limit():
    text = "প্রথম বাক্য। দ্বিতীয় বাক্যটা একটু লম্বা, তাই কমার কাছে ভাগ হতে পারে! Third one? " * 5 + "শেষ"
    for limit in (20, 60, 180):
        pieces = split_text(text, limit)
        assert " ".join(pieces).split() == text.split()
        assert max(map(len, pieces)) <= limit


def test_pieces_are_about_equally_long():
    sentence = "This one has thirty characters."
    assert split_text(" ".join([sentence] * 4), 96) == [f"{sentence} {sentence}"] * 2  # not three and a lonely one
    assert [len(piece) for piece in split_text("word " * 30, 130)] == [74, 74]


def test_split_prefers_sentence_ends():
    assert split_text("One two three. Four five six. Seven.", 16) == ["One two three.", "Four five six.", "Seven."]
    assert split_text("Version 2.5 is out. Try it.", 100) == ["Version 2.5 is out. Try it."]
    assert split_text("  \n ", 50) == []
    assert split_text("a" * 40, 10) == ["a" * 40]


@pytest.mark.parametrize(
    "written, spoken",
    [
        ("ড. ইউনূস ৩য় তলায় ১,২৫০ টাকা দিলেন", "ডক্টর ইউনূস তৃতীয় তলায় এক হাজার দুইশো পঞ্চাশ টাকা দিলেন"),
        ("1971 সালে ৭ কোটি মানুষ", "উনিশশো একাত্তর সালে সাত কোটি মানুষ"),
        ("সভা ৪:৪৫ এ শুরু", "সভা চারটা পঁয়তাল্লিশ এ শুরু"),
        ("ফোন 01712345678", "ফোন শূন্য এক সাত এক দুই তিন চার পাঁচ ছয় সাত আট"),
        ("৯৯.৫% মানুষ, ৳১৫০০", "নিরানব্বই দশমিক পাঁচ শতাংশ মানুষ, এক হাজার পাঁচশো টাকা"),
        ("১০০ ২০০ ১০০০০০ ১২৩৪৫৬৭৮৯", "একশো দুইশো এক লাখ বারো কোটি চৌত্রিশ লাখ ছাপ্পান্ন হাজার সাতশো ঊননব্বই"),
        ("Hello, 5 people", "Hello, পাঁচ people"),
    ],
)
def test_bangla_is_spelled_out(written, spoken):
    assert bangla.speakable(written) == bangla.compose(spoken)


def test_bangla_letters_use_the_form_the_model_was_trained_on():
    assert bangla.compose("\u09af\u09bc \u09a1\u09bc \u09a2\u09bc \u0995\u09c7\u09be") == "\u09df \u09dc \u09dd \u0995\u09cb"


@pytest.mark.parametrize(
    "written, spoken",
    [
        ("One. Two.", [("One. Two.", 0)]),
        ("Title\n\nOne.\nTwo.", [("Title", PARAGRAPH), ("One. Two.", 0)]),
        ("One [pause 1.5s] two [Pause 500ms] three", [("One", 1.5), ("two", 0.5), ("three", 0)]),
        ("এক [বিরতি ২ সেকেন্ড] ৩টা", [("এক", 2), ("তিনটা", 0)]),
        ("[pause] One [pause 2s] [pause 1s]", [("", PAUSE), ("One", 3)]),
        ("One [pause 1s] ... [pause 90] two", [("One", LONGEST_PAUSE), ("two", 0)]),
        ("One [laughing] two", [("One [laughing] two", 0)]),
        (" ... ", []),
    ],
)
def test_pauses_in_a_text(written, spoken):
    pieces = script(written, 180, bangla.speakable if "এক" in written else str)
    assert [(piece.words, piece.pause) for piece in pieces] == spoken


def test_a_long_text_has_a_short_pause_between_its_pieces():
    pieces = script("This is one sentence of a text. " * 9, 100)
    assert len(pieces) > 2 and [piece.pause for piece in pieces] == [GAP] * (len(pieces) - 1) + [0]


def test_pause_marks_do_not_count_as_english():
    assert guess_language("হ্যাঁ [pause 1s] না [pause 1s] ও [pause 1s] আচ্ছা") == "bn"


@pytest.mark.parametrize(
    "written, spoken",
    [
        ("One. [sad] Two. [normal] Three.", [("One.", TURN, ""), ("Two.", TURN, "sad"), ("Three.", 0, "")]),
        ("[Happy] One\n\ntwo [pause 1s] 3", [("One", PARAGRAPH, "happy"), ("two", 1, "happy"), ("3", 0, "happy")]),
        ("One.\n\n[ angry ] 2! [sad]\n\n3", [("One.", PARAGRAPH, ""), ("2!", PARAGRAPH, "angry"), ("3", 0, "sad")]),
        ("One [pause 2s] [whisper] [pause 1s] two", [("One", 3, ""), ("two", 0, "whisper")]),
        ("[pause 1s] [sad] One [happy] ... [angry] two", [("", 1, ""), ("One...", TURN, "sad"), ("two", 0, "angry")]),
        ("সবাই [sad] একা [normal]। আজ", [("সবাই", TURN, ""), ("একা।", TURN, "sad"), ("আজ", 0, "")]),
        ("He said [angry] go! [normal], and.", [("He said", TURN, ""), ("go!", TURN, "angry"), ("and.", 0, "")]),
        ("এক [দুঃখ] ২টা [স্বাভাবিক] তিন", [("এক", TURN, ""), ("দুইটা", TURN, "sad"), ("তিন", 0, "")]),
        ("One [sad]", [("One", 0, "")]),
        ("[sad] ... ", []),
    ],
)
def test_feelings_in_a_text(written, spoken):
    pieces = script(written, 180, bangla.speakable if "এক" in written else str)
    assert [(piece.words, piece.pause, piece.feeling) for piece in pieces] == spoken
    assert feelings_in(written) == list(dict.fromkeys(feeling for _, _, feeling in spoken if feeling))


def test_every_way_to_write_a_feeling():
    for feeling in FEELINGS.values():
        for mark in (feeling.id, feeling.id.upper(), *feeling.marks):
            assert feelings_in(f"One [{mark}] two") == [feeling.id] and feeling_after(f"One [{mark}] two") == feeling.id
    assert all(feeling_after(f"[sad] One [{mark}]") == "" for mark in NORMAL)
    assert feelings_in("One [laughing] two [sadness] three (sad) four sad") == []  # not ours: S2 Pro knows more


def test_marks_are_neither_words_nor_english():
    text = "[whisper] চুপ [pause 1s] [normal] কথা"
    assert guess_language(text) == "bn" and without_marks(text).split() == ["চুপ", "কথা"]
    assert sorted(text[start:end] for start, end in marks_in(text)) == ["[normal]", "[pause 1s]", "[whisper]"]
