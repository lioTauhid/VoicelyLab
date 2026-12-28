import numpy as np
import pytest

from kontholab import audio, pace

RATE = 24_000


def test_normal_speed_changes_nothing(speech):
    clip = speech(2)
    assert pace.paced(clip, RATE, 1.0) is clip
    assert len(pace.paced(clip[:0], RATE, 0.8)) == 0


@pytest.mark.parametrize("speed", [0.8, 0.9, 1.1, 1.2])
def test_other_speeds_change_the_length_but_not_the_pitch(speed):
    tone = (0.3 * np.sin(2 * np.pi * 200 * np.arange(2 * RATE) / RATE)).astype(np.float32)
    paced = pace.paced(tone, RATE, speed)
    assert len(paced) == round(len(tone) / speed)
    pitches = np.fft.rfftfreq(len(paced), 1 / RATE)
    assert pitches[np.abs(np.fft.rfft(paced)).argmax()] == pytest.approx(200, abs=1)
    levels = audio.frame_levels(paced, RATE)[1:-1]
    assert levels.max() - levels.min() < 0.5  # as even as before


def test_a_pause_keeps_its_place(speech):
    word = speech(1, noise=0)
    clip = np.concatenate([word, np.zeros(RATE, np.float32), word])
    paced = pace.paced(clip, RATE, 0.8)
    assert not np.any(np.abs(paced[int(1.3 * RATE) : int(2.4 * RATE)]) > 1e-4)
    assert np.abs(paced[: int(1.2 * RATE)]).max() > 0.05 < np.abs(paced[int(2.55 * RATE) :]).max()
