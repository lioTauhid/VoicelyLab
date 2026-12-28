import numpy as np
import pytest

from kontholab import audio, cleanup

RATE = 24_000


def _sound(seconds: float, level: float) -> np.ndarray:
    return np.random.default_rng(2).normal(0, level, int(seconds * RATE)).astype(np.float32)


@pytest.mark.parametrize("noise, noisy", [(0.0005, False), (0.01, True)])
def test_noise_behind_the_voice_is_noticed(speech, noise, noisy):
    assert cleanup.is_noisy(speech(6, noise=noise), RATE) is noisy


def test_long_pauses_and_clicks_go_and_every_word_stays():
    word, short_pause = _sound(1, 0.1), _sound(0.2, 0.002)
    click, long_pause = _sound(0.05, 0.1), _sound(1.5, 0.002)
    clip = np.concatenate([long_pause, word, short_pause, word, long_pause, click, long_pause, word, long_pause])
    short = cleanup.shortened(clip, RATE)
    expected = cleanup.EDGE + 1 + 0.2 + 1 + cleanup.LONGEST_PAUSE + 1 + cleanup.EDGE
    assert len(short) / RATE == pytest.approx(expected, abs=0.06)
    loud = audio.frame_levels(short, RATE) > -30
    assert loud.sum() * 0.02 == pytest.approx(3, abs=0.1)  # three words, and no click
    assert not np.any(np.abs(short[[0, -1]]) > 1e-4)  # it starts and ends softly


def test_a_clip_without_words_stays_as_it_is():
    click = np.concatenate([_sound(0.3, 0.0001), _sound(0.05, 0.1), _sound(0.3, 0.0001)])
    assert cleanup.shortened(click, RATE) is click


def test_the_cleaned_clip_is_written_next_to_the_recording(tmp_path, speech, monkeypatch):
    monkeypatch.setattr(cleanup, "quieted", lambda samples, rate: samples)
    source, target = tmp_path / "reference.wav", tmp_path / "cleaned.wav"
    audio.write_wav(source, np.concatenate([_sound(1, 0.001), speech(3), _sound(1, 0.001)]), RATE)
    before = source.read_bytes()
    seconds = cleanup.clean(str(source), str(target))
    assert 2.5 < seconds < 3.5 and source.read_bytes() == before
    assert sorted(file.name for file in tmp_path.glob("*.wav")) == ["cleaned.wav", "reference.wav"]
