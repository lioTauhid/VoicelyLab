import numpy as np
import pytest

from kontholab import listen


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
    assert listen.only_its_words(hum, rate, "এই কথাগুলো") is hum  # the listening models are not there
    monkeypatch.setattr(listen, "installed", lambda item: True)
    assert listen.only_its_words(hum, rate, "আচ্ছা এই কথাগুলো তারপর") is hum
    before = hum.copy()
    part = listen.only_its_words(hum, rate, "এই কথাগুলো")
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
