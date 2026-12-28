import unicodedata

import numpy as np
import pytest

from kontholab import audio, listen, text


def test_only_what_can_be_heard_counts():
    assert listen.letters("আমার ৫টা বই, ড. রহমান!", "bn") == "আমারপাঁচটাবইডক্টররহমান"
    assert listen.letters("It's 5 o'clock. Go!", "en") == "itsfiveoclockgo"
    assert listen.letters("একটা YouTube ভিডিও, new app", "bn") == "একটা*ভিডিও*"  # such words may sound like anything


@pytest.mark.parametrize(
    "wanted, heard, count",
    [
        ("abcd", "abcd", 0),
        ("abcd", "abd", 1),
        ("abcd", "xbcde", 2),
        ("abcd", "", 4),
        ("", "", 0),
        ("", "ab", 2),
        ("একটা*ভিডিও", "একটাইউটিউবভিডিও", 0),
        ("একটা*ভিডিও", "একটাভিডিও", 0),
        ("একটা*ভিডিও", "একটাইউটিউবভিডি", 1),
        ("*", "যেকোনোকিছু", 0),
        ("*ab", "", 2),
    ],
)
def test_wrong_letters_are_counted(wanted, heard, count):
    assert listen.wrong_letters(wanted, heard) == count


def test_a_part_is_right_until_a_word_is_wrong(speech):
    class Ears:
        def hear(self, samples, noisy=False):
            return self.with_care if noisy else self.words

    class Voices:
        def print_of(self, samples):
            return np.array([0.6, 0.8])

    checker = listen.Checker.__new__(listen.Checker)
    checker._language, checker._recognizer, checker._voices = "bn", Ears(), Voices()
    checker._wanted = np.array([0.6, 0.8])
    text = "এই কথাগুলো আমি বলিনি, আমার কণ্ঠ থেকে কম্পিউটার তৈরি করেছে। শুনে কি আমার মতোই লাগছে?"

    def check(words, seconds=1.0, with_care=""):
        checker._recognizer.words, checker._recognizer.with_care = words, with_care
        return checker.check(speech(seconds, listen.RATE), listen.RATE, text)

    assert check(text) == listen.Heard(0, 66, True, pytest.approx(1.0))
    assert check(text.replace("মতোই", "মতই")).right  # another spelling
    assert not check(text.replace("কণ্ঠ", "কথো")).right
    assert not check(text.replace("শুনে কি", "")).right
    first = text.split("।")[0]
    assert check(first, with_care=text) == listen.Heard(0, 66, True, pytest.approx(1.0))  # noise hid the rest
    assert check(first, with_care="এই").wrong == check(first).wrong < 30
    assert check("", seconds=0.01) == listen.Heard(66, 66, False, 0.0)


