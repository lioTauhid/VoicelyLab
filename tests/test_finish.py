import numpy as np
import pytest

from kontholab import finish

RATE = 24_000


def _db(value: float) -> float:
    return 20 * np.log10(value)


def _tone(hertz: float, seconds: float = 1.0) -> np.ndarray:
    return np.sin(2 * np.pi * hertz * np.arange(int(seconds * RATE)) / RATE)


@pytest.mark.parametrize("level", [0.02, 0.2, 0.9])
def test_every_result_ends_equally_loud_and_without_overloud_peaks(speech, level):
    clip = speech(6, RATE, level)
    done = finish.finished(clip, RATE)
    assert len(done) == len(clip) and done.dtype == np.float32
    assert finish.loudness(done, RATE) == pytest.approx(finish.LOUDNESS, abs=0.5)
    assert _db(np.abs(done).max()) <= finish.CEILING + 0.01


def test_quiet_words_come_closer_to_loud_ones():
    word = _tone(300) * np.sin(np.pi * np.arange(RATE) / RATE) ** 0.5
    pause = np.zeros(RATE // 2)
    done = finish.finished(np.concatenate([0.4 * word, pause, 0.1 * word, pause]), RATE)
    loud, quiet = np.abs(done[:RATE]).max(), np.abs(done[RATE * 3 // 2 : RATE * 5 // 2]).max()
    assert 5 < _db(loud / quiet) < 9  # they were 12 dB apart


def test_noise_in_a_pause_is_not_blown_up():
    noise = np.random.default_rng(0).normal(0, 0.001, RATE)
    word = 0.3 * _tone(300)
    done = finish.finished(np.concatenate([word, noise, word]), RATE)
    before = _db(0.3 / np.sqrt(2) / 0.001)
    after = _db(np.std(done[: RATE // 2]) / np.std(done[RATE * 5 // 4 : RATE * 7 // 4]))
    assert after == pytest.approx(before, abs=3)


def test_rumble_goes_and_the_voice_stays():
    def change(hertz):
        middle = slice(RATE // 2, -RATE // 2)
        return _db(np.std(finish._toned(_tone(hertz, 2), RATE)[middle]) / np.std(_tone(hertz, 2)[middle]))

    assert change(30) < -12
    assert abs(change(1000)) < 0.5
    assert 0.5 < change(6000) < 2.1


def test_clicks_are_caught_and_the_rest_is_untouched():
    clip = 0.2 * _tone(300, 3)
    clip[RATE] = 5.0
    done = finish._limited(clip, RATE)
    assert _db(np.abs(done).max()) <= finish.CEILING + 1e-6
    assert np.allclose(done[: RATE // 2], clip[: RATE // 2]) and np.allclose(done[-RATE:], clip[-RATE:])


@pytest.mark.parametrize("clip", [np.zeros(0), np.zeros(RATE), np.full(50, 0.5)])
def test_nothing_to_finish(clip):
    assert np.array_equal(finish.finished(clip, RATE), clip.astype(np.float32))