def test_a_clip_is_cut_in_its_pauses():
    """The Bangla recogniser can miss everything that follows a long pause."""
    rate = listen.RATE
    word = 0.3 * np.sin(np.arange(2 * rate) * 0.1).astype(np.float32)
    clip = np.concatenate([word, np.zeros(rate, np.float32), word, np.zeros(rate // 10, np.float32), word])
    phrases = listen._phrases(clip)
    assert len(phrases) == 2  # the short gap between the last two words is no pause
    assert abs(len(phrases[0]) - 2.5 * rate) < 0.05 * rate
    assert np.array_equal(np.concatenate(phrases), clip)


def test_pauses_are_found_in_a_noisy_clip():
    """A copied noise 20 dB below the voice hid every pause, and with it a sentence that was there."""
    noise = np.random.default_rng(3).normal(0, 0.02, 6 * listen.RATE)
    voice = 0.3 * np.sin(np.arange(6 * listen.RATE) * 0.1)
    voice[2 * listen.RATE : 3 * listen.RATE] = 0
    clip = (voice + noise).astype(np.float32)
    assert len(listen._phrases(clip)) == 1
    first, second = listen._phrases(clip, noisy=True)
    assert abs(len(first) - 2.5 * listen.RATE) < 0.05 * listen.RATE


@pytest.mark.parametrize(
    "wanted, heard, extra",
    [
        ("সেগুলিআমরাদেখব", "সেগুলিআমরাদেখবআমরামূলত", 8),
        ("সেগুলিআমরাদেখব", "সেগুলিআমরাদেখব", 0),
        ("সেগুলিআমরাদেখবকাল", "সেগুলিআমরাদেখবকালোই", 0),  # one word heard a little differently
        ("সেগুলিআমরাদেখবআগামীকাল", "সেগুলিআমরাদেখবশুধুমাত্রএইবার", 0),  # words heard as others are not too much
        ("সেগুলি", "", 0),
        ("কখগ", "মযরল", 0),
    ],
)
def test_words_at_the_end_that_are_too_much(wanted, heard, extra):
    assert listen._too_much(wanted, heard) == extra


SCRIPT = "One two three. Is it four, or five? Six seven eight! Nine and ten."


@pytest.mark.parametrize(
    "heard, read, rest",
    [
        ("onetwothreeisitfourorfivesixseveneightnineandten", [0, 1, 2, 3], ""),
        ("onetwothreeisitfourorfivesixseveneigh", [0, 1, 2], ""),  # the end of a word is hardly to be heard
        ("onetwothreeisitfourorfivesixsev", [0, 1], "sixsev"),
        ("wantwotreeisitforrofivesixsevn", [0, 1], "sixsevn"),
        ("wellonetwothreesixseveneightnineandten", [0, 2, 3], ""),  # one was left out
        ("onetwothreeisitfourorfiveonetwothreeisitfourorfivesixseveneightnineandten", [], ""),  # two were said twice
        ("somethingelsethathasnothingtodowithit", [], ""),
        ("onetwo", [], ""),
        ("", [], ""),
    ],
)
def test_which_sentences_were_read(heard, read, rest):
    found = listen._read([listen.letters(sentence, "en") for sentence in text.sentences(SCRIPT)], heard)
    assert [place for place, _ in found] == read
    assert not found or heard[found[-1][1] :] == rest


@pytest.fixture
def ears(monkeypatch):
    """The recogniser hears these words, evenly spread over the seconds given with them."""

    def hears(*spoken):
        class Ears:
            def timed(self, samples):
                return [
                    (letter, begin + (end - begin) * place / len(words))
                    for words, begin, end in spoken
                    for place, letter in enumerate(words)
                ]

            def hear(self, samples):
                return " ".join(words for words, *_ in spoken)

        monkeypatch.setattr(listen, "_AnyLanguage", Ears)
        monkeypatch.setattr(listen, "_Bangla", Ears)
        monkeypatch.setattr(listen, "installed", lambda item: True)

    return hears


def spoken_until(tmp_path, *pauses, seconds):
    """A clip that is loud but for its pauses, each given as when it begins and ends."""
    clip = np.full(int(seconds * 24_000), 0.3, np.float32)
    for begin, end in pauses:
        clip[int(begin * 24_000) : int(end * 24_000)] = 0
    audio.write_wav(tmp_path / "clip.wav", clip, 24_000)
    return clip, str(tmp_path / "clip.wav")


def test_the_words_of_a_text_that_was_read(ears, tmp_path):
    _, path = spoken_until(tmp_path, (6, 6.4), (12, 12.4), seconds=16)
    whole = [("one two three", 0, 6), ("is it four or five", 6.4, 12), ("six seven eight", 12.4, 16)]
    ears(*whole, ("nine and ten", 16, 20))
    assert listen.transcribe(path, SCRIPT) == {"words": SCRIPT, "end": None}  # with the signs of the text
    ears(*whole)
    assert listen.transcribe(path, SCRIPT) == {"words": SCRIPT.removesuffix(" Nine and ten."), "end": None}
    ears(*whole[:2], ("six sev", 12.4, 16))  # the recording stops inside a sentence
    found = listen.transcribe(path, SCRIPT)
    assert found["words"] == "One two three. Is it four, or five?" and 12 <= found["end"] <= 12.4
    ears(whole[0], ("is it", 6.4, 8))
    assert 6 <= listen.transcribe(path, SCRIPT)["end"] <= 6.4
    for heard in ([("one two three", 0, 4), ("is it", 4, 6)], [("nobody reads what is written there", 0, 16)]):
        ears(*heard)  # too little would be left; something else was said
        assert listen.transcribe(path, SCRIPT) == {"words": " ".join(words for words, *_ in heard), "end": None}
    assert listen.transcribe(path)["words"] == "nobody reads what is written there"


def test_the_words_have_the_letters_of_the_text(ears, tmp_path):
    """A Mac hands the text over with some letters taken apart, and a model could read those otherwise."""
    _, path = spoken_until(tmp_path, seconds=8)
    script = "মোড়ের দোকানে গরম চা খেয়ে মনটা ভালো হয়ে গেল।"
    ears((listen.letters(script, "bn"), 0, 8))
    apart = unicodedata.normalize("NFD", script)
    assert len(apart) > len(script) and listen.transcribe(path, apart) == {"words": script, "end": None}


@pytest.mark.parametrize(
    "words, most, first, end",
    [
        (SCRIPT, 20, SCRIPT, 16),
        (SCRIPT, 14, "One two three. Is it four, or five?", 12.2),
        (SCRIPT, 12.1, "One two three. Is it four, or five?", 12.1),  # the pause after it goes on
        (SCRIPT, 10, "One two three.", 6.2),
        # Without a full stop near the limit, the longest pause.
        ("one two three is it four or five six seven eight nine and ten", 14, "one two three is it four or five", 12.2),
        ("One two three is it four or five, six seven eight nine", 13, "One two three is it four or five,", 12.2),
        (SCRIPT, 0.1, SCRIPT, 16),
    ],
)
def test_a_model_gets_only_the_first_whole_sentences(ears, tmp_path, words, most, first, end):
    clip, _ = spoken_until(tmp_path, (6, 6.4), (12, 12.4), seconds=16)
    ears(("one two three", 0, 6), ("is it four or five", 6.4, 12), ("six seven eight nine and ten", 12.4, 16))
    part, said = listen.only_its_words(clip, 24_000, words, most)
    assert said == first
    if end == 16:
        assert part is clip
    else:
        assert len(part) / 24_000 == pytest.approx(end + 0.2, abs=0.2) and not np.any(part[-4800:])
        assert len(part) / 24_000 <= most + 0.25  # with the silence at its end


def test_a_clip_is_cut_to_its_words(monkeypatch):
    """The recording says "well", then the words that are written down, then the start of another sentence."""
    rate = 24_000
    hum = (0.3 * np.sin(np.arange(4 * rate) * 0.1)).astype(np.float32)
    for pause in (0.9, 3.0):
        hum[int(pause * rate) : int((pause + 0.1) * rate)] = 0

    class Ears:
        def timed(self, samples):
            assert len(samples) == 4 * listen.RATE
            return [("আচ্ছা", 0.2), ("এই", 1.0), ("ক", 1.5), ("থা", 1.8), ("গুলো", 2.4), ("তার", 3.1), ("পর", 3.5)]

    monkeypatch.setattr(listen, "_Bangla", Ears)
    assert listen.only_its_words(hum, rate, "এই কথাগুলো")[0] is hum  # the listening models are not there
    monkeypatch.setattr(listen, "installed", lambda item: True)
    assert listen.only_its_words(hum, rate, "আচ্ছা এই কথাগুলো তারপর")[0] is hum
    before = hum.copy()
    part, words = listen.only_its_words(hum, rate, "এই কথাগুলো")
    assert words == "এই কথাগুলো"
    # From the middle of one pause to that of the other, and a moment of silence after the last word.
    assert len(part) / rate == pytest.approx(2.1 + 0.2, abs=0.06)
    assert np.abs(part[:200]).max() < 0.01 and not np.any(part[-rate // 5 :])
    assert np.array_equal(hum, before)


def test_long_clips_are_cut_in_a_quiet_moment(speech):
    clip = speech(40, listen.RATE)
    parts = listen._short(clip)
    assert np.array_equal(np.concatenate(parts), clip)
    assert all(len(part) <= listen.LONGEST * listen.RATE for part in parts)
    assert all(np.abs(part[-400:]).max() < 0.05 for part in parts[:-1])
    assert [len(part) for part in listen._short(clip[:1000])] == [1000]


def test_what_can_be_checked(monkeypatch):
    assert not listen.can_check("bn") and not listen.can_check("en")  # the models are not there
    monkeypatch.setattr(listen, "installed", lambda item: True)
    assert [listen.can_check(language) for language in ("bn", "en", "hi")] == [True, True, False]
